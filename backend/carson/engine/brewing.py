from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

from carson.engine.units import (
    c_to_f,
    f_to_c,
    g_to_lb,
    ml_to_gal,
    ml_to_l,
)


@dataclass(frozen=True)
class RecipeSummary:
    og: float
    fg: float
    abv_pct: float
    ibu: float
    color_srm: float
    bu_gu_ratio: float
    pre_boil_gravity: float
    total_fermentables_g: float
    total_hops_g: float


@dataclass(frozen=True)
class WaterAndMashPlan:
    total_grain_mass_g: float
    strike_water_ml: float
    strike_water_temp_c: float
    sparge_water_ml: float
    sparge_water_temp_c: float
    total_water_ml: float
    pre_boil_volume_ml: float
    pre_boil_gravity_sg: float
    post_boil_volume_ml: float
    fermenter_volume_ml: float


NON_MASH_TYPES = {"sugar", "dry_extract", "liquid_extract"}


def calculate_morey_srm(fermentables: list[dict[str, Any]], batch_size_ml: float) -> float:
    batch_gal = ml_to_gal(batch_size_ml)
    if batch_gal <= 0:
        return 0.0
    mcu = 0.0
    for f in fermentables:
        mass_lb = g_to_lb(float(f.get("amount_g") or 0.0))
        lovibond = float(f.get("color_lovibond") or 0.0)
        if mass_lb > 0 and lovibond > 0:
            mcu += (mass_lb * lovibond) / batch_gal
    if mcu <= 0:
        return 0.0
    return round(1.4922 * (mcu ** 0.6859), 1)


def calculate_tinseth_ibu(
    hops: list[dict[str, Any]],
    boil_gravity_sg: float,
    post_boil_volume_ml: float,
) -> float:
    vol_l = ml_to_l(post_boil_volume_ml)
    if vol_l <= 0:
        return 0.0

    bigness = 1.65 * (0.000125 ** max(0.0, boil_gravity_sg - 1.0))
    total_ibu = 0.0

    for h in hops:
        use = (h.get("use") or "boil").lower()
        if use == "dry_hop":
            continue
        amount_g = float(h.get("amount_g") or 0.0)
        aa_pct = float(h.get("alpha_acid_pct") or 0.0)
        if amount_g <= 0 or aa_pct <= 0:
            continue

        time_min = float(h.get("time_min") or 0.0)
        form = (h.get("form") or "pellet").lower()
        form_factor = 1.10 if form in ("pellet", "cryo") else 1.0

        if use == "first_wort":
            # First wort hops contribute roughly equivalent to 60+ min boil + 10% boost
            eff_time = max(time_min, 60.0)
            time_factor = (1.0 - math.exp(-0.04 * eff_time)) / 4.15
            util = bigness * time_factor * form_factor * 1.10
        elif use == "boil":
            time_factor = (1.0 - math.exp(-0.04 * max(0.0, time_min))) / 4.15
            util = bigness * time_factor * form_factor
        elif use in ("flameout", "hopstand", "whirlpool", "aroma"):
            temp_c = float(h.get("temp_c") or 80.0)
            eff_time = time_min if time_min > 0 else 15.0
            # Sub-boiling isomerization decay factor (approx 1.0 at 100°C, ~0.40 at 80°C, ~0.12 at 70°C)
            temp_factor = min(1.0, max(0.0, 2.39e11 * math.exp(-9773.0 / (temp_c + 273.15))))
            time_factor = (1.0 - math.exp(-0.04 * eff_time)) / 4.15
            util = bigness * time_factor * form_factor * temp_factor
        else:
            util = 0.0

        ibu = (util * amount_g * aa_pct * 10.0) / vol_l
        total_ibu += ibu

    return round(total_ibu, 1)


def calculate_abv(og: float, fg: float) -> float:
    if og <= fg or og <= 1.0:
        return 0.0
    # Alternate high-accuracy formula (accurate across normal and imperial gravity beers)
    abv = (76.08 * (og - fg) / (1.775 - og)) * (fg / 0.794)
    return round(max(0.0, abv), 2)


