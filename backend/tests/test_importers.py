from __future__ import annotations

from carson.importers.aha import parse_aha_text
from carson.importers.brewfather import (
    parse_beerxml_recipes,
    parse_brewfather_inventory_item,
    parse_brewfather_recipe,
)


def test_parse_brewfather_recipe():
    bf = {
        "_id": "bf-123",
        "name": "Falling Leaf Lager",
        "author": "Brad Ree",
        "type": "All Grain",
        "batchSize": 18.927,
        "boilTime": 60,
        "efficiency": 77,
        "style": {"name": "Vienna Lager", "category": "Amber Malty European Lager"},
        "fermentables": [
            {"name": "Vienna Malt", "amount": 4.5, "color": 7.5, "yield": 80, "type": "Grain"},
        ],
        "hops": [
            {"name": "Hallertau Mittelfruh", "amount": 42.5, "alpha": 4.5, "type": "Pellet", "use": "Boil", "time": 60},
        ],
        "yeasts": [
            {"name": "Saflager W-34/70", "laboratory": "Fermentis", "productId": "W-34/70", "amount": 2, "form": "Dry", "attenuation": 84},
        ],
    }
    rec = parse_brewfather_recipe(bf)
    assert rec.name == "Falling Leaf Lager"
    assert rec.source_type == "brewfather"
    assert rec.source_external_id == "bf-123"
    assert len(rec.recipe_spec.fermentables) == 1
    assert rec.recipe_spec.fermentables[0].amount_g == 4500.0
    assert rec.recipe_spec.hops[0].alpha_acid_pct == 4.5
    assert rec.recipe_spec.yeasts[0].attenuation_pct == 84.0


def test_parse_beerxml():
    xml = """<?xml version="1.0" encoding="UTF-8"?>
    <RECIPES><RECIPE>
      <NAME>Pinecrest Porter</NAME>
      <BREWER>Big Trees Brewing</BREWER>
      <TYPE>All Grain</TYPE>
      <BATCH_SIZE>18.927</BATCH_SIZE>
      <BOIL_TIME>60</BOIL_TIME>
      <EFFICIENCY>75</EFFICIENCY>
      <FERMENTABLES>
        <FERMENTABLE><NAME>Maris Otter</NAME><AMOUNT>4.5</AMOUNT><COLOR>3.0</COLOR><YIELD>80</YIELD><TYPE>Grain</TYPE></FERMENTABLE>
      </FERMENTABLES>
      <HOPS>
        <HOP><NAME>Northern Brewer</NAME><AMOUNT>0.03</AMOUNT><ALPHA>8.0</ALPHA><USE>Boil</USE><TIME>60</TIME><FORM>Pellet</FORM></HOP>
      </HOPS>
      <YEASTS>
        <YEAST><NAME>SafAle S-04</NAME><FORM>Dry</FORM><ATTENUATION>75</ATTENUATION></YEAST>
      </YEASTS>
    </RECIPE></RECIPES>"""
    recs = parse_beerxml_recipes(xml)
    assert len(recs) == 1
    assert recs[0].name == "Pinecrest Porter"
    assert recs[0].recipe_spec.fermentables[0].amount_g == 4500.0
    assert recs[0].recipe_spec.hops[0].amount_g == 30.0


def test_parse_aha_text():
    raw = """Classic American Pale Ale
Style: American Pale Ale
Batch Size: 5 gallons
Boil Time: 60 min
10 lb. American 2-row pale malt
1 lb. Crystal 40L malt
1.5 oz. Cascade pellets, 5.5% a.a. (60 min)
1 oz. Citra pellets, 14% a.a. (dry hop 5 days)
1 pkg Fermentis SafAle US-05 dry yeast
Mash at 152°F for 60 minutes. Ferment at 66°F.
"""
    rec, warnings = parse_aha_text(raw, source_url="https://homebrewersassociation.org/homebrew-recipe/classic-apa")
    assert rec.name == "Classic American Pale Ale"
    assert rec.source_type == "aha"
    assert len(rec.recipe_spec.fermentables) == 2
    assert len(rec.recipe_spec.hops) == 2
    assert rec.recipe_spec.hops[1].use == "dry_hop"
    assert len(rec.recipe_spec.yeasts) == 1
    assert not warnings


