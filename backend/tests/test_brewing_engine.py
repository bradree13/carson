from __future__ import annotations

from carson.engine.brewing import (
    calculate_abv,
    calculate_morey_srm,
    calculate_recipe_summary,
    calculate_tinseth_ibu,
    calculate_water_and_mash,
    scale_recipe_spec,
)
from carson.engine.units import c_to_f, gal_to_ml, lb_to_g, oz_to_g


def test_sunset_red_ale_calculations():
    """Verify Carson's math engine against Big Trees Brewing's Sunset Red Ale."""
    spec = {
        "fermentables": [
            {"name": "Pale Malt, 2-Row", "amount_g": lb_to_g(10.0), "color_lovibond": 1.8, "potential_sg": 1.037, "type": "grain"},
            {"name": "Caramel Malt 120L", "amount_g": lb_to_g(1.0), "color_lovibond": 120.0, "potential_sg": 1.033, "type": "grain"},
            {"name": "Abbey Malt", "amount_g": lb_to_g(0.5), "color_lovibond": 17.0, "potential_sg": 1.035, "type": "grain"},
            {"name": "Caramunich I", "amount_g": lb_to_g(0.5), "color_lovibond": 34.0, "potential_sg": 1.034, "type": "grain"},
            {"name": "Roasted Barley", "amount_g": oz_to_g(2.0), "color_lovibond": 300.0, "potential_sg": 1.028, "type": "grain"},
            {"name": "Special B", "amount_g": oz_to_g(2.0), "color_lovibond": 140.0, "potential_sg": 1.031, "type": "grain"},
        ],
        "hops": [
            {"name": "Northern Brewer", "amount_g": oz_to_g(1.5), "alpha_acid_pct": 8.0, "form": "pellet", "use": "boil", "time_min": 60},
            {"name": "Willamette", "amount_g": oz_to_g(2.0), "alpha_acid_pct": 5.5, "form": "pellet", "use": "boil", "time_min": 1},
        ],
        "yeasts": [
            {"name": "SafAle English Ale", "amount_count": 1.0, "form": "dry", "attenuation_pct": 75.0},
        ],
        "mash_steps": [
            {"name": "Saccharification", "step_type": "temperature", "target_temp_c": 67.22, "duration_min": 60},
        ],
        "boil_time_min": 60,
    }

    summary = calculate_recipe_summary(spec, batch_size_ml=gal_to_ml(5.0), efficiency_pct=77.0)
    assert 1.064 <= summary.og <= 1.072
    assert 1.015 <= summary.fg <= 1.020
    assert 6.2 <= summary.abv_pct <= 7.2
    assert 35.0 <= summary.ibu <= 48.0
    assert 16.0 <= summary.color_srm <= 23.0
    assert summary.bu_gu_ratio > 0.45

    equipment = {
        "batch_size_ml": gal_to_ml(5.0),
        "boil_time_min": 60,
        "boil_off_rate_ml_hr": gal_to_ml(1.0),
        "trub_chiller_loss_ml": gal_to_ml(0.5),
        "mash_tun_deadspace_ml": 3500.0,
        "grain_absorption_ml_g": 1.0,
        "water_to_grist_ml_g": 3.13,
        "no_sparge": False,
        "brewhouse_efficiency_pct": 77.0,
        "default_sparge_temp_c": 76.67,
    }
    plan = calculate_water_and_mash(spec, equipment, grain_temp_c=20.0)
    assert plan.total_water_ml > plan.pre_boil_volume_ml > plan.post_boil_volume_ml
    assert plan.strike_water_ml > 0
    assert plan.sparge_water_ml > 0
    # Strike water temp should be above mash target (153°F -> ~161-166°F)
    assert 159.0 <= c_to_f(plan.strike_water_temp_c) <= 168.0


def test_scale_recipe_doubles_for_10_gal():
    spec = {
        "fermentables": [{"name": "2-Row", "amount_g": 4535.92, "color_lovibond": 1.8, "potential_sg": 1.037, "type": "grain"}],
        "hops": [{"name": "Cascade", "amount_g": 28.35, "alpha_acid_pct": 5.5, "form": "pellet", "use": "boil", "time_min": 60}],
        "yeasts": [{"name": "US-05", "amount_count": 1.0, "form": "dry", "attenuation_pct": 80.0}],
        "miscs": [{"name": "Whirlfloc", "amount": 1.0, "unit_kind": "count", "use": "boil"}],
    }
    scaled = scale_recipe_spec(spec, gal_to_ml(5.0), gal_to_ml(10.0), 77.0, 77.0)
    assert abs(scaled["fermentables"][0]["amount_g"] - 9071.84) < 0.5
    assert abs(scaled["hops"][0]["amount_g"] - 56.70) < 0.2
    assert scaled["yeasts"][0]["amount_count"] == 2.0


def test_abv_srm_and_hopstand_ibu():
    assert 6.0 <= calculate_abv(1.060, 1.012) <= 6.6
    assert calculate_morey_srm([], gal_to_ml(5.0)) == 0.0
    ibu = calculate_tinseth_ibu(
        [{"name": "Citra", "amount_g": 56.7, "alpha_acid_pct": 14.0, "form": "pellet", "use": "hopstand", "time_min": 20, "temp_c": 80.0}],
        boil_gravity_sg=1.060,
        post_boil_volume_ml=gal_to_ml(5.0),
    )
    assert 5.0 < ibu < 25.0
