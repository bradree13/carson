from __future__ import annotations

import hashlib
import json
import sqlite3
from pathlib import Path

from fastapi.testclient import TestClient

from carson.db import get_db, init_db
from carson.mcp_server import get_recipe_details
from carson.routers.recipes import MAX_LOGO_BYTES

# Minimal valid magic-byte payloads for each accepted raster format
VALID_PNG = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x02\x00\x00\x00\x90wS\xde"
VALID_PNG_ALT = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x02\x00\x00\x00\x02\x08\x02\x00\x00\x00\xfd\xd4\x9as"
VALID_JPEG = b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00\xff\xd9"
VALID_WEBP = b"RIFF\x18\x00\x00\x00WEBPVP8 \x0c\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00"
VALID_GIF = b"GIF89a\x01\x00\x01\x00\x00\x00\x00;"


def _sample_recipe_payload(name: str = "Pinecrest West Coast IPA", write_up: str = "", notes: str = "") -> dict:
    return {
        "name": name,
        "author": "Big Trees Brewing",
        "style_name": "American IPA",
        "recipe_type": "All Grain",
        "status": "active",
        "batch_size_ml": 18927.06,
        "boil_time_min": 60,
        "efficiency_pct": 77.0,
        "recipe_spec": {
            "fermentables": [
                {"name": "2-Row Pale Malt", "amount_g": 5000.0, "color_lovibond": 2.0, "potential_sg": 1.037, "type": "grain"},
            ],
            "hops": [
                {"name": "Simcoe", "amount_g": 45.0, "alpha_acid_pct": 13.0, "form": "pellet", "use": "boil", "time_min": 60},
            ],
            "yeasts": [
                {"name": "SafAle US-05", "lab": "Fermentis", "code": "US-05", "amount_count": 1.0, "form": "dry", "attenuation_pct": 80.0},
            ],
            "miscs": [],
            "mash_steps": [{"name": "Saccharification", "step_type": "temperature", "target_temp_c": 66.7, "duration_min": 60}],
            "fermentation_steps": [{"name": "Primary", "target_temp_c": 19.5, "duration_days": 14}],
            "boil_time_min": 60,
            "carbonation_vol_co2": 2.4,
        },
        "tags": ["hoppy"],
        "write_up": write_up,
        "notes": notes,
    }


def test_legacy_db_migration_adds_write_up_and_recipe_logos(tmp_path: Path) -> None:
    db_file = tmp_path / "legacy_carson.db"
    conn = sqlite3.connect(str(db_file))
    conn.executescript(
        """
        CREATE TABLE recipes (
            id                   TEXT PRIMARY KEY,
            source_library_id    TEXT,
            equipment_profile_id TEXT,
            name                 TEXT NOT NULL,
            author               TEXT DEFAULT 'Big Trees Brewing',
            style_name           TEXT DEFAULT '',
            recipe_type          TEXT NOT NULL DEFAULT 'All Grain',
            status               TEXT NOT NULL DEFAULT 'active',
            batch_size_ml        REAL NOT NULL,
            boil_time_min        INTEGER NOT NULL DEFAULT 60,
            efficiency_pct       REAL NOT NULL DEFAULT 77.0,
            og                   REAL NOT NULL,
            fg                   REAL NOT NULL,
            abv_pct              REAL NOT NULL,
            ibu                  REAL NOT NULL,
            color_srm            REAL NOT NULL,
            recipe_spec_json     TEXT NOT NULL,
            tags_json            TEXT NOT NULL DEFAULT '[]',
            rating               INTEGER,
            notes                TEXT DEFAULT '',
            created_at           TEXT NOT NULL,
            updated_at           TEXT NOT NULL
        );
        INSERT INTO recipes (
            id, name, batch_size_ml, og, fg, abv_pct, ibu, color_srm,
            recipe_spec_json, notes, created_at, updated_at
        ) VALUES (
            'rec-legacy-1', 'Legacy Lager', 18927.06, 1.048, 1.010, 5.0, 22.0, 3.5,
            '{}', 'Keep cold', '2026-01-01T00:00:00Z', '2026-01-01T00:00:00Z'
        );
        """
    )
    conn.commit()
    conn.close()

    # Run init_db twice to verify idempotency
    init_db(db_file)
    init_db(db_file)

    with get_db(db_file) as migrated:
        cols = {r["name"] for r in migrated.execute("PRAGMA table_info(recipes)").fetchall()}
        assert "write_up" in cols
        row = migrated.execute("SELECT name, write_up, notes FROM recipes WHERE id = 'rec-legacy-1'").fetchone()
        assert row["name"] == "Legacy Lager"
        assert row["write_up"] == ""
        assert row["notes"] == "Keep cold"

        logo_tables = {
            r["name"]
            for r in migrated.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name='recipe_logos'"
            ).fetchall()
        }
        assert "recipe_logos" in logo_tables


