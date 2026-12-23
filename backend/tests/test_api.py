from __future__ import annotations

from fastapi.testclient import TestClient


def test_seeded_defaults_and_health(client: TestClient):
    r = client.get("/api/v1/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"

    eq = client.get("/api/v1/equipment-profiles").json()
    assert len(eq) == 1
    assert eq[0]["name"] == "BrewZilla / RoboBrew 65L (10 gal)"
    assert eq[0]["is_default"] is True

    locs = client.get("/api/v1/locations").json()
    assert locs == []

    vendors = client.get("/api/v1/vendors").json()
    assert [v["name"] for v in vendors[:3]] == ["MoreBeer", "Williams Brewing", "Great Fermentations"]

    vessels = client.get("/api/v1/vessels").json()
    assert any(v["vessel_code"] == "FV-1" for v in vessels)
    assert any(v["vessel_code"] == "KEG-01" for v in vessels)


def test_inventory_crud_adjust_and_ledger(client: TestClient):
    create_resp = client.post(
        "/api/v1/inventory",
        json={
            "name": "2-Row Malt - Briess Malting",
            "category": "fermentable",
            "quantity": 22679.6,
            "unit_kind": "mass_g",
            "color_lovibond": 1.8,
            "location_text": "Grain Bin #1 (Base Malts)",
            "supplier_name": "MoreBeer",
            "supplier_url": "https://morebeer.com/products/2row-malt-briess-malting?_pos=1&_psq=2-row",
            "manufacturer_brand": "Briess",
        },
    )
    assert create_resp.status_code == 201
    item = create_resp.json()
    assert item["supplier_url"] == "https://morebeer.com/products/2row-malt-briess-malting"
    assert item["color_lovibond"] == 1.8

    adj = client.post(f"/api/v1/inventory/{item['id']}/adjust", json={"mode": "delta", "amount": -4535.92, "notes": "Test brew"})
    assert adj.status_code == 200
    assert abs(adj.json()["quantity"] - 18143.68) < 0.1

    txs = client.get(f"/api/v1/inventory/{item['id']}/transactions").json()
    assert len(txs) == 2
    assert txs[0]["transaction_type"] == "manual_adjust"


def test_library_aha_import_promote_and_recipe_scale(client: TestClient):
    aha_resp = client.post(
        "/api/v1/library/import/aha",
        json={
            "url": "https://homebrewersassociation.org/homebrew-recipe/test-apa",
            "raw_text": (
                "Big Trees Test APA\n"
                "Style: American Pale Ale\n"
                "Batch Size: 5 gallons\n"
                "10 lb. 2-Row Malt\n"
                "1.5 oz. Cascade pellets, 5.5% a.a. (60 min)\n"
                "1 pkg SafAle US-05 yeast\n"
            ),
        },
    )
    assert aha_resp.status_code == 200
    preview = aha_resp.json()
    assert preview["recipe"]["name"] == "Big Trees Test APA"

    commit = client.post("/api/v1/library", json=preview["recipe"])
    assert commit.status_code == 201
    lib_id = commit.json()["id"]

    # Promote to active Recipes
    promoted = client.post(f"/api/v1/library/{lib_id}/promote")
    assert promoted.status_code == 201
    rec = promoted.json()
    assert rec["source_library_id"] == lib_id
    assert rec["og"] > 1.045

    # Scale to 10 gal
    scaled = client.post(
        f"/api/v1/recipes/{rec['id']}/scale",
        json={"target_batch_size_ml": 37854.12},
    )
    assert scaled.status_code == 200
    assert abs(scaled.json()["batch_size_ml"] - 37854.12) < 1.0
    assert abs(scaled.json()["og"] - rec["og"]) < 0.002


def test_settings_masking_and_backup_download(client: TestClient):
    put_r = client.put(
        "/api/v1/settings",
        json={
            "units": {"unit_system": "imperial", "hop_unit": "g"},
            "brewery": {"name": "Big Trees Brewing"},
            "brewfather": {"user_id": "bf_user", "api_key": "super_secret_key"},
        },
    )
    assert put_r.status_code == 200
    data = put_r.json()
    assert data["brewfather"]["has_api_key"] is True
    assert data["brewfather"]["api_key"] == ""

    bak = client.get("/api/v1/backup/download")
    assert bak.status_code == 200
    assert bak.content.startswith(b"SQLite format 3")


def test_water_equations_settings_defaults_and_live_calculation_override(client: TestClient):
    s = client.get("/api/v1/settings")
    assert s.status_code == 200
    weq = s.json()["water_equations"]
    assert weq["water_to_grist_ml_g"] == 2.8
    assert weq["grain_absorption_ml_g"] == 1.0
    assert weq["grain_temp_c"] == 20.0
    assert weq["strike_temp_constant"] == 0.2
    assert weq["no_sparge"] is False

    calc_payload = {
        "recipe_spec": {
            "fermentables": [{"name": "2-Row", "amount_g": 4535.92, "color_lovibond": 2.0, "potential_sg": 1.037, "type": "grain"}],
            "hops": [],
            "yeasts": [],
            "mash_steps": [{"name": "Saccharification", "step_type": "temperature", "target_temp_c": 66.7, "duration_min": 60}],
            "boil_time_min": 60,
        },
        "batch_size_ml": 18927.06,
        "efficiency_pct": 75.0,
    }
    before = client.post("/api/v1/recipes/calculate", json=calc_payload).json()
    assert before["sparge_water_ml"] > 0

    # Adjust water constants at same mash ratio: colder grain + higher strike constant raises strike temp
    upd1 = client.put(
        "/api/v1/settings",
        json={
            "units": s.json()["units"],
            "brewery": s.json()["brewery"],
            "brewfather": {},
            "water_equations": {
                **weq,
                "boil_off_rate_ml_hr": 5000.0,
                "grain_temp_c": 15.0,
                "strike_temp_constant": 0.22,
            },
        },
    )
    assert upd1.status_code == 200
    assert upd1.json()["water_equations"]["strike_temp_constant"] == 0.22
    after1 = client.post("/api/v1/recipes/calculate", json=calc_payload).json()
    assert after1["pre_boil_volume_ml"] > before["pre_boil_volume_ml"]
    assert after1["strike_water_temp_c"] > before["strike_water_temp_c"]

    # Enabling no_sparge moves all water into strike and zeroes sparge
    upd2 = client.put(
        "/api/v1/settings",
        json={
            "units": s.json()["units"],
            "brewery": s.json()["brewery"],
            "brewfather": {},
            "water_equations": {**upd1.json()["water_equations"], "no_sparge": True},
        },
    )
    assert upd2.status_code == 200
    assert upd2.json()["water_equations"]["no_sparge"] is True
    after2 = client.post("/api/v1/recipes/calculate", json=calc_payload).json()
    assert after2["sparge_water_ml"] == 0.0
    assert after2["strike_water_ml"] == after2["total_water_ml"]


def test_vessel_edit_id_and_empty_or_recipe_description(client: TestClient):
    vessels = client.get("/api/v1/vessels").json()
    fv1 = next(v for v in vessels if v["vessel_code"] == "FV-1")
    fv2 = next(v for v in vessels if v["vessel_code"] == "FV-2")

    # Update ID and set description to a recipe name
    upd = client.put(
        f"/api/v1/vessels/{fv1['id']}",
        json={
            "vessel_code": "FV-1A",
            "name": "Big Trees West Coast IPA",
            "vessel_type": fv1["vessel_type"],
            "capacity_ml": fv1["capacity_ml"],
            "status": fv1["status"],
            "tap_slot": fv1["tap_slot"],
            "notes": fv1["notes"],
        },
    )
    assert upd.status_code == 200
    assert upd.json()["vessel_code"] == "FV-1A"
    assert upd.json()["name"] == "Big Trees West Coast IPA"

    # Clear description to empty string
    cleared = client.put(
        f"/api/v1/vessels/{fv1['id']}",
        json={
            "vessel_code": "FV-1A",
            "name": "",
            "vessel_type": fv1["vessel_type"],
            "capacity_ml": fv1["capacity_ml"],
            "status": fv1["status"],
            "tap_slot": fv1["tap_slot"],
            "notes": fv1["notes"],
        },
    )
    assert cleared.status_code == 200
    assert cleared.json()["name"] == ""

    # Duplicate vessel_code on update returns 409 Conflict
    dup = client.put(
        f"/api/v1/vessels/{fv1['id']}",
        json={
            "vessel_code": fv2["vessel_code"],
            "name": "",
            "vessel_type": fv1["vessel_type"],
            "capacity_ml": fv1["capacity_ml"],
            "status": fv1["status"],
            "tap_slot": fv1["tap_slot"],
            "notes": fv1["notes"],
        },
    )
    assert dup.status_code == 409

    # Create vessel with empty description succeeds
    created = client.post(
        "/api/v1/vessels",
        json={
            "vessel_code": "KEG-99",
            "name": "",
            "vessel_type": "keg",
            "capacity_ml": 18927.06,
            "status": "available",
            "notes": "",
        },
    )
    assert created.status_code == 201
    assert created.json()["vessel_code"] == "KEG-99"
    assert created.json()["name"] == ""


def test_inventory_patch_category_and_unit_kind(client: TestClient):
    create_resp = client.post(
        "/api/v1/inventory",
        json={
            "name": "Mystery Brewing Ingredient",
            "category": "misc",
            "quantity": 453.59,
            "unit_kind": "mass_g",
            "location_text": "Shelf A",
            "supplier_name": "MoreBeer",
            "supplier_url": "https://morebeer.com/products/mystery-brewing-ingredient",
        },
    )
    assert create_resp.status_code == 201
    item_id = create_resp.json()["id"]

    # Switch misc -> fermentable
    r1 = client.patch(f"/api/v1/inventory/{item_id}", json={"category": "fermentable"})
    assert r1.status_code == 200
    assert r1.json()["category"] == "fermentable"
    assert r1.json()["unit_kind"] == "mass_g"

    # Switch fermentable -> hop
    r2 = client.patch(f"/api/v1/inventory/{item_id}", json={"category": "hop"})
    assert r2.status_code == 200
    assert r2.json()["category"] == "hop"
    assert r2.json()["unit_kind"] == "mass_g"

    # Switch hop -> yeast (switches unit_kind to count)
    r3 = client.patch(f"/api/v1/inventory/{item_id}", json={"category": "yeast", "quantity": 3})
    assert r3.status_code == 200
    assert r3.json()["category"] == "yeast"
    assert r3.json()["unit_kind"] == "count"
    assert r3.json()["quantity"] == 3.0

    # Verify it appears under category=yeast filter
    yeast_items = client.get("/api/v1/inventory", params={"category": "yeast"}).json()
    assert any(i["id"] == item_id for i in yeast_items)

    # Switch yeast -> fermentable (restores unit_kind to mass_g)
    r4 = client.patch(f"/api/v1/inventory/{item_id}", json={"category": "fermentable", "quantity": 907.18})
    assert r4.status_code == 200
    assert r4.json()["category"] == "fermentable"
    assert r4.json()["unit_kind"] == "mass_g"


def test_settings_aha_credentials_masking_and_persistence(client):
    from carson.db import get_db
    from carson.routers.settings import load_aha_credentials

    # Save AHA credentials
    resp = client.put(
        "/api/v1/settings",
        json={"aha": {"username": "brewer@example.com", "password": "super-secret-aha-password"}},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["aha"]["username"] == "brewer@example.com"
    assert body["aha"]["has_password"] is True
    assert body["aha"]["password"] == ""

    # Server-side helper loads raw password
    with get_db() as conn:
        u, p = load_aha_credentials(conn)
    assert (u, p) == ("brewer@example.com", "super-secret-aha-password")

    # Updating username without resending password preserves saved password
    resp2 = client.put(
        "/api/v1/settings",
        json={"aha": {"username": "brad@bigtrees.beer"}},
    )
    assert resp2.status_code == 200
    assert resp2.json()["aha"]["has_password"] is True
    assert resp2.json()["aha"]["password"] == ""
    with get_db() as conn:
        u2, p2 = load_aha_credentials(conn)
    assert (u2, p2) == ("brad@bigtrees.beer", "super-secret-aha-password")

    # Explicit clear_password wipes stored password
    resp3 = client.put(
        "/api/v1/settings",
        json={"aha": {"username": "brad@bigtrees.beer", "clear_password": True}},
    )
    assert resp3.status_code == 200
    assert resp3.json()["aha"]["has_password"] is False
