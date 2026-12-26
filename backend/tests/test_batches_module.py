from __future__ import annotations

from fastapi.testclient import TestClient

from carson.db import get_db, new_id, utc_now
from carson.engine.units import normalize_ingredient_name


def _seed_inventory_and_recipes(client: TestClient) -> dict[str, str]:
    """Seed two approved-vendor inventory items (one with enough for 1 batch, not 2) and two recipes."""
    vendors = client.get("/api/v1/vendors").json()
    morebeer = next(v for v in vendors if "morebeer" in v["name"].lower())
    williams = next(v for v in vendors if "williams" in v["name"].lower())
    now = utc_now()

    pale_id = new_id()
    citra_id = new_id()
    us05_id = new_id()

    with get_db() as conn:
        conn.execute(
            """
            INSERT INTO inventory_items (
                id, name, normalized_name, category, quantity, unit_kind,
                color_lovibond, location_text, vendor_id, supplier_name, supplier_url,
                created_at, updated_at
            ) VALUES (?, ?, ?, 'fermentable', ?, 'mass_g', 2.0, 'Grain Bin #1', ?, ?, ?, ?, ?)
            """,
            (
                pale_id,
                "Rahr Pale 2-Row",
                normalize_ingredient_name("Rahr Pale 2-Row"),
                6000.0,  # 6 kg on hand -> enough for 1 batch (5 kg), short by 4 kg for 2 batches (10 kg)
                morebeer["id"],
                morebeer["name"],
                "https://www.morebeer.com/products/rahr-2row-malt.html",
                now,
                now,
            ),
        )
        conn.execute(
            """
            INSERT INTO inventory_items (
                id, name, normalized_name, category, quantity, unit_kind,
                alpha_acid_pct, location_text, vendor_id, supplier_name, supplier_url,
                created_at, updated_at
            ) VALUES (?, ?, ?, 'hop', ?, 'mass_g', 12.0, 'Hop Freezer', ?, ?, ?, ?, ?)
            """,
            (
                citra_id,
                "Citra Pellets",
                normalize_ingredient_name("Citra Pellets"),
                50.0,  # 50 g on hand -> short even for 1 batch (100 g)
                williams["id"],
                williams["name"],
                "https://www.williamsbrewing.com/citra-hops",
                now,
                now,
            ),
        )
        conn.execute(
            """
            INSERT INTO inventory_items (
                id, name, normalized_name, category, quantity, unit_kind,
                location_text, vendor_id, supplier_name, supplier_url,
                created_at, updated_at
            ) VALUES (?, ?, ?, 'yeast', ?, 'count', 'Yeast Fridge', ?, ?, ?, ?, ?)
            """,
            (
                us05_id,
                "SafAle US-05",
                normalize_ingredient_name("SafAle US-05"),
                5.0,
                morebeer["id"],
                morebeer["name"],
                "https://www.morebeer.com/products/safale-us05.html",
                now,
                now,
            ),
        )

    r1 = client.post(
        "/api/v1/recipes",
        json={
            "name": "West Coast IPA",
            "style_name": "American IPA",
            "batch_size_ml": 18927.06,
            "boil_time_min": 60,
            "efficiency_pct": 75.0,
            "recipe_spec": {
                "fermentables": [
                    {
                        "name": "Rahr Pale 2-Row",
                        "amount_g": 5000.0,
                        "color_lovibond": 2.0,
                        "potential_sg": 1.037,
                        "inventory_item_id": pale_id,
                    },
                    {
                        "name": "Crystal 40L",
                        "amount_g": 500.0,
                        "color_lovibond": 40.0,
                        "potential_sg": 1.034,
                    },
                ],
                "hops": [
                    {
                        "name": "Citra Pellets",
                        "amount_g": 100.0,
                        "alpha_acid_pct": 12.0,
                        "use": "boil",
                        "time_min": 60.0,
                        "inventory_item_id": citra_id,
                    },
                    {
                        "name": "Citra Pellets",
                        "amount_g": 56.0,
                        "alpha_acid_pct": 12.0,
                        "use": "dry_hop",
                        "time_min": 4.0,
                        "inventory_item_id": citra_id,
                    },
                ],
                "yeasts": [
                    {
                        "name": "SafAle US-05",
                        "amount_count": 1.0,
                        "attenuation_pct": 81.0,
                        "inventory_item_id": us05_id,
                    }
                ],
                "mash_steps": [{"name": "Saccharification", "target_temp_c": 66.7, "duration_min": 60}],
                "fermentation_steps": [
                    {"name": "Primary", "target_temp_c": 19.4, "duration_days": 10},
                    {"name": "Cold Crash", "target_temp_c": 2.0, "duration_days": 4},
                ],
                "boil_time_min": 60,
                "carbonation_vol_co2": 2.4,
            },
        },
    )
    assert r1.status_code == 201, r1.text

    r2 = client.post(
        "/api/v1/recipes",
        json={
            "name": "Big Trees Pale Ale",
            "style_name": "American Pale Ale",
            "batch_size_ml": 18927.06,
            "boil_time_min": 60,
            "efficiency_pct": 75.0,
            "recipe_spec": {
                "fermentables": [
                    {
                        "name": "Rahr Pale 2-Row",
                        "amount_g": 4500.0,
                        "color_lovibond": 2.0,
                        "potential_sg": 1.037,
                        "inventory_item_id": pale_id,
                    }
                ],
                "hops": [
                    {
                        "name": "Citra Pellets",
                        "amount_g": 30.0,
                        "alpha_acid_pct": 12.0,
                        "use": "boil",
                        "time_min": 15.0,
                        "inventory_item_id": citra_id,
                    }
                ],
                "yeasts": [
                    {
                        "name": "SafAle US-05",
                        "amount_count": 1.0,
                        "attenuation_pct": 81.0,
                        "inventory_item_id": us05_id,
                    }
                ],
                "boil_time_min": 60,
                "carbonation_vol_co2": 2.3,
            },
        },
    )
    assert r2.status_code == 201, r2.text

    return {
        "pale_id": pale_id,
        "citra_id": citra_id,
        "us05_id": us05_id,
        "r1_id": r1.json()["id"],
        "r2_id": r2.json()["id"],
    }


