from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest
from fastapi.testclient import TestClient

from carson.importers.malt_lookup import extract_lovibond_from_text
from carson.importers.suppliers import (
    VendorRateLimitedError,
    is_allowed_vendor_url,
    validate_allowed_vendor_url,
)
from carson.importers.vendor_search import VendorSearchHit
from carson.schemas import SupplierProductPreview


def test_allowed_vendor_domain_enforcement():
    assert is_allowed_vendor_url("https://morebeer.com/products/2row-malt-briess-malting")
    assert is_allowed_vendor_url("https://www.williamsbrewing.com/Home-Brewing-Supplies/Test")
    assert is_allowed_vendor_url("https://www.greatfermentations.com/shop/cascade-hop-pellets-pound-78957")
    assert not is_allowed_vendor_url("https://northernbrewer.com/products/2-row")
    assert not is_allowed_vendor_url("https://amazon.com/dp/B0012345")

    with pytest.raises(ValueError):
        validate_allowed_vendor_url("https://example.com/malt")


def test_inventory_rejects_unapproved_vendor_and_supports_link_only_plus_user_patch(client: TestClient):
    # Unapproved vendor rejected with 422
    bad = client.post(
        "/api/v1/inventory/from-url",
        json={"url": "https://example.com/some-malt"},
    )
    assert bad.status_code == 422

    fake_preview = SupplierProductPreview(
        canonical_url="https://morebeer.com/products/2row-malt-briess-malting",
        supplier_name="MoreBeer",
        name="2-Row Malt - Briess Malting",
        category="fermentable",
        unit_kind="mass_g",
        manufacturer_brand="Briess",
        supplier_sku="GR301C",
        unit_price_usd=2.69,
        color_lovibond=1.8,
        potential_sg=1.037,
        fermentable_type="base_malt",
        milled_state="unmilled",
    )

    with patch("carson.routers.inventory.fetch_supplier_product", new=AsyncMock(return_value=fake_preview)):
        # Link-only creation: NO quantity, NO location!
        r = client.post(
            "/api/v1/inventory/from-url",
            json={"url": "https://morebeer.com/products/2row-malt-briess-malting?_pos=1&_psq=2-row"},
        )
        assert r.status_code == 201
        created = r.json()
        assert created["name"] == "2-Row Malt - Briess Malting"
        assert created["color_lovibond"] == 1.8
        assert created["quantity"] == 0.0
        assert created["location_text"] == ""

        # Idempotent re-add of same canonical URL returns existing item
        r_dup = client.post(
            "/api/v1/inventory/from-url",
            json={"url": "https://morebeer.com/products/2row-malt-briess-malting"},
        )
        assert r_dup.status_code == 201
        assert r_dup.json()["id"] == created["id"]

    # User edits ONLY quantity and freeform storage location via PATCH
    patched = client.patch(
        f"/api/v1/inventory/{created['id']}",
        json={"quantity": 4535.92, "location_text": "Garage Red Bin Left"},
    )
    assert patched.status_code == 200
    body = patched.json()
    assert body["name"] == "2-Row Malt - Briess Malting"  # Website name preserved
    assert body["color_lovibond"] == 1.8                  # Website spec preserved
    assert abs(body["quantity"] - 4535.92) < 0.01
    assert body["location_text"] == "Garage Red Bin Left"


