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