def test_stage1_schedule_preview_save_reorder_past_brews_and_orders(client: TestClient) -> None:
    ids = _seed_inventory_and_recipes(client)
    today = "2026-12-22"

    # 1. Stateless preview with 2 batches (does not write to DB)
    preview = client.post(
        "/api/v1/schedule/preview",
        json={
            "local_date": today,
            "entries": [
                {"client_temp_id": "t1", "recipe_id": ids["r1_id"], "scheduled_brew_date": "2026-12-27", "schedule_order": 0},
                {"client_temp_id": "t2", "recipe_id": ids["r2_id"], "scheduled_brew_date": "2027-01-03", "schedule_order": 1},
            ],
        },
    )
    assert preview.status_code == 200, preview.text
    pdata = preview.json()
    assert len(pdata["current_schedule"]) == 2
    assert pdata["shortage_count"] == 3  # Pale 2-Row (need 9500 vs 6000), Citra (need 186 vs 50), Crystal 40L (unmatched 500)

    pale_imp = next(i for i in pdata["ingredient_impacts"] if i["inventory_item_id"] == ids["pale_id"])
    assert pale_imp["total_required"] == 9500.0
    assert pale_imp["on_hand_quantity"] == 6000.0
    assert pale_imp["net_remaining"] == -3500.0
    assert pale_imp["shortage_quantity"] == 3500.0
    assert pale_imp["has_shortage"] is True
    # Soonest date first: 2026-12-27 (5000g -> +1000g left), then 2027-01-03 (4500g -> -3500g)
    assert pdata["current_schedule"][0]["scheduled_brew_date"] == "2026-12-27"
    assert pdata["current_schedule"][1]["scheduled_brew_date"] == "2027-01-03"
    assert pale_imp["contributions"][0]["causes_shortage"] is False
    assert pale_imp["contributions"][0]["running_balance_after"] == 1000.0
    assert pale_imp["contributions"][1]["causes_shortage"] is True
    assert pale_imp["contributions"][1]["running_balance_after"] == -3500.0

    # Confirm DB still has 0 saved batches (Cancel semantics)
    persisted_before = client.get(f"/api/v1/schedule?local_date={today}").json()
    assert len(persisted_before["current_schedule"]) == 0

    # 2. Save schedule atomically (also add a past brew dated < today)
    saved = client.put(
        "/api/v1/schedule",
        json={
            "local_date": today,
            "entries": [
                {"recipe_id": ids["r1_id"], "scheduled_brew_date": "2026-12-27", "schedule_order": 0},
                {"recipe_id": ids["r2_id"], "scheduled_brew_date": "2027-01-03", "schedule_order": 1},
                {"recipe_id": ids["r2_id"], "scheduled_brew_date": "2026-12-10", "schedule_order": 2},
            ],
        },
    )
    assert saved.status_code == 200, saved.text
    sdata = saved.json()
    assert len(sdata["current_schedule"]) == 2
    assert len(sdata["past_brews"]) == 1
    assert sdata["past_brews"][0]["scheduled_brew_date"] == "2026-12-10"
    assert sdata["past_brews"][0]["is_past"] is True
    # Past brew (4500g pale) must be EXCLUDED from Current Brew Schedule totals!
    pale_after_save = next(i for i in sdata["ingredient_impacts"] if i["inventory_item_id"] == ids["pale_id"])
    assert pale_after_save["total_required"] == 9500.0

    # 3. Reschedule Past Brew to future date -> moves into Current Brew Schedule & recalculates totals
    past_id = sdata["past_brews"][0]["id"]
    moved = client.patch(
        f"/api/v1/schedule/past/{past_id}",
        json={"scheduled_brew_date": "2027-01-10", "local_date": today},
    )
    assert moved.status_code == 200, moved.text
    mdata = moved.json()
    assert len(mdata["past_brews"]) == 0
    assert len(mdata["current_schedule"]) == 3
    pale_after_move = next(i for i in mdata["ingredient_impacts"] if i["inventory_item_id"] == ids["pale_id"])
    assert pale_after_move["total_required"] == 14000.0  # 5000 + 4500 + 4500

    # 4. Move one batch back into past and delete it via DELETE /schedule/past/{id}
    back_to_past = client.patch(
        f"/api/v1/schedule/past/{past_id}",
        json={"scheduled_brew_date": "2026-12-01", "local_date": today},
    ).json()
    assert len(back_to_past["past_brews"]) == 1
    deleted = client.delete(f"/api/v1/schedule/past/{past_id}?local_date={today}")
    assert deleted.status_code == 200
    assert len(deleted.json()["past_brews"]) == 0
    assert len(deleted.json()["current_schedule"]) == 2

    # 5. Verify Current Brew Schedule and All Batches both sort soonest date at the top (ASC)
    b0 = deleted.json()["current_schedule"][0]
    b1 = deleted.json()["current_schedule"][1]
    assert b0["scheduled_brew_date"] == "2026-12-27"
    assert b1["scheduled_brew_date"] == "2027-01-03"
    # Even if submitted out of date order, save keeps soonest date at top
    resaved = client.put(
        "/api/v1/schedule",
        json={
            "local_date": today,
            "entries": [
                {"id": b1["id"], "recipe_id": b1["recipe_id"], "scheduled_brew_date": "2027-01-03", "schedule_order": 0},
                {"id": b0["id"], "recipe_id": b0["recipe_id"], "scheduled_brew_date": "2026-12-27", "schedule_order": 1},
            ],
        },
    ).json()
    assert resaved["current_schedule"][0]["scheduled_brew_date"] == "2026-12-27"
    assert resaved["current_schedule"][1]["scheduled_brew_date"] == "2027-01-03"
    all_batches = client.get("/api/v1/batches").json()
    assert all_batches[0]["scheduled_brew_date"] == "2026-12-27"
    assert all_batches[1]["scheduled_brew_date"] == "2027-01-03" 

    # 6. Generate Supplier-Grouped Order List from saved schedule
    orders_res = client.post(f"/api/v1/schedule/generate-orders?local_date={today}")
    assert orders_res.status_code == 200, orders_res.text
    odata = orders_res.json()
    # Groups sorted by vendor priority: MoreBeer -> Williams Brewing -> Unassigned Vendor
    supplier_names = [g["supplier_name"] for g in odata["groups"]]
    assert supplier_names[0] == "MoreBeer"
    assert "Williams Brewing" in supplier_names
    assert supplier_names[-1] == "Unassigned Vendor"

    morebeer_items = odata["groups"][0]["items"]
    pale_order = next(i for i in morebeer_items if i["inventory_item_id"] == ids["pale_id"])
    assert pale_order["quantity_needed"] == 3500.0
    assert pale_order["supplier_url"] == "https://www.morebeer.com/products/rahr-2row-malt.html"
    assert len(pale_order["source_batch_ids"]) == 2

    # Mark Pale ordered, regenerate orders -> should NOT duplicate Pale order!
    marked = client.patch(f"/api/v1/orders/{pale_order['id']}", json={"status": "ordered"})
    assert marked.status_code == 200
    regen = client.post(f"/api/v1/schedule/generate-orders?local_date={today}").json()
    pale_orders_after_regen = [
        it for g in regen["groups"] for it in g["items"] if it["inventory_item_id"] == ids["pale_id"]
    ]
    assert len(pale_orders_after_regen) == 1
    assert pale_orders_after_regen[0]["status"] == "ordered"

    # Receive Pale order into inventory -> stock increments from 6000 -> 9500 & ledger records 'order_received'
    rec = client.post(
        f"/api/v1/orders/{pale_order['id']}/receive",
        json={"quantity_received": 3500.0, "notes": "Delivered"},
    )
    assert rec.status_code == 200, rec.text
    inv_pale = client.get(f"/api/v1/inventory/{ids['pale_id']}").json()
    assert inv_pale["quantity"] == 9500.0
    txs = client.get(f"/api/v1/inventory/{ids['pale_id']}/transactions").json()
    assert any(t["transaction_type"] == "order_received" and t["delta_quantity"] == 3500.0 for t in txs)