def test_antigravity_conversion_preview_and_mapped_promotion(client: TestClient, monkeypatch: pytest.MonkeyPatch):
    # Create one inventory item (Maris Otter 3.0°L) from MoreBeer
    inv_resp = client.post(
        "/api/v1/inventory",
        json={
            "name": "Maris Otter Pale Ale Malt",
            "category": "fermentable",
            "quantity": 10000.0,
            "unit_kind": "mass_g",
            "color_lovibond": 3.0,
            "potential_sg": 1.038,
            "fermentable_type": "base_malt",
            "location_text": "Grain Bin #1",
            "supplier_name": "MoreBeer",
            "supplier_url": "https://morebeer.com/products/crisp-maris-otter-malt",
        },
    )
    assert inv_resp.status_code == 201
    mo_id = inv_resp.json()["id"]

    # Add a Library recipe with freeform text descriptions
    lib_resp = client.post(
        "/api/v1/library",
        json={
            "name": "Text Description Pale Ale",
            "source_type": "aha",
            "batch_size_ml": 18927.06,
            "recipe_spec": {
                "fermentables": [
                    {"name": "American 2-Row Pale Malt", "amount_g": 4535.92, "color_lovibond": 2.0, "potential_sg": 1.037, "type": "grain"}
                ],
                "hops": [
                    {"name": "Hallertau Mittelfruh", "amount_g": 28.35, "alpha_acid_pct": 4.0, "form": "pellet", "use": "boil", "time_min": 60}
                ],
                "yeasts": [
                    {"name": "SafAle US-05", "amount_count": 1.0, "form": "dry", "attenuation_pct": 80.0}
                ],
            },
        },
    )
    assert lib_resp.status_code == 201
    lib_id = lib_resp.json()["id"]

    mock_agy_output = {
        "conversions": [
            {
                "key": "fermentable:0",
                "match_status": "close_inventory_match",
                "matched_inventory_id": None,
                "recommended_inventory_id": mo_id,
                "recommended_vendor_url": "https://morebeer.com/products/2row-malt-briess-malting",
                "reasoning": "Maris Otter (3°L) is an in-stock base malt close match, or add Briess 2-Row from MoreBeer.",
            },
            {
                "key": "hop:0",
                "match_status": "no_inventory_match",
                "matched_inventory_id": None,
                "recommended_inventory_id": None,
                "recommended_vendor_url": "https://morebeer.com/products/hallertau-mittelfruh-hops-pellets",
                "reasoning": "Not in inventory; add Hallertau Mittelfruh from MoreBeer.",
            },
            {
                "key": "yeast:0",
                "match_status": "no_inventory_match",
                "matched_inventory_id": None,
                "recommended_inventory_id": None,
                "recommended_vendor_url": "https://morebeer.com/products/fermentis-safale-us05-american-ale-dry-beer-yeast",
                "reasoning": "Not in inventory; add SafAle US-05 from MoreBeer.",
            },
        ]
    }
    mock_hits = [
        VendorSearchHit(
            vendor_name="MoreBeer",
            priority_rank=1,
            title="2-Row Malt - Briess Malting",
            url="https://morebeer.com/products/2row-malt-briess-malting",
            price_usd=2.69,
            color_lovibond=1.8,
        )
    ]

    with (
        patch("carson.engine.converter._run_antigravity_cli", new=AsyncMock(return_value=mock_agy_output)),
        patch("carson.engine.converter.search_preferred_vendors", new=AsyncMock(return_value=mock_hits)),
    ):
        conv = client.post(f"/api/v1/library/{lib_id}/convert-preview?skip_vendor_search=false")
        assert conv.status_code == 200
        cdata = conv.json()
        assert cdata["conversion_engine"] == "antigravity"
        assert len(cdata["items"]) == 3
        assert cdata["items"][0]["match_status"] == "close_inventory_match"
        assert cdata["items"][0]["recipe_color_lovibond"] == 2.0
        assert cdata["items"][0]["recommended_inventory_id"] == mo_id
        assert cdata["items"][0]["recommended_inventory_color_lovibond"] == 3.0
        assert cdata["items"][0]["recommended_vendor_url"] == "https://morebeer.com/products/2row-malt-briess-malting"
        assert cdata["items"][0]["recommended_vendor_color_lovibond"] == 1.8
        assert cdata["items"][0]["vendor_candidates"][0]["color_lovibond"] == 1.8
        # Non-fermentables should not carry Lovibond ratings
        assert cdata["items"][1]["recipe_color_lovibond"] is None
        assert cdata["items"][1]["recommended_vendor_color_lovibond"] is None

    # Promote applying the close-match inventory mapping for fermentable:0
    promoted = client.post(
        f"/api/v1/library/{lib_id}/promote",
        json={
            "mappings": [
                {"category": "fermentable", "index": 0, "inventory_item_id": mo_id},
            ]
        },
    )
    assert promoted.status_code == 201
    rec = promoted.json()
    ferm0 = rec["recipe_spec"]["fermentables"][0]
    assert ferm0["inventory_item_id"] == mo_id
    assert ferm0["name"] == "Maris Otter Pale Ale Malt"
    assert ferm0["color_lovibond"] == 3.0

    # Fetching recipe detail returns live vendor URL & storage location per ingredient
    detail = client.get(f"/api/v1/recipes/{rec['id']}")
    assert detail.status_code == 200
    ddata = detail.json()
    f0_link = ddata["ingredient_links"]["fermentable:0"]
    assert f0_link["inventory_item_id"] == mo_id
    assert f0_link["supplier_name"] == "MoreBeer"
    assert f0_link["supplier_url"] == "https://morebeer.com/products/crisp-maris-otter-malt"
    assert f0_link["location_text"] == "Grain Bin #1"

    # Renaming inventory item updates it (while keeping Lovibond & vendor URL locked) and propagates to My Recipes
    rename = client.patch(
        f"/api/v1/inventory/{mo_id}",
        json={
            "name": "Crisp Maris Otter (House Base)",
            "color_lovibond": 99.0,
            "supplier_url": "https://example.com/hijack",
        },
    )
    assert rename.status_code == 200
    rbody = rename.json()
    assert rbody["name"] == "Crisp Maris Otter (House Base)"
    assert rbody["color_lovibond"] == 3.0
    assert rbody["supplier_url"] == "https://morebeer.com/products/crisp-maris-otter-malt"

    detail_after = client.get(f"/api/v1/recipes/{rec['id']}").json()
    assert detail_after["recipe_spec"]["fermentables"][0]["name"] == "Crisp Maris Otter (House Base)"
    assert detail_after["ingredient_links"]["fermentable:0"]["supplier_url"] == "https://morebeer.com/products/crisp-maris-otter-malt"


