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