def test_stages_2_to_5_prep_brewday_fermentation_keg_kick_lifecycle(client: TestClient) -> None:
    ids = _seed_inventory_and_recipes(client)

    # Create a single batch from Recipe 2
    created = client.post(
        "/api/v1/batches",
        json={"recipe_id": ids["r2_id"], "scheduled_brew_date": "2026-12-28"},
    )
    assert created.status_code == 201, created.text
    batch = created.json()
    batch_id = batch["id"]
    assert batch["batch_number"] == 1
    assert batch["brew_day_plan"]["strike_water_ml"] > 0
    assert batch["brew_day_plan"]["strike_water_temp_c"] > 60
    assert len(batch["brew_day_plan"]["mash_steps"]) >= 2  # Saccharification + Mash Out
    assert len(batch["ingredients"]) == 3

    # Stage 2: Check off ingredients on Prep / Pull Sheet (with override on Pale)
    for ing in batch["ingredients"]:
        override = 4550.0 if ing["inventory_item_id"] == ids["pale_id"] else ing["required_quantity"]
        r = client.patch(
            f"/api/v1/batches/{batch_id}/ingredients/{ing['id']}/pull",
            json={"pulled": True, "actual_pulled_quantity": override},
        )
        assert r.status_code == 200, r.text

    # Commit Prep -> atomic inventory deduction
    prepped = client.post(f"/api/v1/batches/{batch_id}/commit-prep")
    assert prepped.status_code == 200, prepped.text
    assert prepped.json()["status"] == "prepped"
    assert prepped.json()["inventory_deducted_at"] is not None

    # Verify inventory was deducted accurately (6000 - 4550 = 1450)
    assert client.get(f"/api/v1/inventory/{ids['pale_id']}").json()["quantity"] == 1450.0
    assert client.get(f"/api/v1/inventory/{ids['citra_id']}").json()["quantity"] == 20.0
    assert client.get(f"/api/v1/inventory/{ids['us05_id']}").json()["quantity"] == 4.0

    # Guard against double-deduction -> 409 Conflict
    dup = client.post(f"/api/v1/batches/{batch_id}/commit-prep")
    assert dup.status_code == 409

    # Undo Prep -> restores exact inventory balances via batch_pull_reversal
    undone = client.post(f"/api/v1/batches/{batch_id}/undo-prep")
    assert undone.status_code == 200, undone.text
    assert undone.json()["inventory_deducted_at"] is None
    assert client.get(f"/api/v1/inventory/{ids['pale_id']}").json()["quantity"] == 6000.0
    assert client.get(f"/api/v1/inventory/{ids['citra_id']}").json()["quantity"] == 50.0
    assert client.get(f"/api/v1/inventory/{ids['us05_id']}").json()["quantity"] == 5.0

    # Re-commit Prep and move into Stage 3 (Brew Day Actuals)
    assert client.post(f"/api/v1/batches/{batch_id}/commit-prep").status_code == 200
    brewed = client.patch(
        f"/api/v1/batches/{batch_id}",
        json={
            "status": "brewing",
            "actual_preboil_sg": 1.044,
            "actual_og": 1.054,
            "actual_fermenter_vol_ml": 19000.0,
            "actual_mash_temp_c": 66.5,
            "actual_mash_ph": 5.32,
            "brew_day_notes": "Smooth mash, hit OG right on target.",
        },
    )
    assert brewed.status_code == 200
    assert brewed.json()["status"] == "brewing"
    assert brewed.json()["actual_og"] == 1.054

    # Stage 4: Start Fermentation in FV-1
    vessels = client.get("/api/v1/vessels").json()
    fv1 = next(v for v in vessels if v["vessel_code"] == "FV-1")
    keg1 = next(v for v in vessels if v["vessel_code"] == "KEG-01")

    ferm = client.post(
        f"/api/v1/batches/{batch_id}/start-fermentation",
        json={
            "fermenter_vessel_id": fv1["id"],
            "fermentation_started_at": "2026-12-28",
            "target_ferm_temp_c": 19.5,
        },
    )
    assert ferm.status_code == 200, ferm.text
    fdata = ferm.json()
    assert fdata["status"] == "fermenting"
    assert fdata["fermenter_code_snapshot"] == "FV-1"

    # Verify FV-1 is now in_use and cannot be double-booked
    vessels_now = client.get("/api/v1/vessels").json()
    assert next(v for v in vessels_now if v["id"] == fv1["id"])["status"] == "in_use"

    other_batch = client.post("/api/v1/batches", json={"recipe_id": ids["r1_id"]}).json()
    conflict = client.post(
        f"/api/v1/batches/{other_batch['id']}/start-fermentation",
        json={"fermenter_vessel_id": fv1["id"]},
    )
    assert conflict.status_code == 409

    # Log manual and Tilt webhook readings
    r_add = client.post(
        f"/api/v1/batches/{batch_id}/readings",
        json={"recorded_at": "2027-01-04T12:00:00Z", "gravity_sg": 1.012, "temperature_c": 19.8, "source": "tilt", "notes": "Day 7 Tilt reading"},
    )
    assert r_add.status_code == 201, r_add.text
    readings = r_add.json()["readings"]
    assert len(readings) == 2  # initial OG + Tilt reading
    assert readings[-1]["apparent_attenuation_pct"] > 70.0
    assert readings[-1]["abv_pct"] > 5.0

    # Dashboard shows active batch inside FV-1
    dash_ferm = client.get("/api/v1/dashboard").json()
    dash_fv1 = next(v for v in dash_ferm["fermenters"] if v["id"] == fv1["id"])
    assert dash_fv1["active_batch"]["id"] == batch_id
    assert dash_fv1["active_batch"]["name"] == "Big Trees Pale Ale"

    # Stage 5: Package to KEG-01 -> releases FV-1 to cleaning, computes final ABV, enters serving
    kegged = client.post(
        f"/api/v1/batches/{batch_id}/keg",
        json={
            "keg_vessel_id": keg1["id"],
            "kegged_at": "2027-01-10",
            "actual_fg": 1.011,
            "carbonation_vol_co2": 2.4,
            "release_fermenter_status": "cleaning",
            "tap_slot": "Tap 1",
        },
    )
    assert kegged.status_code == 200, kegged.text
    kdata = kegged.json()
    assert kdata["status"] == "serving"
    assert kdata["keg_code_snapshot"] == "KEG-01"
    assert kdata["actual_abv_pct"] > 5.5

    vessels_after_keg = client.get("/api/v1/vessels").json()
    assert next(v for v in vessels_after_keg if v["id"] == fv1["id"])["status"] == "cleaning"
    assert next(v for v in vessels_after_keg if v["id"] == keg1["id"])["status"] == "in_use"

    # Dashboard shows active tap in KEG-01
    dash_keg = client.get("/api/v1/dashboard").json()
    dash_k1 = next(v for v in dash_keg["kegs"] if v["id"] == keg1["id"])
    assert dash_k1["active_batch"]["id"] == batch_id
    assert dash_k1["active_batch"]["actual_abv_pct"] == kdata["actual_abv_pct"]

    # Mark Keg Kicked -> releases KEG-01 to available and completes batch
    kicked = client.post(
        f"/api/v1/batches/{batch_id}/kick",
        json={
            "kicked_at": "2027-02-01",
            "release_keg_status": "available",
            "tasting_notes": "Crisp citrus finish, crowd favorite.",
        },
    )
    assert kicked.status_code == 200, kicked.text
    assert kicked.json()["status"] == "completed"
    assert kicked.json()["kicked_at"] == "2027-02-01"
    vessels_final = client.get("/api/v1/vessels").json()
    assert next(v for v in vessels_final if v["id"] == keg1["id"])["status"] == "available"


