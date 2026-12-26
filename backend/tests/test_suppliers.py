from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, patch

import httpx
import pytest

from carson.importers.suppliers import (
    VendorRateLimitedError,
    canonicalize_product_url,
    fetch_supplier_product,
    parse_morebeer_shopify_json,
)


def test_canonicalize_strips_tracking_params():
    raw = "https://morebeer.com/products/2row-malt-briess-malting?_pos=1&_psq=2-row&_psid=b95febb9a&_ss=e"
    assert canonicalize_product_url(raw) == "https://morebeer.com/products/2row-malt-briess-malting"


def test_parse_morebeer_malt():
    payload = {
        "product": {
            "title": "2-Row Malt - Briess Malting",
            "vendor": "Briess",
            "product_type": "Brewing Ingredients Grain",
            "body_html": "<p>1.8° L - Briess Brewers 2-Row is a fantastic base malt for all beer styles.</p>",
            "variants": [
                {"title": "1 lb. / Unmilled", "sku": "GR301C", "price": "2.69"},
                {"title": "10 lb. / Milled", "sku": "GR301FM", "price": "20.69"},
            ],
        }
    }
    res = parse_morebeer_shopify_json("https://morebeer.com/products/2row-malt-briess-malting", payload)
    assert res.category == "fermentable"
    assert res.color_lovibond == 1.8
    assert res.manufacturer_brand == "Briess"
    assert res.supplier_sku == "GR301C"
    assert res.unit_price_usd == 2.69
    assert len(res.pack_variants) == 2
    assert res.pack_variants[0].milled is False
    assert res.pack_variants[1].milled is True


def test_parse_morebeer_hops():
    payload = {
        "product": {
            "title": "Hallertau Mittelfruh | Pellet Hops",
            "vendor": "Artisan Hops",
            "product_type": "Brewing Ingredients Hops - Pellet",
            "body_html": (
                "<p>Classic German noble hop. Hop Statistics: "
                "Alpha Acids: 2.0 – 5.5% Beta Acids: 3.0 – 5.0% "
                "Alpha-Beta Ratio: 0.40 – 1.83 Cohumulone: (% of alpha acids): 23 – 26% "
                "Total Oils in mls per 100 grams dried: 0.7 – 1.3 "
                "Similar Hop Varieties: Liberty, German Tradition, Ultra</p>"
            ),
            "variants": [{"title": "1 oz.", "sku": "HMIT1", "price": "1.69"}],
        }
    }
    res = parse_morebeer_shopify_json("https://morebeer.com/products/hallertau-mittelfruh-hops-pellets", payload)
    assert res.category == "hop"
    assert res.hop_form == "pellet"
    assert res.alpha_acid_min_pct == 2.0
    assert res.alpha_acid_max_pct == 5.5
    assert res.alpha_acid_pct == 3.75
    assert res.beta_acid_min_pct == 3.0
    assert res.beta_acid_max_pct == 5.0
    assert "Liberty" in res.similar_varieties
    assert "German Tradition" in res.similar_varieties
    assert "Ultra" in res.similar_varieties


def test_parse_morebeer_yeast():
    payload = {
        "product": {
            "title": "Fermentis | SafAle™ US-05 American Ale | Dry Beer Yeast",
            "vendor": "Fermentis",
            "product_type": "Yeast Beer (Dry) - Fermentis",
            "body_html": (
                "<p>Clean American ale yeast. Attenuation: 78-82% "
                "Sedimentation Time: Medium Alcohol Tolerance: 9-11% ABV "
                "Optimum Fermentation Temp: 64-78°F</p>"
            ),
            "variants": [{"title": "11.5 G", "sku": "DY26", "price": "6.79"}],
        }
    }
    res = parse_morebeer_shopify_json("https://morebeer.com/products/fermentis-safale-us05-american-ale-dry-beer-yeast", payload)
    assert res.category == "yeast"
    assert res.unit_kind == "count"
    assert res.yeast_code == "US-05"
    assert res.pack_weight_g == 11.5
    assert res.attenuation_min_pct == 78.0
    assert res.attenuation_max_pct == 82.0
    assert res.attenuation_pct == 80.0
    assert res.sedimentation == "medium"
    assert res.alcohol_tolerance_min_abv == 9.0
    assert res.alcohol_tolerance_max_abv == 11.0
    assert res.ferm_temp_min_c is not None and 17.0 < res.ferm_temp_min_c < 18.5


def test_fetch_supplier_product_stops_immediately_on_429():
    url = "https://morebeer.com/products/peated-malt-simpsons"
    resp_429 = httpx.Response(
        429,
        text="local_rate_limited",
        headers={"retry-after": "60"},
        request=httpx.Request("GET", f"{url}.json"),
    )
    mock_get = AsyncMock(return_value=resp_429)

    with patch("carson.importers.suppliers.httpx.AsyncClient.get", new=mock_get):
        with pytest.raises(VendorRateLimitedError) as exc_info:
            asyncio.run(fetch_supplier_product(url))

    assert "HTTP 429" in str(exc_info.value)
    assert "Manual Entry" in str(exc_info.value)
    # Must NOT fire a second fallback request to HTML after .json already returned 429
    assert mock_get.await_count == 1