def test_dynamic_approved_vendors_add_reorder_delete(client: TestClient):
    # Preloaded with the 3 default vendors in priority order
    initial = client.get("/api/v1/vendors").json()
    assert [v["name"] for v in initial] == ["MoreBeer", "Williams Brewing", "Great Fermentations"]
    assert [v["priority_rank"] for v in initial] == [1, 2, 3]

    # Before adding Yakima Valley Hops, its URL is rejected
    before = client.post(
        "/api/v1/inventory/from-url",
        json={"url": "https://yakimavalleyhops.com/products/citra-hop-pellets"},
    )
    assert before.status_code == 422

    # Add Yakima Valley Hops to the Approved Vendors list
    added = client.post(
        "/api/v1/vendors",
        json={
            "name": "Yakima Valley Hops",
            "website_url": "https://yakimavalleyhops.com",
            "platform_type": "shopify",
        },
    )
    assert added.status_code == 201
    yvh = added.json()
    assert yvh["priority_rank"] == 4

    # Reorder priority so Yakima Valley Hops becomes #1!
    reordered = client.post(
        "/api/v1/vendors/reorder",
        json=[yvh["id"], initial[0]["id"], initial[1]["id"], initial[2]["id"]],
    )
    assert reordered.status_code == 200
    assert [v["name"] for v in reordered.json()] == [
        "Yakima Valley Hops",
        "MoreBeer",
        "Williams Brewing",
        "Great Fermentations",
    ]
    assert [v["priority_rank"] for v in reordered.json()] == [1, 2, 3, 4]

    # Now Yakima Valley Hops URL is accepted for Inventory!
    yvh_preview = SupplierProductPreview(
        canonical_url="https://yakimavalleyhops.com/products/citra-hop-pellets",
        supplier_name="Yakima Valley Hops",
        vendor_id=yvh["id"],
        name="Citra Hop Pellets",
        category="hop",
        unit_kind="mass_g",
        alpha_acid_pct=13.5,
        hop_form="pellet",
    )
    with patch("carson.routers.inventory.fetch_supplier_product", new=AsyncMock(return_value=yvh_preview)):
        ok = client.post(
            "/api/v1/inventory/from-url",
            json={"url": "https://yakimavalleyhops.com/products/citra-hop-pellets"},
        )
        assert ok.status_code == 201
        assert ok.json()["supplier_name"] == "Yakima Valley Hops"

    # Delete Great Fermentations from approved vendors -> its URLs are now rejected
    gf_id = initial[2]["id"]
    del_resp = client.delete(f"/api/v1/vendors/{gf_id}")
    assert del_resp.status_code == 204

    rejected_gf = client.post(
        "/api/v1/inventory/from-url",
        json={"url": "https://www.greatfermentations.com/shop/cascade-hop-pellets-pound-78957"},
    )
    assert rejected_gf.status_code == 422