def test_parse_brewfather_inventory():
    item = parse_brewfather_inventory_item(
        "fermentable",
        {"_id": "f1", "name": "Maris Otter Pale Ale", "inventory": 25.0, "color": 5.9, "yield": 81},
    )
    assert item.quantity == 25000.0
    assert item.color_lovibond is not None and 2.0 <= item.color_lovibond <= 3.5


def test_parse_brewfather_profiles_water_miscs_and_bjcp_style():
    bf = {
        "_id": "bf-full-1",
        "name": "Chocolate Coffee Stout",
        "author": "Big Trees Brewing",
        "type": "All Grain",
        "batchSize": 18.927,
        "boilTime": 60,
        "efficiency": 75,
        "style": {
            "name": "American Stout",
            "category": "American Porter and Stout",
            "categoryNumber": "20",
            "styleLetter": "B",
            "styleGuide": "BJCP 2015",
            "ogMin": 1.05,
            "ogMax": 1.075,
            "fgMin": 1.01,
            "fgMax": 1.022,
            "ibuMin": 35,
            "ibuMax": 75,
            "abvMin": 5.0,
            "abvMax": 7.0,
            "colorMin": 30,
            "colorMax": 40,
        },
        "mash": {
            "name": "Single Infusion with Mashout",
            "steps": [
                {"name": "Saccharification", "type": "Temperature", "stepTemp": 65.0, "stepTime": 60},
                {"name": "Mash Out", "type": "Temperature", "stepTemp": 75.0, "stepTime": 10},
            ],
        },
        "fermentation": {
            "name": "Ale Ramp",
            "steps": [
                {"type": "Primary", "stepTemp": 18.5, "stepTime": 14},
                {"type": "Cold Crash", "stepTemp": 2.0, "stepTime": 3},
            ],
        },
        "water": {
            "mashPh": 5.41,
            "source": {"name": "Distilled Water", "calcium": 0, "magnesium": 0, "sodium": 0, "chloride": 0, "sulfate": 0, "bicarbonate": 0, "ph": 7},
            "target": {"name": "Dublin (Stouts and Dark ales)"},
            "total": {
                "calcium": "26.2",
                "magnesium": "4.1",
                "sodium": 0,
                "chloride": 19.1,
                "sulfate": 52.9,
                "bicarbonate": 0,
                "ph": "7.0",
                "soClRatio": 2.77,
            },
        },
        "miscs": [
            {"name": "Gypsum (CaSO4)", "amount": 2.2, "unit": "g", "use": "Mash", "type": "Water Agent", "time": None, "timeIsDays": False},
            {"name": "Whirlfloc", "amount": 1, "unit": "items", "use": "Boil", "type": "Fining", "time": 15, "timeIsDays": False},
            {"name": "American Oak Cubes", "amount": 3, "unit": "oz", "use": "Secondary", "type": "Flavor", "time": 7, "timeIsDays": True},
        ],
        "fermentables": [{"name": "2-Row", "amount": 4.5, "color": 3.5, "yield": 80, "type": "Grain"}],
        "hops": [],
        "yeasts": [],
    }
    rec = parse_brewfather_recipe(bf)
    spec = rec.recipe_spec

    assert spec.mash_profile_name == "Single Infusion with Mashout"
    assert len(spec.mash_steps) == 2
    assert spec.mash_steps[0].target_temp_c == 65.0
    assert spec.mash_steps[0].duration_min == 60

    assert spec.fermentation_profile_name == "Ale Ramp"
    assert len(spec.fermentation_steps) == 2
    assert spec.fermentation_steps[1].name == "Cold Crash"
    assert spec.fermentation_steps[1].target_temp_c == 2.0
    assert spec.fermentation_steps[1].duration_days == 3

    assert len(spec.miscs) == 3
    assert spec.miscs[0].unit == "g"
    assert spec.miscs[1].unit == "items"
    assert spec.miscs[2].unit == "oz"
    assert spec.miscs[2].time_is_days is True

    assert spec.water_profile is not None
    assert spec.water_profile.name == "Dublin (Stouts and Dark ales)"
    assert spec.water_profile.source_name == "Distilled Water"
    assert spec.water_profile.calcium_ppm == 26.2
    assert spec.water_profile.sulfate_ppm == 52.9
    assert spec.water_profile.mash_ph == 5.41
    assert spec.water_profile.so4_cl_ratio == 2.77

    assert spec.bjcp_style is not None
    assert spec.bjcp_style.code == "20B"
    assert spec.bjcp_style.guide == "BJCP 2015"
    assert spec.bjcp_style.name == "American Stout"
    assert spec.bjcp_style.og_min == 1.05
    assert spec.bjcp_style.ibu_max == 75


