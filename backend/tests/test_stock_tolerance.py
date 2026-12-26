from __future__ import annotations

from fastapi.testclient import TestClient

from carson.engine.units import compute_shortage, has_sufficient_stock, lb_to_g, oz_to_g
from carson.importers.aha import _unit_to_mass_g
from carson.importers.morebeer_pdf import _weight_to_grams


def test_stock_tolerance_unit_helpers():
    # 1 oz exact inventory (28.349523125 g) satisfies 28.35 g rounded recipe requirement
    assert has_sufficient_stock(oz_to_g(1.0), 28.35, "mass_g") is True
    assert compute_shortage(oz_to_g(1.0), 28.35, "mass_g") == 0.0

    # 1 lb exact vs rounded
    assert has_sufficient_stock(lb_to_g(1.0), 453.59, "mass_g") is True
    assert has_sufficient_stock(453.59, lb_to_g(1.0), "mass_g") is True
    assert compute_shortage(453.59, lb_to_g(1.0), "mass_g") == 0.0

    # Genuine shortage is still flagged
    assert has_sufficient_stock(28.0, 28.35, "mass_g") is False
    assert round(compute_shortage(28.0, 28.35, "mass_g"), 2) == 0.35

    # Zero inventory is never sufficient
    assert has_sufficient_stock(0.0, 0.01, "mass_g") is False
    assert compute_shortage(0.0, 0.01, "mass_g") == 0.01

    # Count items stay strict (0.99 packs != 1 pack)
    assert has_sufficient_stock(0.99, 1.0, "count") is False
    assert round(compute_shortage(0.99, 1.0, "count"), 2) == 0.01
    assert has_sufficient_stock(1.0, 1.0, "count") is True


def test_importers_preserve_sub_gram_precision():
    # 1 oz imported should not round up past exact oz_to_g(1.0)
    mb_oz = _weight_to_grams(1.0, "oz")
    aha_oz = _unit_to_mass_g(1.0, "oz")
    assert aha_oz is not None
    assert abs(mb_oz - oz_to_g(1.0)) < 1e-5
    assert abs(aha_oz - oz_to_g(1.0)) < 1e-5
    assert mb_oz <= oz_to_g(1.0)
    assert aha_oz <= oz_to_g(1.0)


def test_one_oz_rounding_no_false_shortage_across_recipe_schedule_and_batch(client: TestClient):
    # Create inventory with exact 1 oz in grams (28.349523125 g)
    inv_resp = client.post(
        "/api/v1/inventory",
        json={
            "name": "German Perle Pellet Hops",
            "category": "hop",
            "quantity": oz_to_g(1.0),
            "unit_kind": "mass_g",
            "alpha_acid_pct": 7.5,
            "hop_form": "pellet",
            "supplier_name": "MoreBeer",
            "supplier_url": "https://morebeer.com/products/german-perle-pellet-hops",
        },
    )
    assert inv_resp.status_code == 201
    hop_inv_id = inv_resp.json()["id"]

    # Create recipe requiring 28.35 g (legacy 2-decimal rounded 1 oz)
    rec_resp = client.post(
        "/api/v1/recipes",
        json={
            "name": "Dunkelweizen Rounding Test",
            "batch_size_ml": 18927.06,
            "boil_time_min": 60,
            "efficiency_pct": 65.0,
            "recipe_spec": {
                "fermentables": [],
                "hops": [
                    {
                        "inventory_item_id": hop_inv_id,
                        "name": "German Perle Pellet Hops",
                        "amount_g": 28.35,
                        "alpha_acid_pct": 7.5,
                        "form": "pellet",
                        "use": "boil",
                        "time_min": 60.0,
                    }
                ],
                "yeasts": [],
                "miscs": [],
            },
        },
    )
    assert rec_resp.status_code == 201
    recipe = rec_resp.json()
    assert recipe["stock_readiness"]["status"] == "in_stock"
    assert recipe["stock_readiness"]["matched_count"] == 1
    assert recipe["stock_readiness"]["missing_items"] == []

    # Brew schedule preview should report zero shortages
    sched_resp = client.post(
        "/api/v1/schedule/preview",
        json={
            "entries": [
                {
                    "recipe_id": recipe["id"],
                    "scheduled_brew_date": "2026-12-28",
                    "schedule_order": 0,
                }
            ]
        },
    )
    assert sched_resp.status_code == 200
    sched = sched_resp.json()
    assert sched["shortage_count"] == 0
    assert len(sched["ingredient_impacts"]) == 1
    assert sched["ingredient_impacts"][0]["has_shortage"] is False
    assert sched["ingredient_impacts"][0]["shortage_quantity"] == 0.0

    # Batch creation + prep commit should match cleanly with no negative-stock warning
    batch_resp = client.post(
        "/api/v1/batches",
        json={"recipe_id": recipe["id"], "scheduled_brew_date": "2026-12-28"},
    )
    assert batch_resp.status_code == 201
    batch = batch_resp.json()
    assert len(batch["ingredients"]) == 1
    ing = batch["ingredients"][0]
    assert ing["allocation_status"] == "matched"
    assert ing["shortage_quantity"] == 0.0

    pull_resp = client.patch(
        f"/api/v1/batches/{batch['id']}/ingredients/{ing['id']}/pull",
        json={"pulled": True},
    )
    assert pull_resp.status_code == 200

    commit_resp = client.post(f"/api/v1/batches/{batch['id']}/commit-prep")
    assert commit_resp.status_code == 200
    committed = commit_resp.json()
    assert committed["warnings"] == []

    inv_after = client.get(f"/api/v1/inventory/{hop_inv_id}").json()
    assert inv_after["quantity"] == 0.0