def test_stage3_complete_brewday_and_fermenter_reassignment(client: TestClient) -> None:
    ids = _seed_inventory_and_recipes(client)
    created = client.post(
        "/api/v1/batches",
        json={"recipe_id": ids["r2_id"], "scheduled_brew_date": "2026-12-27"},
    ).json()
    batch_id = created["id"]

    vessels = client.get("/api/v1/vessels").json()
    fv1 = next(v for v in vessels if v["vessel_code"] == "FV-1")
    fv2 = next(v for v in vessels if v["vessel_code"] == "FV-2")

    # Complete Brew Day directly from Stage 3: logs brewed_at, actual_og, assigns FV-1, transitions to fermenting
    res = client.post(
        f"/api/v1/batches/{batch_id}/complete-brewday",
        json={
            "brewed_at": "2026-12-28",
            "actual_og": 1.056,
            "fermenter_vessel_id": fv1["id"],
            "brew_day_notes": "Used kitchen timer; hit 1.056 OG cleanly.",
        },
    )
    assert res.status_code == 200, res.text
    b = res.json()
    assert b["status"] == "fermenting"
    assert b["brewed_at"] == "2026-12-28"
    assert b["scheduled_brew_date"] == "2026-12-27"  # kept separate from actual brewed_at
    assert b["actual_og"] == 1.056
    assert b["fermenter_code_snapshot"] == "FV-1"
    assert b["fermentation_started_at"] == "2026-12-28"
    assert len(b["readings"]) == 1

    # Reassign fermenter to FV-2 via complete-brewday -> releases FV-1 to available and marks FV-2 in_use
    res2 = client.post(
        f"/api/v1/batches/{batch_id}/complete-brewday",
        json={
            "brewed_at": "2026-12-28",
            "actual_og": 1.057,
            "fermenter_vessel_id": fv2["id"],
        },
    )
    assert res2.status_code == 200, res2.text
    assert res2.json()["fermenter_code_snapshot"] == "FV-2"
    v_after = {v["id"]: v["status"] for v in client.get("/api/v1/vessels").json()}
    assert v_after[fv1["id"]] == "available"
    assert v_after[fv2["id"]] == "in_use"