def test_parse_beerxml_water_bjcp_and_fermentation_steps():
    xml = """<?xml version="1.0" encoding="UTF-8"?>
    <RECIPES><RECIPE>
      <NAME>Munich Helles</NAME>
      <BREWER>Big Trees Brewing</BREWER>
      <TYPE>All Grain</TYPE>
      <BATCH_SIZE>18.927</BATCH_SIZE>
      <BOIL_TIME>60</BOIL_TIME>
      <EFFICIENCY>75</EFFICIENCY>
      <PRIMARY_AGE>14</PRIMARY_AGE>
      <PRIMARY_TEMP>10.0</PRIMARY_TEMP>
      <SECONDARY_AGE>28</SECONDARY_AGE>
      <SECONDARY_TEMP>2.0</SECONDARY_TEMP>
      <STYLE>
        <NAME>Munich Helles</NAME>
        <CATEGORY>Pale Malty European Lager</CATEGORY>
        <CATEGORY_NUMBER>4</CATEGORY_NUMBER>
        <STYLE_LETTER>A</STYLE_LETTER>
        <STYLE_GUIDE>BJCP 2021</STYLE_GUIDE>
        <OG_MIN>1.044</OG_MIN>
        <OG_MAX>1.048</OG_MAX>
        <IBU_MIN>16</IBU_MIN>
        <IBU_MAX>22</IBU_MAX>
      </STYLE>
      <MASH>
        <NAME>Step Mash</NAME>
        <MASH_STEPS>
          <MASH_STEP><NAME>Protein Rest</NAME><TYPE>Temperature</TYPE><STEP_TEMP>55</STEP_TEMP><STEP_TIME>15</STEP_TIME></MASH_STEP>
          <MASH_STEP><NAME>Saccharification</NAME><TYPE>Temperature</TYPE><STEP_TEMP>65</STEP_TEMP><STEP_TIME>60</STEP_TIME></MASH_STEP>
        </MASH_STEPS>
      </MASH>
      <WATERS>
        <WATER>
          <NAME>Munich Water</NAME>
          <CALCIUM>75</CALCIUM>
          <MAGNESIUM>18</MAGNESIUM>
          <SODIUM>10</SODIUM>
          <CHLORIDE>15</CHLORIDE>
          <SULFATE>30</SULFATE>
          <BICARBONATE>200</BICARBONATE>
          <PH>7.6</PH>
        </WATER>
      </WATERS>
      <MISCS>
        <MISC><NAME>Irish Moss</NAME><TYPE>Fining</TYPE><USE>Boil</USE><TIME>15</TIME><AMOUNT>0.005</AMOUNT><AMOUNT_IS_WEIGHT>TRUE</AMOUNT_IS_WEIGHT></MISC>
      </MISCS>
      <FERMENTABLES>
        <FERMENTABLE><NAME>Pilsner Malt</NAME><AMOUNT>4.5</AMOUNT><COLOR>1.7</COLOR><YIELD>80</YIELD><TYPE>Grain</TYPE></FERMENTABLE>
      </FERMENTABLES>
      <HOPS></HOPS>
      <YEASTS></YEASTS>
    </RECIPE></RECIPES>"""
    recs = parse_beerxml_recipes(xml)
    assert len(recs) == 1
    spec = recs[0].recipe_spec
    assert spec.mash_profile_name == "Step Mash"
    assert len(spec.mash_steps) == 2
    assert len(spec.fermentation_steps) == 2
    assert spec.fermentation_steps[1].name == "Secondary"
    assert spec.fermentation_steps[1].duration_days == 28
    assert spec.water_profile is not None
    assert spec.water_profile.name == "Munich Water"
    assert spec.water_profile.calcium_ppm == 75.0
    assert spec.water_profile.so4_cl_ratio == 2.0
    assert spec.bjcp_style is not None
    assert spec.bjcp_style.code == "4A"
    assert spec.bjcp_style.guide == "BJCP 2021"
    assert spec.miscs[0].unit == "g"
    assert spec.miscs[0].amount == 5.0