def calculate_recipe_summary(
    recipe_spec: dict[str, Any],
    batch_size_ml: float,
    efficiency_pct: float = 75.0,
    boil_off_rate_ml_hr: float = 3785.41,
    trub_chiller_loss_ml: float = 1892.71,
) -> RecipeSummary:
    fermentables = recipe_spec.get("fermentables") or []
    hops = recipe_spec.get("hops") or []
    yeasts = recipe_spec.get("yeasts") or []
    boil_time_min = float(recipe_spec.get("boil_time_min") or 60.0)

    batch_gal = ml_to_gal(batch_size_ml)
    eff = max(0.01, min(1.0, efficiency_pct / 100.0))

    total_points = 0.0
    total_fermentables_g = 0.0
    for f in fermentables:
        amount_g = float(f.get("amount_g") or 0.0)
        total_fermentables_g += amount_g
        mass_lb = g_to_lb(amount_g)
        pot_sg = float(f.get("potential_sg") or 1.036)
        ftype = (f.get("type") or "grain").lower()
        item_eff = 1.0 if ftype in NON_MASH_TYPES else eff
        total_points += (pot_sg - 1.0) * 1000.0 * mass_lb * item_eff

    og = round(1.0 + (total_points / (1000.0 * batch_gal)), 4) if batch_gal > 0 else 1.0

    # Attenuation from highest-attenuation yeast (or 75% default)
    attenuation = 75.0
    if yeasts:
        att_vals = [float(y.get("attenuation_pct") or 75.0) for y in yeasts]
        attenuation = max(att_vals)
    fg = round(1.0 + (og - 1.0) * (1.0 - attenuation / 100.0), 4)

    abv_pct = calculate_abv(og, fg)
    color_srm = calculate_morey_srm(fermentables, batch_size_ml)

    post_boil_ml = batch_size_ml + trub_chiller_loss_ml
    pre_boil_ml = post_boil_ml + (boil_off_rate_ml_hr * (boil_time_min / 60.0))
    pre_boil_gal = ml_to_gal(pre_boil_ml)
    pre_boil_gravity = (
        round(1.0 + (total_points / (1000.0 * pre_boil_gal)), 4)
        if pre_boil_gal > 0
        else og
    )

    avg_boil_sg = (pre_boil_gravity + og) / 2.0
    ibu = calculate_tinseth_ibu(hops, avg_boil_sg, batch_size_ml)

    gu = (og - 1.0) * 1000.0
    bu_gu = round(ibu / gu, 2) if gu > 0 else 0.0
    total_hops_g = round(sum(float(h.get("amount_g") or 0.0) for h in hops), 2)

    return RecipeSummary(
        og=og,
        fg=fg,
        abv_pct=abv_pct,
        ibu=ibu,
        color_srm=color_srm,
        bu_gu_ratio=bu_gu,
        pre_boil_gravity=pre_boil_gravity,
        total_fermentables_g=round(total_fermentables_g, 2),
        total_hops_g=total_hops_g,
    )