def test_prep_ingredient_substitution_commit_undo_and_revert(client: TestClient) -> None:
    """Verify Prep / Pull Sheet inventory substitution for missing/short ingredients, atomic deduction, undo, and revert."""
    ids = _seed_inventory_and_recipes(client)
    now = utc_now()
    crystal60_id = new_id()
    centennial_id = new_id()

    with get_db() as conn:
        conn.execute(
            """
            INSERT INTO inventory_items (
                id, name, normalized_name, category, quantity, unit_kind,
                color_lovibond, location_text, created_at, updated_at
            ) VALUES (?, ?, ?, 'fermentable', 2000.0, 'mass_g', 60.0, 'Specialty Rack', ?, ?)
            """,
            (crystal60_id, "Briess Caramel 60L", normalize_ingredient_name("Briess Caramel 60L"), now, now),
        )
        conn.execute(
            """
            INSERT INTO inventory_items (
                id, name, normalized_name, category, quantity, unit_kind,
                alpha_acid_pct, location_text, created_at, updated_at
            ) VALUES (?, ?, ?, 'hop', 300.0, 'mass_g', 10.0, 'Hop Freezer B', ?, ?)
            """,
            (centennial_id, "Centennial Pellets", normalize_ingredient_name("Centennial Pellets"), now, now),
        )

    # Create batch from Recipe 1 (has unmatched Crystal 40L and short Citra Pellets + unmatched Simcoe if present)
    created = client.post(
        "/api/v1/batches",
        json={"recipe_id": ids["r1_id"], "scheduled_brew_date": "2026-12-30"},
    )
    assert created.status_code == 201, created.text
    batch = created.json()
    batch_id = batch["id"]
    assert batch["status"] == "scheduled"

    crystal_ing = next(i for i in batch["ingredients"] if i["recipe_ingredient_name"] == "Crystal 40L")
    assert crystal_ing["allocation_status"] == "unmatched"
    assert crystal_ing["inventory_item_id"] is None

    # Guard: category mismatch -> 400
    bad_cat = client.patch(
        f"/api/v1/batches/{batch_id}/ingredients/{crystal_ing['id']}/substitute",
        json={"inventory_item_id": centennial_id},
    )
    assert bad_cat.status_code == 400

    # Substitute missing Crystal 40L with Briess Caramel 60L
    sub_grain = client.patch(
        f"/api/v1/batches/{batch_id}/ingredients/{crystal_ing['id']}/substitute",
        json={"inventory_item_id": crystal60_id},
    )
    assert sub_grain.status_code == 200, sub_grain.text
    updated = sub_grain.json()
    c_after = next(i for i in updated["ingredients"] if i["id"] == crystal_ing["id"])
    assert c_after["allocation_status"] == "substituted"
    assert c_after["inventory_item_id"] == crystal60_id
    assert c_after["inventory_item_name"] == "Briess Caramel 60L"
    assert c_after["recipe_ingredient_name"] == "Crystal 40L"
    assert c_after["color_lovibond"] == 60.0
    assert c_after["location_snapshot"] == "Specialty Rack"
    assert c_after["shortage_quantity"] == 0.0
    assert c_after["inventory_on_hand"] == 2000.0

    # Inventory reserved_quantity reflects the substitution
    inv_c60 = client.get(f"/api/v1/inventory/{crystal60_id}").json()
    assert inv_c60["reserved_quantity"] == 500.0

    # Substitute every hop in batch with Centennial Pellets (using AA%-adjusted weight on Citra)
    for hop_ing in [i for i in updated["ingredients"] if i["category"] == "hop"]:
        adj_qty = 120.0 if hop_ing["recipe_ingredient_name"] == "Citra Pellets" else hop_ing["required_quantity"]
        sub_hop = client.patch(
            f"/api/v1/batches/{batch_id}/ingredients/{hop_ing['id']}/substitute",
            json={"inventory_item_id": centennial_id, "actual_pulled_quantity": adj_qty},
        )
        assert sub_hop.status_code == 200, sub_hop.text
        updated = sub_hop.json()

    # All ingredients are now covered by stock -> batch auto-upgrades to ready_to_prep!
    assert updated["status"] == "ready_to_prep"
    citra_after = next(i for i in updated["ingredients"] if i["recipe_ingredient_name"] == "Citra Pellets")
    assert citra_after["allocation_status"] == "substituted"
    assert citra_after["inventory_item_name"] == "Centennial Pellets"
    assert citra_after["alpha_acid_pct"] == 10.0
    assert citra_after["actual_pulled_quantity"] == 120.0
    assert citra_after["location_snapshot"] == "Hop Freezer B"

    # Pull substituted Crystal 40L (now Briess Caramel 60L) and Citra (now Centennial 120g) and commit prep
    for ing_id in (crystal_ing["id"], citra_after["id"]):
        r = client.patch(
            f"/api/v1/batches/{batch_id}/ingredients/{ing_id}/pull",
            json={"pulled": True},
        )
        assert r.status_code == 200, r.text

    committed = client.post(f"/api/v1/batches/{batch_id}/commit-prep")
    assert committed.status_code == 200, committed.text
    assert committed.json()["status"] == "prepped"

    # Deducted from substituted SKUs, original Citra untouched!
    assert client.get(f"/api/v1/inventory/{crystal60_id}").json()["quantity"] == 1500.0
    assert client.get(f"/api/v1/inventory/{centennial_id}").json()["quantity"] == 180.0
    assert client.get(f"/api/v1/inventory/{ids['citra_id']}").json()["quantity"] == 50.0

    # Ledger note references substitution
    c60_txs = client.get(f"/api/v1/inventory/{crystal60_id}/transactions").json()
    assert any("sub for Crystal 40L" in t["notes"] for t in c60_txs)

    # Guard: cannot substitute after commit-prep -> 409 Conflict
    locked = client.patch(
        f"/api/v1/batches/{batch_id}/ingredients/{crystal_ing['id']}/substitute",
        json={"inventory_item_id": None},
    )
    assert locked.status_code == 409

    # Undo prep -> restores substituted SKUs AND preserves allocation_status == 'substituted'
    undone = client.post(f"/api/v1/batches/{batch_id}/undo-prep")
    assert undone.status_code == 200, undone.text
    assert client.get(f"/api/v1/inventory/{crystal60_id}").json()["quantity"] == 2000.0
    assert client.get(f"/api/v1/inventory/{centennial_id}").json()["quantity"] == 300.0
    c_undone = next(i for i in undone.json()["ingredients"] if i["id"] == crystal_ing["id"])
    assert c_undone["allocation_status"] == "substituted"
    assert c_undone["inventory_item_id"] == crystal60_id

    # Revert Crystal 40L substitution -> returns to unmatched & batch returns to scheduled
    reverted = client.patch(
        f"/api/v1/batches/{batch_id}/ingredients/{crystal_ing['id']}/substitute",
        json={"inventory_item_id": None},
    )
    assert reverted.status_code == 200, reverted.text
    rev_batch = reverted.json()
    assert rev_batch["status"] == "scheduled"
    c_rev = next(i for i in rev_batch["ingredients"] if i["id"] == crystal_ing["id"])
    assert c_rev["allocation_status"] == "unmatched"
    assert c_rev["inventory_item_id"] is None
    assert c_rev["color_lovibond"] == 40.0
    assert c_rev["location_snapshot"] == ""
    assert c_rev["pulled"] is False
    assert c_rev["actual_pulled_quantity"] is None

    # Revert Citra substitution -> re-links back to original Citra Pellets with shortage status & 12.0% AA
    rev_citra = client.patch(
        f"/api/v1/batches/{batch_id}/ingredients/{citra_after['id']}/substitute",
        json={"inventory_item_id": None},
    )
    assert rev_citra.status_code == 200, rev_citra.text
    citra_rev = next(i for i in rev_citra.json()["ingredients"] if i["id"] == citra_after["id"])
    assert citra_rev["inventory_item_id"] == ids["citra_id"]
    assert citra_rev["allocation_status"] == "shortage"
    assert citra_rev["alpha_acid_pct"] == 12.0
    assert citra_rev["actual_pulled_quantity"] is None