def test_write_up_crud_patch_validation_promote_and_mcp(client: TestClient) -> None:
    create_resp = client.post(
        "/api/v1/recipes",
        json=_sample_recipe_payload(
            write_up="Crisp pine and grapefruit West Coast IPA inspired by Sierra trails.",
            notes="Target mash pH 5.3",
        ),
    )
    assert create_resp.status_code == 201, create_resp.text
    created = create_resp.json()
    rid = created["id"]
    assert created["write_up"] == "Crisp pine and grapefruit West Coast IPA inspired by Sierra trails."
    assert created["notes"] == "Target mash pH 5.3"
    assert created["logo_url"] is None

    # Persisted on GET detail and GET list
    detail = client.get(f"/api/v1/recipes/{rid}").json()
    assert detail["write_up"] == created["write_up"]
    listed = client.get("/api/v1/recipes").json()
    assert any(r["id"] == rid and r["write_up"] == created["write_up"] for r in listed)

    # PATCH notes only -> write_up preserved
    patch_notes = client.patch(f"/api/v1/recipes/{rid}", json={"notes": "Updated brew-day water salts"})
    assert patch_notes.status_code == 200
    assert patch_notes.json()["notes"] == "Updated brew-day water salts"
    assert patch_notes.json()["write_up"] == created["write_up"]

    # PATCH write_up only -> notes preserved
    patch_wu = client.patch(f"/api/v1/recipes/{rid}", json={"write_up": "Resinous, dry, and bright."})
    assert patch_wu.status_code == 200
    assert patch_wu.json()["write_up"] == "Resinous, dry, and bright."
    assert patch_wu.json()["notes"] == "Updated brew-day water salts"

    # Validation: > 1000 chars rejected on POST and PATCH
    too_long = "x" * 1001
    assert client.patch(f"/api/v1/recipes/{rid}", json={"write_up": too_long}).status_code == 422
    assert client.post("/api/v1/recipes", json=_sample_recipe_payload(write_up=too_long)).status_code == 422

    # PATCH on unknown recipe -> 404
    assert client.patch("/api/v1/recipes/does-not-exist", json={"write_up": "hi"}).status_code == 404

    # MCP get_recipe_details includes write_up for source="recipes"
    mcp_res = get_recipe_details(rid, source="recipes")
    assert not mcp_res.is_error
    mcp_data = json.loads(mcp_res.content[0].text)
    assert mcp_data["write_up"] == "Resinous, dry, and bright."

    # Promoting a library recipe succeeds with default write_up="" and logo_url=None
    lib_payload = {
        "name": "Library Blonde",
        "author": "Test Author",
        "style_name": "Blonde Ale",
        "recipe_type": "All Grain",
        "source_type": "manual",
        "batch_size_ml": 18927.06,
        "boil_time_min": 60,
        "efficiency_pct": 75.0,
        "recipe_spec": _sample_recipe_payload()["recipe_spec"],
        "tags": [],
        "notes": "Easy drinker",
    }
    lib_resp = client.post("/api/v1/library", json=lib_payload)
    assert lib_resp.status_code == 201, lib_resp.text
    promoted = client.post(f"/api/v1/library/{lib_resp.json()['id']}/promote")
    assert promoted.status_code == 201, promoted.text
    p_data = promoted.json()
    assert p_data["write_up"] == ""
    assert p_data["logo_url"] is None


