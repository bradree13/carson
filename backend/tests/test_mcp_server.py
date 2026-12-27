from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path
from unittest.mock import AsyncMock, patch

import pytest

from carson import mcp_server
from carson.db import init_db
from carson.schemas import SupplierProductPreview


def test_mcp_server_name_and_read_only_gate(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_file = tmp_path / "mcp_test.db"
    monkeypatch.setenv("CARSON_DB_PATH", str(db_file))
    monkeypatch.delenv("CARSON_MCP_ALLOW_WRITES", raising=False)
    monkeypatch.setattr(mcp_server, "_ALLOW_WRITES", False)
    init_db(db_file)

    assert mcp_server.mcp.name == "carson"

    # Read tool works in default read-only mode
    ov = mcp_server.brewery_overview()
    assert not ov.is_error
    data = json.loads(ov.content[0].text)
    assert data["server_mode"] == "read_only"
    assert [v["name"] for v in data["approved_vendors"]] == [
        "MoreBeer",
        "Williams Brewing",
        "Great Fermentations",
    ]

    # manage_approved_vendors(action='list') works in read-only mode
    listed = mcp_server.manage_approved_vendors(action="list")
    assert not listed.is_error

    # Write tool blocked server-side with actionable recovery error
    blocked = mcp_server.manage_approved_vendors(
        action="add",
        name="Northern Brewer",
        website_url="https://www.northernbrewer.com",
    )
    assert blocked.is_error
    assert "read-only" in blocked.content[0].text.lower()
    assert "--allow-writes" in blocked.content[0].text


@pytest.mark.asyncio
async def test_mcp_write_tools_and_pagination(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_file = tmp_path / "mcp_write_test.db"
    monkeypatch.setenv("CARSON_DB_PATH", str(db_file))
    monkeypatch.setenv("CARSON_MCP_ALLOW_WRITES", "1")
    init_db(db_file)

    # 1. Add a 4th approved vendor and promote to priority #1
    added = mcp_server.manage_approved_vendors(
        action="add",
        name="Yakima Valley Hops",
        website_url="https://yakimavalleyhops.com",
        platform_type="shopify",
    )
    assert not added.is_error
    yvh_id = json.loads(added.content[0].text)["vendor_id"]

    reordered = mcp_server.manage_approved_vendors(
        action="set_priority",
        vendor_id=yvh_id,
        priority_rank=1,
    )
    assert not reordered.is_error
    vlist = json.loads(reordered.content[0].text)["vendors"]
    assert vlist[0]["name"] == "Yakima Valley Hops"
    assert vlist[0]["priority_rank"] == 1

    # 2. Unapproved vendor URL returns actionable is_error=True
    bad = await mcp_server.add_inventory_from_vendor_url(url="https://example.com/hops")
    assert bad.is_error
    assert "approved vendor" in bad.content[0].text.lower()

    # 3. Approved vendor URL creates item (link-only Qty 0, blank location)
    fake = SupplierProductPreview(
        canonical_url="https://morebeer.com/products/2row-malt-briess-malting",
        supplier_name="MoreBeer",
        name="2-Row Malt - Briess Malting",
        category="fermentable",
        unit_kind="mass_g",
        manufacturer_brand="Briess",
        color_lovibond=1.8,
        potential_sg=1.037,
    )
    with patch("carson.mcp_server.fetch_supplier_product", new=AsyncMock(return_value=fake)):
        created = await mcp_server.add_inventory_from_vendor_url(
            url="https://morebeer.com/products/2row-malt-briess-malting?_pos=1",
        )
        assert not created.is_error
        c_data = json.loads(created.content[0].text)
        assert c_data["status"] == "created"
        assert c_data["color_lovibond"] == 1.8
        item_id = c_data["id"]

    # 4. Update stock (in lb) and freeform storage location
    upd = mcp_server.update_inventory_stock_and_location(
        item_id=item_id,
        quantity_mode="set",
        quantity_value=10.0,
        unit="lb",
        update_location=True,
        location_text="Garage Bin A",
        notes="Bought 10 lb bag",
    )
    assert not upd.is_error
    u_data = json.loads(upd.content[0].text)
    assert u_data["location"] == "Garage Bin A"
    assert "10.00 lb" in u_data["quantity"]

    # 5. Paginated search_inventory + get_inventory_item ledger verification
    found = mcp_server.search_inventory(query="Briess", limit=5, offset=0)
    assert not found.is_error
    f_data = json.loads(found.content[0].text)
    assert f_data["total"] == 1
    assert f_data["has_more"] is False

    detail = mcp_server.get_inventory_item(item_id=item_id)
    assert not detail.is_error
    d_data = json.loads(detail.content[0].text)
    assert len(d_data["recent_transactions"]) == 1
    assert d_data["recent_transactions"][0]["notes"] == "Bought 10 lb bag"


def test_mcp_stdio_handshake_clean_stdout_and_flat_schemas(tmp_path: Path):
    """Spawn real `carson-mcp` over stdio, verify clean JSON-RPC, server name 'carson', and zero anyOf/$ref schemas."""
    repo_root = Path(__file__).resolve().parents[2]
    env = os.environ.copy()
    env["CARSON_DB_PATH"] = str(tmp_path / "stdio_test.db")

    proc = subprocess.Popen(
        ["uv", "run", "carson-mcp"],
        cwd=str(repo_root),
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        env=env,
    )
    assert proc.stdin and proc.stdout

    def send(msg: dict) -> None:
        proc.stdin.write(json.dumps(msg) + "\n")
        proc.stdin.flush()

    def recv() -> dict:
        line = proc.stdout.readline()
        assert line.strip(), "Expected JSON-RPC response line on stdout"
        return json.loads(line)

    try:
        send({
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {
                "protocolVersion": "2024-11-05",
                "capabilities": {},
                "clientInfo": {"name": "pytest-client", "version": "1.0"},
            },
        })
        init_resp = recv()
        assert init_resp["id"] == 1
        assert init_resp["result"]["serverInfo"]["name"] == "carson"

        send({"jsonrpc": "2.0", "method": "notifications/initialized"})

        send({"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}})
        list_resp = recv()
        assert list_resp["id"] == 2
        tools = list_resp["result"]["tools"]
        tool_names = {t["name"] for t in tools}
        assert len(tool_names) == 13
        assert "brewery_overview" in tool_names
        assert "get_brew_schedule" in tool_names
        assert "get_vessels_status" in tool_names
        assert "add_inventory_from_vendor_url" in tool_names

        # Verify every tool schema is flat (no anyOf, oneOf, or $ref)
        for t in tools:
            schema_str = json.dumps(t["inputSchema"])
            assert '"anyOf"' not in schema_str, f"anyOf found in {t['name']}: {schema_str}"
            assert '"oneOf"' not in schema_str, f"oneOf found in {t['name']}: {schema_str}"
            assert '"$ref"' not in schema_str, f"$ref found in {t['name']}: {schema_str}"

        send({"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "brewery_overview", "arguments": {}}})
        call_resp = recv()
        assert call_resp["id"] == 3
        assert call_resp["result"]["isError"] is False
        body = json.loads(call_resp["result"]["content"][0]["text"])
        assert body["server_mode"] == "read_only"
    finally:
        proc.stdin.close()
        proc.wait(timeout=10)


def test_mcp_brew_schedule_and_in_stock_filter(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Verify get_brew_schedule (upcoming, past, aggregated shortages) and search_inventory(in_stock_only)."""
    from carson.db import get_db, new_id, utc_now

    db_file = tmp_path / "mcp_sched.db"
    monkeypatch.setenv("CARSON_DB_PATH", str(db_file))
    monkeypatch.delenv("CARSON_MCP_ALLOW_WRITES", raising=False)
    monkeypatch.setattr(mcp_server, "_ALLOW_WRITES", False)
    init_db(db_file)

    now = utc_now()
    inv_malt_id = new_id()
    inv_hop_zero_id = new_id()
    rec_a_id = new_id()
    rec_b_id = new_id()

    with get_db() as conn:
        eq_id = conn.execute("SELECT id FROM equipment_profiles LIMIT 1").fetchone()["id"]
        conn.execute(
            """
            INSERT INTO inventory_items (
                id, name, normalized_name, category, quantity, unit_kind,
                location_text, supplier_name, supplier_url, created_at, updated_at
            ) VALUES (?, ?, ?, 'fermentable', 4535.92, 'mass_g', 'Grain Bin 1', 'MoreBeer', 'https://morebeer.com/p/2row', ?, ?)
            """,
            (inv_malt_id, "Briess 2-Row", "briess 2-row", now, now),
        )
        conn.execute(
            """
            INSERT INTO inventory_items (
                id, name, normalized_name, category, quantity, unit_kind,
                location_text, supplier_name, supplier_url, created_at, updated_at
            ) VALUES (?, ?, ?, 'hop', 0.0, 'mass_g', 'Freezer', 'MoreBeer', 'https://morebeer.com/p/cascade', ?, ?)
            """,
            (inv_hop_zero_id, "Cascade", "cascade", now, now),
        )

        spec_a = {
            "fermentables": [
                {
                    "name": "Briess 2-Row",
                    "inventory_item_id": inv_malt_id,
                    "amount_g": 3000.0,
                    "color_lovibond": 1.8,
                    "potential_sg": 1.037,
                }
            ],
            "hops": [],
            "yeasts": [],
            "miscs": [],
        }
        spec_b = {
            "fermentables": [
                {
                    "name": "Briess 2-Row",
                    "inventory_item_id": inv_malt_id,
                    "amount_g": 3000.0,
                    "color_lovibond": 1.8,
                    "potential_sg": 1.037,
                }
            ],
            "hops": [
                {
                    "name": "Cascade",
                    "inventory_item_id": inv_hop_zero_id,
                    "amount_g": 56.7,
                    "alpha_acid_pct": 5.5,
                    "use": "boil",
                    "time_min": 60,
                }
            ],
            "yeasts": [],
            "miscs": [],
        }
        for rid, rname, style, spec in [
            (rec_a_id, "Sierra Pale", "American Pale Ale", spec_a),
            (rec_b_id, "Carson IPA", "American IPA", spec_b),
        ]:
            conn.execute(
                """
                INSERT INTO recipes (
                    id, name, style_name, batch_size_ml, boil_time_min, efficiency_pct,
                    equipment_profile_id, recipe_spec_json, og, fg, abv_pct, ibu, color_srm,
                    status, created_at, updated_at
                ) VALUES (?, ?, ?, 18927.06, 60, 72.0, ?, ?, 1.055, 1.012, 5.6, 40.0, 6.0, 'active', ?, ?)
                """,
                (rid, rname, style, eq_id, json.dumps(spec), now, now),
            )

        # Upcoming batch #1 (ready_to_prep), upcoming batch #2 (scheduled, causes aggregate malt + hop shortage), and a past unstarted batch
        conn.execute(
            """
            INSERT INTO batches (
                id, batch_number, name, recipe_id, equipment_profile_id, status,
                scheduled_brew_date, schedule_order, brewing_spec_json, brew_day_plan_json,
                target_og, target_abv_pct, target_ibu, target_color_srm, created_at, updated_at
            ) VALUES (?, 1, 'Sierra Pale', ?, ?, 'ready_to_prep', '2026-12-28', 0, ?, '{}', 1.055, 5.6, 40.0, 6.0, ?, ?)
            """,
            (new_id(), rec_a_id, eq_id, json.dumps(spec_a), now, now),
        )
        conn.execute(
            """
            INSERT INTO batches (
                id, batch_number, name, recipe_id, equipment_profile_id, status,
                scheduled_brew_date, schedule_order, brewing_spec_json, brew_day_plan_json,
                target_og, target_abv_pct, target_ibu, target_color_srm, created_at, updated_at
            ) VALUES (?, 2, 'Carson IPA', ?, ?, 'scheduled', '2027-01-10', 1, ?, '{}', 1.065, 6.8, 65.0, 7.5, ?, ?)
            """,
            (new_id(), rec_b_id, eq_id, json.dumps(spec_b), now, now),
        )
        conn.execute(
            """
            INSERT INTO batches (
                id, batch_number, name, recipe_id, equipment_profile_id, status,
                scheduled_brew_date, schedule_order, brewing_spec_json, brew_day_plan_json,
                created_at, updated_at
            ) VALUES (?, 3, 'Missed Porter', ?, ?, 'scheduled', '2026-12-01', 2, ?, '{}', ?, ?)
            """,
            (new_id(), rec_a_id, eq_id, json.dumps(spec_a), now, now),
        )

    # in_stock_only filters out qty=0 hop
    all_inv = json.loads(mcp_server.search_inventory().content[0].text)
    assert all_inv["total"] == 2
    in_stock = json.loads(mcp_server.search_inventory(in_stock_only=True).content[0].text)
    assert in_stock["total"] == 1
    assert in_stock["items"][0]["name"] == "Briess 2-Row"

    # Full brew schedule
    res = mcp_server.get_brew_schedule(local_date="2026-12-26")
    assert not res.is_error
    data = json.loads(res.content[0].text)
    assert data["today_local_date"] == "2026-12-26"
    assert data["summary"]["scheduled_count"] == 2
    assert data["summary"]["ready_to_prep_count"] == 1
    assert data["summary"]["needs_ingredients_count"] == 1
    assert data["summary"]["past_brews_count"] == 1
    assert data["summary"]["shortage_count"] == 2
    assert [b["recipe_name"] for b in data["current_schedule"]] == ["Sierra Pale", "Carson IPA"]
    assert data["past_brews"][0]["recipe_name"] == "Missed Porter"

    # shortages_only returns both Briess 2-Row (6000g needed vs 4535.92g on hand) and Cascade (56.7g vs 0g)
    short = json.loads(mcp_server.get_brew_schedule(shortages_only=True, include_past_brews=False, local_date="2026-12-26").content[0].text)
    assert short["past_brews"] == []
    short_names = {i["ingredient_name"] for i in short["ingredient_impacts"]}
    assert short_names == {"Briess 2-Row", "Cascade"}

    # Invalid local_date returns actionable error
    bad_date = mcp_server.get_brew_schedule(local_date="12/26/2026")
    assert bad_date.is_error
    assert "YYYY-MM-DD" in bad_date.content[0].text


def test_mcp_vessels_status_fermenters_and_kegs(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Verify get_vessels_status reports active fermenting batches + readings, serving kegs, manually labeled kegs, and filters."""
    from carson.db import get_db, new_id, utc_now

    db_file = tmp_path / "mcp_vessels.db"
    monkeypatch.setenv("CARSON_DB_PATH", str(db_file))
    monkeypatch.delenv("CARSON_MCP_ALLOW_WRITES", raising=False)
    monkeypatch.setattr(mcp_server, "_ALLOW_WRITES", False)
    init_db(db_file)

    now = utc_now()
    rec_scotch_id = new_id()
    rec_manual_id = new_id()
    ferm_batch_id = new_id()
    keg_batch_id = new_id()

    with get_db() as conn:
        eq_id = conn.execute("SELECT id FROM equipment_profiles LIMIT 1").fetchone()["id"]
        conn.execute("UPDATE vessels SET name = ''")
        ferm = conn.execute("SELECT id, vessel_code FROM vessels WHERE vessel_type = 'fermenter' ORDER BY vessel_code ASC LIMIT 1").fetchone()
        kegs = conn.execute("SELECT id, vessel_code FROM vessels WHERE vessel_type = 'keg' ORDER BY vessel_code ASC LIMIT 2").fetchall()
        keg1, keg2 = kegs[0], kegs[1]

        conn.execute(
            """
            INSERT INTO recipes (
                id, name, style_name, batch_size_ml, boil_time_min, efficiency_pct,
                equipment_profile_id, recipe_spec_json, og, fg, abv_pct, ibu, color_srm,
                status, created_at, updated_at
            ) VALUES (?, 'Smoked Scotch Ale', 'Wee Heavy', 18927.06, 60, 72.0, ?, '{}', 1.080, 1.020, 7.9, 24.0, 18.0, 'active', ?, ?)
            """,
            (rec_scotch_id, eq_id, now, now),
        )
        conn.execute(
            """
            INSERT INTO recipes (
                id, name, style_name, batch_size_ml, boil_time_min, efficiency_pct,
                equipment_profile_id, recipe_spec_json, og, fg, abv_pct, ibu, color_srm,
                status, created_at, updated_at
            ) VALUES (?, 'Dorothy and the Dragon', 'Irish Red Ale', 18927.06, 60, 72.0, ?, '{}', 1.054, 1.013, 5.4, 22.0, 14.0, 'active', ?, ?)
            """,
            (rec_manual_id, eq_id, now, now),
        )

        # Put ferm in_use with an active fermenting batch and two readings
        conn.execute("UPDATE vessels SET status = 'in_use' WHERE id = ?", (ferm["id"],))
        conn.execute(
            """
            INSERT INTO batches (
                id, batch_number, name, recipe_id, equipment_profile_id, status,
                brewing_spec_json, brew_day_plan_json, target_og, actual_og, target_fg,
                target_abv_pct, fermenter_vessel_id, fermenter_code_snapshot,
                fermentation_started_at, target_ferm_temp_c, created_at, updated_at
            ) VALUES (?, 10, 'Smoked Scotch Ale', ?, ?, 'fermenting', '{}', '{}', 1.080, 1.081, 1.020, 7.9, ?, ?, '2026-12-20', 18.0, ?, ?)
            """,
            (ferm_batch_id, rec_scotch_id, eq_id, ferm["id"], ferm["vessel_code"], now, now),
        )
        conn.execute(
            """
            INSERT INTO fermentation_readings (id, batch_id, recorded_at, gravity_sg, temperature_c, source, notes)
            VALUES (?, ?, '2026-12-22T12:00:00+00:00', 1.045, 18.5, 'manual', 'Active krausen')
            """,
            (new_id(), ferm_batch_id),
        )
        conn.execute(
            """
            INSERT INTO fermentation_readings (id, batch_id, recorded_at, gravity_sg, temperature_c, source, notes)
            VALUES (?, ?, '2026-12-25T12:00:00+00:00', 1.022, 19.0, 'tilt', 'Near terminal')
            """,
            (new_id(), ferm_batch_id),
        )

        # Put keg1 in_use with an active serving batch on Tap 1
        conn.execute("UPDATE vessels SET status = 'in_use', tap_slot = 'Tap 1' WHERE id = ?", (keg1["id"],))
        conn.execute(
            """
            INSERT INTO batches (
                id, batch_number, name, recipe_id, equipment_profile_id, status,
                brewing_spec_json, brew_day_plan_json, actual_og, actual_fg, actual_abv_pct,
                keg_vessel_id, keg_code_snapshot, kegged_at, carbonation_vol_co2, created_at, updated_at
            ) VALUES (?, 11, 'Pinecrest Porter', NULL, ?, 'serving', '{}', '{}', 1.058, 1.014, 5.8, ?, ?, '2026-12-15', 2.4, ?, ?)
            """,
            (keg_batch_id, eq_id, keg1["id"], keg1["vessel_code"], now, now),
        )

        # Put keg2 manually labeled with a recipe name on Tap 2 (no active batch row)
        conn.execute(
            "UPDATE vessels SET name = 'Dorothy and the Dragon', tap_slot = 'Tap 2' WHERE id = ?",
            (keg2["id"],),
        )

    res = mcp_server.get_vessels_status()
    assert not res.is_error
    data = json.loads(res.content[0].text)
    assert data["summary"]["fermenters"]["in_use"] == 1
    assert data["summary"]["kegs"]["on_tap"] == 2
    assert data["summary"]["kegs"]["with_beer"] == 2

    active_ferm = next(f for f in data["fermenters"] if f["vessel_code"] == ferm["vessel_code"])
    assert active_ferm["beer_name"] == "Smoked Scotch Ale"
    assert active_ferm["active_batch"]["actual_og"] == 1.081
    assert active_ferm["active_batch"]["latest_gravity_sg"] == 1.022
    assert active_ferm["active_batch"]["latest_temp_c"] == 19.0
    assert active_ferm["active_batch"]["latest_temp_f"] == 66.2
    assert len(active_ferm["active_batch"]["recent_readings"]) == 2

    serving_keg = next(k for k in data["kegs"] if k["vessel_code"] == keg1["vessel_code"])
    assert serving_keg["beer_name"] == "Pinecrest Porter"
    assert serving_keg["tap_slot"] == "Tap 1"
    assert serving_keg["active_batch"]["actual_abv_pct"] == 5.8

    manual_keg = next(k for k in data["kegs"] if k["vessel_code"] == keg2["vessel_code"])
    assert manual_keg["beer_name"] == "Dorothy and the Dragon"
    assert manual_keg["matched_recipe"]["style_name"] == "Irish Red Ale"

    # Filtering by vessel_type and status
    only_kegs = json.loads(mcp_server.get_vessels_status(vessel_type="keg", status="in_use").content[0].text)
    assert only_kegs["fermenters"] == []
    assert len(only_kegs["kegs"]) == 1
    assert only_kegs["kegs"][0]["vessel_code"] == keg1["vessel_code"]

    # Invalid filter returns actionable error
    bad = mcp_server.get_vessels_status(vessel_type="barrel")
    assert bad.is_error
    assert "vessel_type" in bad.content[0].text