def test_parse_aha_steam_mcqueen_golden_fixture():
    from pathlib import Path
    from carson.engine.brewing import calculate_recipe_summary
    from carson.importers.aha import parse_aha_html_detailed, reconcile_published_specs

    fixture_path = Path(__file__).parent / "fixtures" / "aha_steam_mcqueen.html"
    html = fixture_path.read_text(encoding="utf-8")
    url = "https://homebrewersassociation.org/homebrew-recipe/steam-mcqueen/"

    res = parse_aha_html_detailed(html, source_url=url)
    rec = res.recipe
    spec = rec.recipe_spec

    assert res.paywall_detected is False
    assert rec.name == "Steam McQueen"
    assert rec.author == "Bob Rouse"
    assert rec.style_name == "Hybrid Beer"
    assert "NHC 2023 Bronze" in rec.tags
    assert rec.source_type == "aha"
    assert rec.source_url == url

    # Unscaled Yield & Efficiency preserved verbatim
    assert abs(rec.batch_size_ml - 18927.06) < 1.0
    assert rec.efficiency_pct == 67.0
    assert rec.boil_time_min == 60

    # Fermentables (7, Partial Mash extract NOT mixed in, unclosed paren cleaned)
    assert len(spec.fermentables) == 7
    ferm_names = [f.name for f in spec.fermentables]
    assert ferm_names == [
        "Vienna malt",
        "20L crystal malt",
        "Melanoidin malt",
        "Victory malt",
        "60L crystal malt",
        "30L Munich malt",
        "Dextrin malt",
    ]
    assert spec.fermentables[0].type == "base_malt"
    assert spec.fermentables[1].color_lovibond == 20.0
    assert spec.fermentables[1].type == "crystal_caramel"
    assert spec.fermentables[4].color_lovibond == 60.0
    assert spec.fermentables[4].type == "crystal_caramel"
    assert spec.fermentables[5].color_lovibond == 30.0
    assert spec.fermentables[5].type == "crystal_caramel"
    assert spec.fermentables[6].color_lovibond == 1.5
    assert spec.fermentables[6].type == "crystal_caramel"

    # Hops (4 — 60m & 10m boil hops NOT misclassified as flameout)
    assert len(spec.hops) == 4
    assert [(h.name, h.use, h.time_min, h.dry_hop_day, h.alpha_acid_pct) for h in spec.hops] == [
        ("Northern Brewer", "boil", 60.0, None, 8.5),
        ("Northern Brewer", "boil", 10.0, None, 8.5),
        ("Northern Brewer", "hopstand", 20.0, None, 8.5),
        ("Northern Brewer", "dry_hop", None, 3, 8.5),
    ]

    # Water Profile (S04 normalized to SO4) + 4 Water Salts + Irish Moss
    assert spec.water_profile is not None
    assert spec.water_profile.calcium_ppm == 96.0
    assert spec.water_profile.magnesium_ppm == 10.0
    assert spec.water_profile.sodium_ppm == 17.0
    assert spec.water_profile.sulfate_ppm == 132.0
    assert spec.water_profile.chloride_ppm == 105.0
    assert spec.water_profile.so4_cl_ratio == 1.26

    assert len(spec.miscs) == 5
    misc_by_name = {m.name: m for m in spec.miscs}
    assert misc_by_name["Gypsum (CaSO4)"].amount == 6.1
    assert misc_by_name["Calcium Chloride (CaCl2)"].amount == 8.3
    assert misc_by_name["Epsom Salt (MgSO4)"].amount == 4.1
    assert misc_by_name["Baking Soda (NaHCO3)"].amount == 2.0
    assert misc_by_name["Irish moss"].use == "boil"
    assert misc_by_name["Irish moss"].time_min == 15.0
    assert misc_by_name["Irish moss"].type == "fining"

    # Primary Yeast + 3 Selectable Alternatives (no phantom "Yeast" heading)
    assert len(spec.yeasts) == 1
    assert spec.yeasts[0].lab == "White Labs"
    assert spec.yeasts[0].code == "WLP810"
    assert [y.code for y in res.yeast_alternatives] == ["2112", "S-23", "US-05"]

    # Multi-Step Mash & Fermentation Schedules
    assert len(spec.mash_steps) == 3
    assert [(s.target_temp_c, s.duration_min) for s in spec.mash_steps] == [
        (66.1, 60),
        (75.6, 10),
        (79.4, 10),
    ]
    assert len(spec.fermentation_steps) == 3
    assert [(s.target_temp_c, s.duration_days) for s in spec.fermentation_steps] == [
        (16.7, 7),
        (21.1, 7),
        (7.2, 7),
    ]
    assert "ale" in res.fermentation_alternatives
    assert "hybrid_lager" in res.fermentation_alternatives
    assert res.fermentation_alternatives["ale"][0].target_temp_c == 20.0

    # Published Specs & Target Reconciliation
    assert res.published_specs is not None
    assert res.published_specs.og == 1.055
    assert res.published_specs.fg == 1.017
    assert res.published_specs.abv_pct == 5.1
    assert res.published_specs.ibu == 42.0
    assert res.published_specs.srm == 10.4
    assert res.published_specs.efficiency_pct == 67.0

    summary = calculate_recipe_summary(
        spec.model_dump(),
        batch_size_ml=rec.batch_size_ml,
        efficiency_pct=rec.efficiency_pct,
    )
    assert reconcile_published_specs(summary, res.published_specs) == []

    # Clean chrome-free Notes
    assert "Share Post" not in rec.notes
    assert "SAVE RECIPE" not in rec.notes
    assert "Brewing Notes" in rec.notes
    assert "Partial Mash Version" in rec.notes