def test_schedule_refresh_and_inventory_update_sync(client: TestClient):
    ids = _seed_inventory_and_recipes(client)
    today = "2026-12-26"

    # Schedule West Coast IPA (needs 5000g Pale 2-Row, 500g Crystal 40L [unmatched], 156g Citra [50g on hand], 1 US-05)
    saved = client.put(
        "/api/v1/schedule",
        json={
            "local_date": today,
            "entries": [{"recipe_id": ids["r1_id"], "scheduled_brew_date": "2026-12-28", "schedule_order": 0}],
        },
    )
    assert saved.status_code == 200, saved.text
    sdata = saved.json()
    assert len(sdata["current_schedule"]) == 1
    assert sdata["current_schedule"][0]["status"] == "scheduled"
    by_name = {i["ingredient_name"]: i for i in sdata["ingredient_impacts"]}
    assert by_name["Crystal 40L"]["on_hand_quantity"] == 0.0
    assert by_name["Crystal 40L"]["has_shortage"] is True
    assert by_name["Citra Pellets"]["on_hand_quantity"] == 50.0
    assert by_name["Citra Pellets"]["has_shortage"] is True

    # 1. Adjust Citra Pellets via inventory API -> schedule & preview reflect new stock immediately
    adj = client.post(
        f"/api/v1/inventory/{ids['citra_id']}/adjust",
        json={"mode": "set", "amount": 250.0, "notes": "Restocked Citra"},
    )
    assert adj.status_code == 200, adj.text

    prev = client.post(
        "/api/v1/schedule/preview",
        json={
            "local_date": today,
            "entries": [
                {
                    "id": sdata["current_schedule"][0]["id"],
                    "recipe_id": ids["r1_id"],
                    "scheduled_brew_date": "2026-12-28",
                    "schedule_order": 0,
                }
            ],
        },
    )
    assert prev.status_code == 200, prev.text
    prev_by_name = {i["ingredient_name"]: i for i in prev.json()["ingredient_impacts"]}
    assert prev_by_name["Citra Pellets"]["on_hand_quantity"] == 250.0
    assert prev_by_name["Citra Pellets"]["has_shortage"] is False

    # 2. Add Crystal 40L to inventory -> automatically syncs batch readiness to ready_to_prep
    created = client.post(
        "/api/v1/inventory",
        json={
            "name": "Crystal 40L",
            "category": "fermentable",
            "quantity": 1000.0,
            "unit_kind": "mass_g",
            "color_lovibond": 40.0,
            "location_text": "Specialty Bin",
            "supplier_url": "https://www.morebeer.com/products/briess-caramel-40l-malt.html",
        },
    )
    assert created.status_code == 201, created.text

    refreshed = client.post(f"/api/v1/schedule/refresh?local_date={today}")
    assert refreshed.status_code == 200, refreshed.text
    rdata = refreshed.json()
    assert rdata["shortage_count"] == 0
    assert rdata["current_schedule"][0]["status"] == "ready_to_prep"
    ref_by_name = {i["ingredient_name"]: i for i in rdata["ingredient_impacts"]}
    assert ref_by_name["Crystal 40L"]["on_hand_quantity"] == 1000.0
    assert ref_by_name["Crystal 40L"]["has_shortage"] is False
    assert ref_by_name["Crystal 40L"]["inventory_item_id"] == created.json()["id"]

    # 3. Simulate out-of-band DB stock change -> POST /schedule/refresh re-syncs status & impacts
    with get_db() as conn:
        conn.execute("UPDATE inventory_items SET quantity = 0.0 WHERE id = ?", (ids["citra_id"],))

    refreshed2 = client.post(f"/api/v1/schedule/refresh?local_date={today}")
    assert refreshed2.status_code == 200, refreshed2.text
    r2 = refreshed2.json()
    assert r2["shortage_count"] == 1
    assert r2["current_schedule"][0]["status"] == "scheduled"
    r2_by_name = {i["ingredient_name"]: i for i in r2["ingredient_impacts"]}
    assert r2_by_name["Citra Pellets"]["on_hand_quantity"] == 0.0
    assert r2_by_name["Citra Pellets"]["has_shortage"] is True
