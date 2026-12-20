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