def test_parse_aha_member_paywall_detected():
    from carson.importers.aha import parse_aha_html_detailed

    paywall_html = """<!doctype html><html><body>
    <article class="recipes">
      <header class="entry-header"><h1 class="entry-title">Paul's Hefeweizen</h1></header>
      <div id="members-only-prompt">
        <div id="members-only-recipe">
          <div class="loud">AHA Member-Only Content</div>
          <a href="https://homebrewer.memberclicks.net/oauth/v1/authorize">Login here</a>
        </div>
      </div>
    </article></body></html>"""

    res = parse_aha_html_detailed(
        paywall_html,
        source_url="https://homebrewersassociation.org/homebrew-recipe/pauls-hefeweizen/",
    )
    assert res.paywall_detected is True
    assert res.recipe.name == "Paul's Hefeweizen"
    assert any("member paywall" in w.lower() for w in res.warnings)


def test_validate_aha_url_ssrf_guard():
    import pytest
    from carson.importers.aha import validate_aha_url

    assert (
        validate_aha_url("https://homebrewersassociation.org/homebrew-recipe/steam-mcqueen/")
        == "https://homebrewersassociation.org/homebrew-recipe/steam-mcqueen/"
    )
    assert (
        validate_aha_url("http://www.homebrewersassociation.org/homebrew-recipe/steam-mcqueen/")
        == "https://www.homebrewersassociation.org/homebrew-recipe/steam-mcqueen/"
    )
    for bad in (
        "http://127.0.0.1:8085/api/v1/health",
        "https://evil.example.com/homebrew-recipe/test",
        "file:///etc/passwd",
    ):
        with pytest.raises(ValueError):
            validate_aha_url(bad)


def test_library_import_aha_endpoint_saves_only_to_library_unscaled(client):
    from pathlib import Path

    fixture_path = Path(__file__).parent / "fixtures" / "aha_steam_mcqueen.html"
    html = fixture_path.read_text(encoding="utf-8")
    url = "https://homebrewersassociation.org/homebrew-recipe/steam-mcqueen/"

    # Preview via /api/v1/library/import/aha
    prev_resp = client.post("/api/v1/library/import/aha", json={"url": url, "raw_text": html})
    assert prev_resp.status_code == 200
    preview = prev_resp.json()
    assert preview["paywall_detected"] is False
    assert preview["published_specs"]["og"] == 1.055
    assert preview["published_specs"]["efficiency_pct"] == 67.0
    assert len(preview["yeast_alternatives"]) == 3
    assert "hybrid_lager" in preview["fermentation_alternatives"]
    assert preview["recipe"]["efficiency_pct"] == 67.0

    # Commit to Recipe Library
    save_resp = client.post("/api/v1/library", json=preview["recipe"])
    assert save_resp.status_code == 201
    saved = save_resp.json()
    assert saved["name"] == "Steam McQueen"
    assert saved["efficiency_pct"] == 67.0
    assert abs(saved["batch_size_ml"] - 18927.06) < 1.0

    # Verify it lives in Recipe Library and NOT in My Recipes
    lib_list = client.get("/api/v1/library").json()
    assert any(r["id"] == saved["id"] for r in lib_list)
    my_recipes = client.get("/api/v1/recipes").json()
    assert not any(r["name"] == "Steam McQueen" for r in my_recipes)