def test_logo_upload_get_cache_replace_validation_delete_and_cascade(client: TestClient) -> None:
    rec = client.post("/api/v1/recipes", json=_sample_recipe_payload()).json()
    rid = rec["id"]

    # Initially no logo
    assert client.get(f"/api/v1/recipes/{rid}/logo").status_code == 404

    # Upload valid PNG, JPEG, WebP, GIF
    for fname, payload, expected_mime in [
        ("logo.png", VALID_PNG, "image/png"),
        ("logo.jpg", VALID_JPEG, "image/jpeg"),
        ("logo.webp", VALID_WEBP, "image/webp"),
        ("logo.gif", VALID_GIF, "image/gif"),
    ]:
        up = client.post(
            f"/api/v1/recipes/{rid}/logo",
            files={"file": (fname, payload, "application/octet-stream")},
        )
        assert up.status_code == 200, up.text
        expected_hash = hashlib.sha256(payload).hexdigest()
        expected_url = f"/api/v1/recipes/{rid}/logo?v={expected_hash[:12]}"
        assert up.json()["logo_url"] == expected_url

        get_v = client.get(expected_url)
        assert get_v.status_code == 200
        assert get_v.content == payload
        assert get_v.headers["content-type"] == expected_mime
        assert get_v.headers["x-content-type-options"] == "nosniff"
        assert get_v.headers["etag"] == f'"{expected_hash}"'
        assert "immutable" in get_v.headers["cache-control"]

        # Conditional GET -> 304 Not Modified
        not_mod = client.get(expected_url, headers={"If-None-Match": f'"{expected_hash}"'})
        assert not_mod.status_code == 304

        # Without ?v= -> no-cache
        get_plain = client.get(f"/api/v1/recipes/{rid}/logo")
        assert get_plain.status_code == 200
        assert get_plain.headers["cache-control"] == "no-cache"

    # Replace logo with alternate PNG -> version hash changes
    prev_url = client.get(f"/api/v1/recipes/{rid}").json()["logo_url"]
    rep = client.post(
        f"/api/v1/recipes/{rid}/logo",
        files={"file": ("new.png", VALID_PNG_ALT, "image/png")},
    )
    assert rep.status_code == 200
    new_url = rep.json()["logo_url"]
    assert new_url != prev_url
    assert client.get(new_url).content == VALID_PNG_ALT

    # Reject spoofed SVG renamed to .png -> 415
    svg_spoof = b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>'
    bad_fmt = client.post(
        f"/api/v1/recipes/{rid}/logo",
        files={"file": ("spoof.png", svg_spoof, "image/png")},
    )
    assert bad_fmt.status_code == 415

    # Reject empty upload -> 400
    empty_up = client.post(
        f"/api/v1/recipes/{rid}/logo",
        files={"file": ("empty.png", b"", "image/png")},
    )
    assert empty_up.status_code == 400

    # Reject oversized upload (> 2 MiB) -> 413
    oversized = VALID_PNG + (b"\x00" * (MAX_LOGO_BYTES + 1 - len(VALID_PNG)))
    big_up = client.post(
        f"/api/v1/recipes/{rid}/logo",
        files={"file": ("huge.png", oversized, "image/png")},
    )
    assert big_up.status_code == 413

    # Reject unknown recipe -> 404
    missing_up = client.post(
        "/api/v1/recipes/unknown-id/logo",
        files={"file": ("logo.png", VALID_PNG, "image/png")},
    )
    assert missing_up.status_code == 404
    assert client.delete("/api/v1/recipes/unknown-id/logo").status_code == 404

    # Delete logo -> logo_url becomes None and GET /logo returns 404
    del_logo = client.delete(f"/api/v1/recipes/{rid}/logo")
    assert del_logo.status_code == 200
    assert del_logo.json()["logo_url"] is None
    assert client.get(f"/api/v1/recipes/{rid}/logo").status_code == 404

    # Re-upload then delete recipe -> verify ON DELETE CASCADE removes recipe_logos row
    reup = client.post(
        f"/api/v1/recipes/{rid}/logo",
        files={"file": ("logo.png", VALID_PNG, "image/png")},
    )
    assert reup.status_code == 200
    assert client.delete(f"/api/v1/recipes/{rid}").status_code == 204
    with get_db() as conn:
        cnt = conn.execute("SELECT COUNT(*) FROM recipe_logos WHERE recipe_id = ?", (rid,)).fetchone()[0]
        assert cnt == 0


