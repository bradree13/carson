from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest
from fastapi.testclient import TestClient

from carson.importers.suppliers import is_allowed_vendor_url, validate_allowed_vendor_url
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
        )
    ]

    with (
        patch("carson.engine.converter._run_antigravity_cli", new=AsyncMock(return_value=mock_agy_output)),
        patch("carson.engine.converter.search_preferred_vendors", new=AsyncMock(return_value=mock_hits)),
    ):
        conv = client.post(f"/api/v1/library/{lib_id}/convert-preview")
        assert conv.status_code == 200
        cdata = conv.json()
        assert cdata["conversion_engine"] == "antigravity"
        assert len(cdata["items"]) == 3
        assert cdata["items"][0]["match_status"] == "close_inventory_match"
        assert cdata["items"][0]["recommended_inventory_id"] == mo_id
        assert cdata["items"][0]["recommended_vendor_url"] == "https://morebeer.com/products/2row-malt-briess-malting"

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