def test_fetch_aha_public_recipe_does_not_login_even_with_credentials():
    import asyncio
    from pathlib import Path
    import httpx
    from carson.importers.aha import fetch_aha_recipe_url_detailed

    fixture_html = (Path(__file__).parent / "fixtures" / "aha_steam_mcqueen.html").read_text(encoding="utf-8")
    seen_hosts: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen_hosts.append(request.url.host or "")
        return httpx.Response(200, text=fixture_html, request=request)

    res = asyncio.run(
        fetch_aha_recipe_url_detailed(
            "https://homebrewersassociation.org/homebrew-recipe/steam-mcqueen/",
            aha_username="member@example.com",
            aha_password="secret",
            transport=httpx.MockTransport(handler),
        )
    )
    assert res.paywall_detected is False
    assert res.recipe.name == "Steam McQueen"
    assert seen_hosts == ["homebrewersassociation.org"]


def test_fetch_aha_member_only_logs_in_via_memberclicks_oauth():
    import asyncio
    import json
    from pathlib import Path
    import httpx
    from carson.importers.aha import fetch_aha_recipe_url_detailed

    unlocked_html = (Path(__file__).parent / "fixtures" / "aha_steam_mcqueen.html").read_text(encoding="utf-8")
    paywall_html = """<!doctype html><html><body>
    <article class="recipes">
      <header class="entry-header"><h1 class="entry-title">Steam McQueen</h1></header>
      <div id="members-only-prompt">
        <div id="members-only-recipe">
          <div class="loud">AHA Member-Only Content</div>
          <a href="https://homebrewer.memberclicks.net/oauth/v1/authorize?response_type=code&client_id=M2Je4zcB5TemDrzhWH0b&scope=read&state=/homebrew-recipe/steam-mcqueen/&redirect_uri=https://homebrewersassociation.org">Login here</a>
        </div>
      </div>
    </article></body></html>"""

    state = {"logged_in": False, "steps": []}

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if request.url.host == "homebrewersassociation.org" and "/homebrew-recipe/" in request.url.path:
            state["steps"].append(f"GET recipe logged_in={state['logged_in']}")
            return httpx.Response(200, text=unlocked_html if state["logged_in"] else paywall_html, request=request)

        if request.url.host == "homebrewer.memberclicks.net" and request.url.path == "/oauth/v1/authorize":
            state["steps"].append("GET oauth authorize")
            if state["logged_in"]:
                return httpx.Response(
                    302,
                    headers={"Location": "https://homebrewersassociation.org/?code=abc123&state=/homebrew-recipe/steam-mcqueen/"},
                    request=request,
                )
            return httpx.Response(
                302,
                headers={"Location": "https://homebrewer.memberclicks.net/login?return=BASE64_RETURN"},
                request=request,
            )

        if request.url.host == "homebrewer.memberclicks.net" and request.url.path == "/login":
            state["steps"].append("GET mc login")
            return httpx.Response(200, text="<html><body>MC Login SPA</body></html>", request=request)

        if request.url.host == "homebrewer.memberclicks.net" and request.url.path == "/ui-login/v1/authenticate":
            state["steps"].append("POST mc authenticate")
            body = json.loads(request.content.decode("utf-8"))
            assert body["username"] == "brad@bigtrees.beer"
            assert body["password"] == "my-secret-pw"
            assert body["authenticationType"] == 0
            return httpx.Response(200, json={"state": 0, "token": "tok-xyz-999"}, request=request)

        if request.url.host == "homebrewer.memberclicks.net" and request.url.path == "/index.php":
            state["steps"].append("POST loginByToken")
            form_txt = request.content.decode("utf-8")
            assert "mcid_token=tok-xyz-999" in form_txt
            assert "return=BASE64_RETURN" in form_txt
            return httpx.Response(
                302,
                headers={"Location": "https://homebrewersassociation.org/?code=oauth-code-42&state=/homebrew-recipe/steam-mcqueen/"},
                request=request,
            )

        if request.url.host == "homebrewersassociation.org" and request.url.path == "/":
            state["steps"].append("GET aha callback")
            return httpx.Response(200, text="<html><body>AHA Home</body></html>", request=request)

        if request.url.host == "homebrewersassociation.org" and request.url.path == "/wp-admin/admin-ajax.php":
            form_txt = request.content.decode("utf-8")
            if "action=curlToSalesforceAuth" in form_txt:
                state["steps"].append("POST wp ajax token")
                assert "oauth-code-42" in form_txt
                return httpx.Response(
                    200,
                    json={"success": True, "data": json.dumps({"access_token": "acc-123", "userId": "9999"})},
                    request=request,
                )
            if "action=curlToSalesforceJSON" in form_txt:
                state["steps"].append("POST wp ajax profile")
                state["logged_in"] = True
                return httpx.Response(
                    200,
                    json={
                        "success": True,
                        "data": json.dumps({
                            "[Member Status]": "Active",
                            "[Profile ID]": "9999",
                            "[Name | First]": "Brad",
                            "[Member Type]": "Annual",
                        }),
                    },
                    request=request,
                )

        raise AssertionError(f"Unexpected HTTP call: {request.method} {url}")

    # Test 1: Without credentials -> stays paywalled with Settings hint
    no_cred = asyncio.run(
        fetch_aha_recipe_url_detailed(
            "https://homebrewersassociation.org/homebrew-recipe/steam-mcqueen/",
            transport=httpx.MockTransport(handler),
        )
    )
    assert no_cred.paywall_detected is True
    assert any("Settings" in w for w in no_cred.warnings)
    assert state["steps"] == ["GET recipe logged_in=False"]

    # Test 2: With credentials -> completes MemberClicks OAuth and unlocks recipe
    state["steps"].clear()
    unlocked = asyncio.run(
        fetch_aha_recipe_url_detailed(
            "https://homebrewersassociation.org/homebrew-recipe/steam-mcqueen/",
            aha_username="brad@bigtrees.beer",
            aha_password="my-secret-pw",
            transport=httpx.MockTransport(handler),
        )
    )
    assert unlocked.paywall_detected is False
    assert unlocked.recipe.name == "Steam McQueen"
    assert len(unlocked.recipe.recipe_spec.fermentables) == 7
    assert "POST mc authenticate" in state["steps"]
    assert "POST loginByToken" in state["steps"]
    assert "POST wp ajax token" in state["steps"]
    assert "POST wp ajax profile" in state["steps"]