def test_dashboard_keg_logo_and_backup_integrity(client: TestClient, tmp_path: Path) -> None:
    rec = client.post(
        "/api/v1/recipes",
        json=_sample_recipe_payload(name="Redwood Amber", write_up="Toasty caramel amber ale."),
    ).json()
    rid = rec["id"]

    up = client.post(
        f"/api/v1/recipes/{rid}/logo",
        files={"file": ("redwood.png", VALID_PNG, "image/png")},
    )
    assert up.status_code == 200
    expected_logo_url = up.json()["logo_url"]
    assert expected_logo_url is not None

    # Create batch and move it to serving on KEG-01
    batch_resp = client.post("/api/v1/batches", json={"recipe_id": rid})
    assert batch_resp.status_code == 201, batch_resp.text
    batch_id = batch_resp.json()["id"]

    vessels = client.get("/api/v1/vessels").json()
    keg1 = next(v for v in vessels if v["vessel_code"] == "KEG-01")
    kegged = client.post(
        f"/api/v1/batches/{batch_id}/keg",
        json={
            "keg_vessel_id": keg1["id"],
            "kegged_at": "2027-01-10",
            "actual_fg": 1.012,
            "carbonation_vol_co2": 2.4,
            "tap_slot": "Tap 1",
        },
    )
    assert kegged.status_code == 200, kegged.text

    # Dashboard keg card and recent_recipes both expose logo_url
    dash = client.get("/api/v1/dashboard").json()
    dash_keg1 = next(k for k in dash["kegs"] if k["id"] == keg1["id"])
    assert dash_keg1["active_batch"]["logo_url"] == expected_logo_url
    assert dash_keg1["active_batch"]["recipe_id"] == rid

    recent_match = next(r for r in dash["recent_recipes"] if r["id"] == rid)
    assert recent_match["logo_url"] == expected_logo_url

    # Single-file SQLite backup contains both recipe_logos blob and write_up
    backup_resp = client.get("/api/v1/backup/download")
    assert backup_resp.status_code == 200
    backup_file = tmp_path / "downloaded_backup.db"
    backup_file.write_bytes(backup_resp.content)
    bconn = sqlite3.connect(str(backup_file))
    bconn.row_factory = sqlite3.Row
    try:
        logo_row = bconn.execute(
            "SELECT content_type, data FROM recipe_logos WHERE recipe_id = ?",
            (rid,),
        ).fetchone()
        assert logo_row is not None
        assert logo_row["content_type"] == "image/png"
        assert bytes(logo_row["data"]) == VALID_PNG

        rec_row = bconn.execute("SELECT write_up FROM recipes WHERE id = ?", (rid,)).fetchone()
        assert rec_row["write_up"] == "Toasty caramel amber ale."
    finally:
        bconn.close()

    # Removing recipe logo sets keg.active_batch.logo_url to None
    assert client.delete(f"/api/v1/recipes/{rid}/logo").status_code == 200
    dash_no_logo = client.get("/api/v1/dashboard").json()
    dash_keg1_after = next(k for k in dash_no_logo["kegs"] if k["id"] == keg1["id"])
    assert dash_keg1_after["active_batch"]["logo_url"] is None

    # Re-upload logo then delete recipe -> keg stays serving with recipe_id=None and logo_url=None
    assert client.post(
        f"/api/v1/recipes/{rid}/logo",
        files={"file": ("redwood.png", VALID_PNG, "image/png")},
    ).status_code == 200
    assert client.delete(f"/api/v1/recipes/{rid}").status_code == 204

    dash_detached = client.get("/api/v1/dashboard").json()
    dash_keg1_detached = next(k for k in dash_detached["kegs"] if k["id"] == keg1["id"])
    assert dash_keg1_detached["active_batch"]["id"] == batch_id
    assert dash_keg1_detached["active_batch"]["recipe_id"] is None
    assert dash_keg1_detached["active_batch"]["logo_url"] is None