def calculate_water_and_mash(
    recipe_spec: dict[str, Any],
    equipment: dict[str, Any],
    grain_temp_c: float = 20.0,
    strike_temp_constant: float = 0.2,
) -> WaterAndMashPlan:
    fermentables = recipe_spec.get("fermentables") or []
    mash_steps = recipe_spec.get("mash_steps") or []
    boil_time_min = float(recipe_spec.get("boil_time_min") or equipment.get("boil_time_min") or 60.0)

    batch_size_ml = float(equipment.get("batch_size_ml") or 18927.06)
    boil_off_ml_hr = float(equipment.get("boil_off_rate_ml_hr") or 3785.41)
    trub_loss_ml = float(equipment.get("trub_chiller_loss_ml") or 1892.71)
    deadspace_ml = float(equipment.get("mash_tun_deadspace_ml") or 3500.0)
    grain_abs_ml_g = float(equipment.get("grain_absorption_ml_g") or 1.0)
    water_to_grist_ml_g = float(equipment.get("water_to_grist_ml_g") or 3.13)
    no_sparge = bool(equipment.get("no_sparge") or False)
    sparge_temp_c = float(equipment.get("default_sparge_temp_c") or 76.67)

    mashed_grain_g = sum(
        float(f.get("amount_g") or 0.0)
        for f in fermentables
        if (f.get("type") or "grain").lower() not in NON_MASH_TYPES
    )

    post_boil_ml = batch_size_ml + trub_loss_ml
    pre_boil_ml = post_boil_ml + (boil_off_ml_hr * (boil_time_min / 60.0))
    absorption_ml = mashed_grain_g * grain_abs_ml_g
    total_water_ml = pre_boil_ml + absorption_ml

    if no_sparge or mashed_grain_g <= 0:
        strike_water_ml = total_water_ml
        sparge_water_ml = 0.0
    else:
        raw_strike = (mashed_grain_g * water_to_grist_ml_g) + deadspace_ml
        strike_water_ml = min(total_water_ml, raw_strike)
        sparge_water_ml = max(0.0, total_water_ml - strike_water_ml)

    # First saccharification mash step temp (default 66.7°C / 152°F)
    target_mash_c = 66.7
    if mash_steps:
        target_mash_c = float(mash_steps[0].get("target_temp_c") or 66.7)

    if mashed_grain_g > 0 and strike_water_ml > 0:
        # Palmer infusion equation in imperial units: T_strike = (0.2 / R_qt_lb) * (T_mash - T_grain) + T_mash
        strike_qt = strike_water_ml / 946.352946
        grain_lb = g_to_lb(mashed_grain_g)
        r_qt_lb = max(0.75, strike_qt / grain_lb)
        t_mash_f = c_to_f(target_mash_c)
        t_grain_f = c_to_f(grain_temp_c)
        t_strike_f = (strike_temp_constant / r_qt_lb) * (t_mash_f - t_grain_f) + t_mash_f
        strike_temp_c = round(f_to_c(t_strike_f), 2)
    else:
        strike_temp_c = round(target_mash_c, 2)

    summary = calculate_recipe_summary(
        recipe_spec,
        batch_size_ml=batch_size_ml,
        efficiency_pct=float(equipment.get("brewhouse_efficiency_pct") or 75.0),
        boil_off_rate_ml_hr=boil_off_ml_hr,
        trub_chiller_loss_ml=trub_loss_ml,
    )

    return WaterAndMashPlan(
        total_grain_mass_g=round(mashed_grain_g, 1),
        strike_water_ml=round(strike_water_ml, 1),
        strike_water_temp_c=strike_temp_c,
        sparge_water_ml=round(sparge_water_ml, 1),
        sparge_water_temp_c=round(sparge_temp_c, 2),
        total_water_ml=round(total_water_ml, 1),
        pre_boil_volume_ml=round(pre_boil_ml, 1),
        pre_boil_gravity_sg=summary.pre_boil_gravity,
        post_boil_volume_ml=round(post_boil_ml, 1),
        fermenter_volume_ml=round(batch_size_ml, 1),
    )


def scale_recipe_spec(
    recipe_spec: dict[str, Any],
    from_batch_size_ml: float,
    to_batch_size_ml: float,
    from_efficiency_pct: float,
    to_efficiency_pct: float,
) -> dict[str, Any]:
    """Scale fermentables, hops, yeast, and miscs to a new volume and efficiency."""
    if from_batch_size_ml <= 0 or to_batch_size_ml <= 0:
        return recipe_spec

    vol_ratio = to_batch_size_ml / from_batch_size_ml
    eff_ratio = (
        from_efficiency_pct / to_efficiency_pct
        if (from_efficiency_pct > 0 and to_efficiency_pct > 0)
        else 1.0
    )

    scaled = dict(recipe_spec)

    new_ferms = []
    for f in recipe_spec.get("fermentables") or []:
        nf = dict(f)
        ftype = (f.get("type") or "grain").lower()
        factor = vol_ratio if ftype in NON_MASH_TYPES else vol_ratio * eff_ratio
        nf["amount_g"] = round(float(f.get("amount_g") or 0.0) * factor, 2)
        new_ferms.append(nf)
    scaled["fermentables"] = new_ferms

    new_hops = []
    for h in recipe_spec.get("hops") or []:
        nh = dict(h)
        nh["amount_g"] = round(float(h.get("amount_g") or 0.0) * vol_ratio, 2)
        new_hops.append(nh)
    scaled["hops"] = new_hops

    new_yeasts = []
    for y in recipe_spec.get("yeasts") or []:
        ny = dict(y)
        ny["amount_count"] = round(max(0.5, float(y.get("amount_count") or 1.0) * vol_ratio), 2)
        new_yeasts.append(ny)
    scaled["yeasts"] = new_yeasts

    new_miscs = []
    for m in recipe_spec.get("miscs") or []:
        nm = dict(m)
        nm["amount"] = round(float(m.get("amount") or 0.0) * vol_ratio, 2)
        new_miscs.append(nm)
    scaled["miscs"] = new_miscs

    return scaled