def test_fetch_aha_member_only_invalid_credentials_raises_clean_error():
    import asyncio
    import httpx
    import pytest
    from carson.importers.aha import fetch_aha_recipe_url_detailed

    paywall_html = """<!doctype html><html><body>
    <article class="recipes"><h1 class="entry-title">Locked Recipe</h1>
      <div id="members-only-prompt"><div class="loud">AHA Member-Only Content</div></div>
    </article></body></html>"""

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "homebrewersassociation.org":
            return httpx.Response(200, text=paywall_html, request=request)
        if request.url.path == "/oauth/v1/authorize":
            return httpx.Response(302, headers={"Location": "https://homebrewer.memberclicks.net/login?return=RET"}, request=request)
        if request.url.path == "/login":
            return httpx.Response(200, text="login", request=request)
        if request.url.path == "/ui-login/v1/authenticate":
            return httpx.Response(401, json={"message": "Invalid username or password."}, request=request)
        raise AssertionError(f"Unexpected call {request.url}")

    with pytest.raises(ValueError) as exc_info:
        asyncio.run(
            fetch_aha_recipe_url_detailed(
                "https://homebrewersassociation.org/homebrew-recipe/locked/",
                aha_username="bad@example.com",
                aha_password="wrong-password-123",
                transport=httpx.MockTransport(handler),
            )
        )
    assert "Invalid username or password" in str(exc_info.value)
    assert "wrong-password-123" not in str(exc_info.value)