def test_extract_lovibond_from_text_handles_vendor_formats_and_non_grains():
    assert extract_lovibond_from_text("Maris Otter Pale Ale Malt - Bairds Malt", "3° L - Bairds Malt") == 3.0
    assert extract_lovibond_from_text("German Munich Malt - Weyermann", "5.1-7 °L - Weyermann") == 6.05
    assert extract_lovibond_from_text("2-Row Malt | Rahr Malting Co.", "1.9 L - Rahr") == 1.9
    assert extract_lovibond_from_text("Chocolate Malt - Briess Malting", "260° L - Briess") == 260.0
    assert extract_lovibond_from_text("British Crystal 50/60L Malt - Bairds Malt") == 55.0
    assert extract_lovibond_from_text("Avangard Dark Munich Malt") == 9.0
    assert extract_lovibond_from_text("WLP300 Hefeweizen Ale Yeast") is None
    assert extract_lovibond_from_text("Belgian Harvest Ale Home Brewing Beer Kit") is None
    assert extract_lovibond_from_text("BrewZilla 65L All Grain Brewing System") is None


def test_heuristic_conversion_includes_lovibond_for_exact_and_vendor_suggestions(client: TestClient):
    inv_resp = client.post(
        "/api/v1/inventory",
        json={
            "name": "Caramel 60L Malt - Briess Malting",
            "category": "fermentable",
            "quantity": 2267.96,
            "unit_kind": "mass_g",
            "color_lovibond": 60.0,
            "potential_sg": 1.034,
            "fermentable_type": "crystal_caramel",
            "location_text": "Specialty Bin",
            "supplier_name": "MoreBeer",
            "supplier_url": "https://morebeer.com/products/caramel-60l-malt-briess-malting",
        },
    )
    assert inv_resp.status_code == 201
    c60_id = inv_resp.json()["id"]

    lib_resp = client.post(
        "/api/v1/library",
        json={
            "name": "Amber Lovibond Check",
            "source_type": "manual",
            "batch_size_ml": 18927.06,
            "recipe_spec": {
                "fermentables": [
                    {"name": "Caramel 60L Malt - Briess Malting", "amount_g": 453.59, "color_lovibond": 60.0, "potential_sg": 1.034, "type": "grain"},
                    {"name": "Chocolate Malt", "amount_g": 226.8, "color_lovibond": 350.0, "potential_sg": 1.030, "type": "grain"},
                ],
                "hops": [],
                "yeasts": [],
            },
        },
    )
    assert lib_resp.status_code == 201
    lib_id = lib_resp.json()["id"]

    mock_choc_hits = [
        VendorSearchHit(
            vendor_name="MoreBeer",
            priority_rank=1,
            title="Chocolate Malt - Briess Malting",
            url="https://morebeer.com/products/chocolate-malt-briess-malting",
            price_usd=3.29,
            color_lovibond=260.0,
        )
    ]

    with (
        patch("carson.engine.converter._run_antigravity_cli", new=AsyncMock(return_value=None)),
        patch("carson.engine.converter.search_preferred_vendors", new=AsyncMock(return_value=mock_choc_hits)),
    ):
        conv = client.post(f"/api/v1/library/{lib_id}/convert-preview?skip_vendor_search=false")
        assert conv.status_code == 200
        cdata = conv.json()
        assert cdata["conversion_engine"] == "heuristic_fallback"
        exact_item, missing_item = cdata["items"]

        assert exact_item["match_status"] == "exact_inventory"
        assert exact_item["matched_inventory_id"] == c60_id
        assert exact_item["recipe_color_lovibond"] == 60.0
        assert exact_item["matched_inventory_color_lovibond"] == 60.0
        assert "60.0°L" in exact_item["reasoning"]

        assert missing_item["match_status"] == "no_inventory_match"
        assert missing_item["recipe_color_lovibond"] == 350.0
        assert missing_item["recommended_vendor_color_lovibond"] == 260.0
        assert "260.0°L" in missing_item["reasoning"]


def test_vendor_rate_limit_returns_429_and_manual_post_succeeds(client: TestClient):
    url = "https://morebeer.com/products/peated-malt-simpsons"
    err = VendorRateLimitedError("MoreBeer", url, retry_after="60")

    with patch("carson.routers.inventory.fetch_supplier_product", new=AsyncMock(side_effect=err)):
        preview_resp = client.post("/api/v1/inventory/fetch-supplier-url", json={"url": url})
        assert preview_resp.status_code == 429
        assert "Manual Entry" in preview_resp.json()["detail"]

        from_url_resp = client.post("/api/v1/inventory/from-url", json={"url": url})
        assert from_url_resp.status_code == 429

    # Manual creation via POST /api/v1/inventory succeeds with approved vendor URL
    manual_resp = client.post(
        "/api/v1/inventory",
        json={
            "name": "Peated Malt - Simpsons Malt",
            "category": "fermentable",
            "quantity": 0.0,
            "unit_kind": "mass_g",
            "manufacturer_brand": "Simpsons Malt",
            "maltster": "Simpsons Malt",
            "color_lovibond": 1.5,
            "potential_sg": 1.036,
            "fermentable_type": "base_malt",
            "milled_state": "unmilled",
            "supplier_url": url,
        },
    )
    assert manual_resp.status_code == 201
    created = manual_resp.json()
    assert created["name"] == "Peated Malt - Simpsons Malt"
    assert created["supplier_name"] == "MoreBeer"
    assert created["supplier_url"] == url
    assert created["color_lovibond"] == 1.5


def test_convert_preview_defaults_to_inventory_first_zero_vendor_calls(client: TestClient):
    inv_resp = client.post(
        "/api/v1/inventory",
        json={
            "name": "Maris Otter Pale Ale Malt",
            "category": "fermentable",
            "quantity": 5000.0,
            "unit_kind": "mass_g",
            "color_lovibond": 3.0,
            "potential_sg": 1.038,
            "fermentable_type": "base_malt",
            "supplier_name": "MoreBeer",
            "supplier_url": "https://morebeer.com/products/crisp-maris-otter-malt",
        },
    )
    assert inv_resp.status_code == 201
    mo_id = inv_resp.json()["id"]

    lib_resp = client.post(
        "/api/v1/library",
        json={
            "name": "Inventory First Bitter",
            "source_type": "manual",
            "batch_size_ml": 18927.06,
            "recipe_spec": {
                "fermentables": [
                    {"name": "Maris Otter Pale Ale Malt", "amount_g": 4535.92, "color_lovibond": 3.0, "potential_sg": 1.038, "type": "grain"},
                    {"name": "Simpsons Peated Malt", "amount_g": 113.4, "color_lovibond": 1.5, "potential_sg": 1.036, "type": "grain"},
                ],
                "hops": [
                    {"name": "East Kent Goldings", "amount_g": 28.35, "alpha_acid_pct": 5.0, "form": "pellet", "use": "boil", "time_min": 60},
                ],
                "yeasts": [],
            },
        },
    )
    assert lib_resp.status_code == 201
    lib_id = lib_resp.json()["id"]

    mock_vendor_search = AsyncMock(return_value=[])
    with (
        patch("carson.engine.converter._run_antigravity_cli", new=AsyncMock(return_value=None)),
        patch("carson.engine.converter.search_preferred_vendors", new=mock_vendor_search),
    ):
        conv = client.post(f"/api/v1/library/{lib_id}/convert-preview")
        assert conv.status_code == 200
        cdata = conv.json()

    assert mock_vendor_search.await_count == 0
    assert "Search Vendors" in cdata["engine_note"]
    assert cdata["items"][0]["match_status"] == "exact_inventory"
    assert cdata["items"][0]["matched_inventory_id"] == mo_id
    assert cdata["items"][2]["match_status"] == "no_inventory_match"
    assert cdata["items"][2]["vendor_candidates"] == []
