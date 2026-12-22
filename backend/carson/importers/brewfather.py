from __future__ import annotations

import json
import xml.etree.ElementTree as ET
from typing import Any

import httpx

from carson.engine.units import (
    ebc_to_lovibond,
    kg_to_g,
    l_to_ml,
    yield_pct_to_potential_sg,
)
from carson.importers.malt_lookup import guess_malt_specs
from carson.schemas import (
    BjcpStyle,
    FermentationStep,
    InventoryItemIn,
    LibraryRecipeIn,
    MashStep,
    RecipeFermentable,
    RecipeHop,
    RecipeMisc,
    RecipeSpec,
    RecipeYeast,
    WaterProfile,
)

BREWFATHER_API_BASE = "https://api.brewfather.app/v2"


def _map_hop_use(raw_use: str) -> str:
    low = (raw_use or "boil").strip().lower()
    if "first" in low:
        return "first_wort"
    if "dry" in low:
        return "dry_hop"
    if "aroma" in low or "hopstand" in low or "whirlpool" in low:
        return "hopstand"
    if "flame" in low:
        return "flameout"
    return "boil"


def _map_fermentable_type(raw_type: str) -> str:
    low = (raw_type or "grain").strip().lower()
    if "sugar" in low:
        return "sugar"
    if "dry" in low and "extract" in low:
        return "dry_extract"
    if "extract" in low:
        return "liquid_extract"
    if "adjunct" in low:
        return "adjunct"
    return "grain"


def _to_float(val: Any) -> float | None:
    if val is None or val == "":
        return None
    try:
        return float(val)
    except (ValueError, TypeError):
        return None


def _round_opt(val: float | None, digits: int = 1) -> float | None:
    return round(val, digits) if val is not None else None


def _parse_brewfather_water(water_obj: dict[str, Any] | None) -> WaterProfile | None:
    if not isinstance(water_obj, dict) or not water_obj:
        return None

    target = water_obj.get("target") if isinstance(water_obj.get("target"), dict) else None
    source = water_obj.get("source") if isinstance(water_obj.get("source"), dict) else None
    total = water_obj.get("total") if isinstance(water_obj.get("total"), dict) else None
    mash = water_obj.get("mash") if isinstance(water_obj.get("mash"), dict) else None

    # Prefer total adjusted brewing water chemistry, then target, mash, source
    chem = None
    for cand in (total, target, mash, source):
        if cand and any(_to_float(cand.get(k)) is not None for k in ("calcium", "magnesium", "sodium", "chloride", "sulfate", "bicarbonate")):
            chem = cand
            break

    mash_ph = _to_float(water_obj.get("mashPh"))
    name = str((target or {}).get("name") or (chem or {}).get("name") or (source or {}).get("name") or "").strip()
    source_name = str((source or {}).get("name") or "").strip()

    if not chem and mash_ph is None and not name:
        return None

    ca = _to_float((chem or {}).get("calcium"))
    mg = _to_float((chem or {}).get("magnesium"))
    na = _to_float((chem or {}).get("sodium"))
    cl = _to_float((chem or {}).get("chloride"))
    so4 = _to_float((chem or {}).get("sulfate"))
    hco3 = _to_float((chem or {}).get("bicarbonate"))
    ph = _to_float((chem or {}).get("ph"))
    ratio = _to_float((chem or {}).get("soClRatio"))
    if ratio is None and so4 is not None and cl is not None and cl > 0:
        ratio = round(so4 / cl, 2)

    return WaterProfile(
        name=name,
        source_name=source_name,
        calcium_ppm=_round_opt(ca, 1),
        magnesium_ppm=_round_opt(mg, 1),
        sodium_ppm=_round_opt(na, 1),
        chloride_ppm=_round_opt(cl, 1),
        sulfate_ppm=_round_opt(so4, 1),
        bicarbonate_ppm=_round_opt(hco3, 1),
        ph=_round_opt(ph, 2),
        mash_ph=_round_opt(mash_ph, 2),
        so4_cl_ratio=_round_opt(ratio, 2),
    )


def _parse_brewfather_style(style_obj: dict[str, Any] | None) -> BjcpStyle | None:
    if not isinstance(style_obj, dict) or not style_obj:
        return None
    name = str(style_obj.get("name") or "").strip()
    category = str(style_obj.get("category") or "").strip()
    cat_num = str(style_obj.get("categoryNumber") or "").strip()
    letter = str(style_obj.get("styleLetter") or "").strip()
    code = f"{cat_num}{letter}".strip() or str(style_obj.get("carbonationStyle") or "").strip()
    guide = str(style_obj.get("styleGuide") or "").strip()
    if not name and not code:
        return None
    return BjcpStyle(
        code=code,
        guide=guide,
        name=name,
        category=category,
        og_min=_to_float(style_obj.get("ogMin")),
        og_max=_to_float(style_obj.get("ogMax")),
        fg_min=_to_float(style_obj.get("fgMin")),
        fg_max=_to_float(style_obj.get("fgMax")),
        ibu_min=_to_float(style_obj.get("ibuMin")),
        ibu_max=_to_float(style_obj.get("ibuMax")),
        abv_min=_to_float(style_obj.get("abvMin")),
        abv_max=_to_float(style_obj.get("abvMax")),
        color_srm_min=_to_float(style_obj.get("colorMin")),
        color_srm_max=_to_float(style_obj.get("colorMax")),
    )


def parse_brewfather_recipe(data: dict[str, Any]) -> LibraryRecipeIn:
    """Convert a Brewfather API/JSON recipe object into Carson's canonical LibraryRecipeIn."""
    batch_size_l = float(data.get("batchSize") or 18.927)
    boil_time = int(data.get("boilTime") or 60)
    efficiency = float(data.get("efficiency") or 75.0)

    fermentables: list[RecipeFermentable] = []
    for f in data.get("fermentables") or []:
        name = (f.get("name") or "Unknown Fermentable").strip()
        amount_kg = float(f.get("amount") or 0.0)
        # Brewfather stores fermentable color in EBC
        raw_color = f.get("color")
        if raw_color is not None:
            color_l = round(ebc_to_lovibond(float(raw_color)), 2)
        else:
            color_l, _, _ = guess_malt_specs(name)

        pot = f.get("potential")
        if pot is not None and float(pot) > 1.0:
            potential_sg = float(pot)
        elif f.get("yield") is not None:
            potential_sg = yield_pct_to_potential_sg(float(f["yield"]))
        else:
            _, potential_sg, _ = guess_malt_specs(name)

        fermentables.append(
            RecipeFermentable(
                name=name,
                amount_g=round(kg_to_g(amount_kg), 2),
                color_lovibond=color_l,
                potential_sg=potential_sg,
                type=_map_fermentable_type(str(f.get("type") or "grain")),
                add_after_boil=bool(f.get("addAfterBoil") or False),
            )
        )

    hops: list[RecipeHop] = []
    for h in data.get("hops") or []:
        use = _map_hop_use(str(h.get("use") or "Boil"))
        raw_time = h.get("time")
        time_min = float(raw_time) if raw_time is not None else (0.0 if use == "dry_hop" else 60.0)
        hops.append(
            RecipeHop(
                name=(h.get("name") or "Unknown Hop").strip(),
                amount_g=round(float(h.get("amount") or 0.0), 2),
                alpha_acid_pct=float(h.get("alpha") or 5.0),
                form=(str(h.get("type") or "pellet")).lower(),
                use=use,
                time_min=None if use == "dry_hop" else time_min,
                temp_c=float(h["temp"]) if h.get("temp") is not None else None,
                dry_hop_day=int(h["day"]) if (use == "dry_hop" and h.get("day") is not None) else None,
            )
        )

    yeasts: list[RecipeYeast] = []
    for y in data.get("yeasts") or []:
        yeasts.append(
            RecipeYeast(
                name=(y.get("name") or "Unknown Yeast").strip(),
                lab=str(y.get("laboratory") or ""),
                code=str(y.get("productId") or ""),
                amount_count=float(y.get("amount") or 1.0),
                form=str(y.get("form") or "dry").lower(),
                attenuation_pct=float(y.get("attenuation") or 75.0),
                min_temp_c=float(y["minTemp"]) if y.get("minTemp") is not None else None,
                max_temp_c=float(y["maxTemp"]) if y.get("maxTemp") is not None else None,
            )
        )

    miscs: list[RecipeMisc] = []
    for m in data.get("miscs") or []:
        raw_unit = str(m.get("unit") or "g").strip()
        unit_str = raw_unit.lower()
        amt = float(m.get("amount") or 0.0)
        display_unit = raw_unit
        if unit_str in ("kg",):
            unit_kind = "mass_g"
            amt = kg_to_g(amt)
            display_unit = "g"
        elif unit_str in ("g", "gram", "grams"):
            unit_kind = "mass_g"
            display_unit = "g"
        elif unit_str in ("ml", "l"):
            unit_kind = "volume_ml"
            if unit_str == "l":
                amt = l_to_ml(amt)
            display_unit = "ml"
        else:
            unit_kind = "count"
        miscs.append(
            RecipeMisc(
                name=(m.get("name") or "Unknown Misc").strip(),
                amount=round(amt, 2),
                unit_kind=unit_kind,  # type: ignore[arg-type]
                unit=display_unit,
                use=str(m.get("use") or "boil").lower(),
                time_min=float(m["time"]) if m.get("time") is not None else None,
                time_is_days=bool(m.get("timeIsDays") or False),
                type=str(m.get("type") or "other").lower(),
            )
        )

    mash_steps: list[MashStep] = []
    mash_obj = data.get("mash") or {}
    mash_profile_name = str(mash_obj.get("name") or "").strip() if isinstance(mash_obj, dict) else ""
    for idx, st in enumerate(mash_obj.get("steps") or [] if isinstance(mash_obj, dict) else []):
        step_name = str(st.get("name") or "").strip() or (
            "Mash Step" if idx == 0 else f"Step {idx + 1}"
        )
        mash_steps.append(
            MashStep(
                name=step_name,
                step_type=str(st.get("type") or "temperature").lower(),
                target_temp_c=float(st.get("stepTemp") or 66.7),
                duration_min=int(st.get("stepTime") or 60),
            )
        )
    if not mash_steps:
        mash_steps = [MashStep(name="Saccharification", step_type="temperature", target_temp_c=66.7, duration_min=60)]

    ferm_steps: list[FermentationStep] = []
    ferm_obj = data.get("fermentation") or {}
    ferm_profile_name = str(ferm_obj.get("name") or "").strip() if isinstance(ferm_obj, dict) else ""
    for st in ferm_obj.get("steps") or [] if isinstance(ferm_obj, dict) else []:
        ferm_steps.append(
            FermentationStep(
                name=str(st.get("name") or st.get("type") or "Primary").strip() or "Primary",
                target_temp_c=float(st.get("stepTemp") or 20.0),
                duration_days=int(st.get("stepTime") or 14),
            )
        )
    if not ferm_steps:
        primary_temp = float(data.get("primaryTemp") or 20.0)
        ferm_steps = [FermentationStep(name="Primary", target_temp_c=primary_temp, duration_days=14)]

    water_profile = _parse_brewfather_water(data.get("water"))
    style_obj = data.get("style") or {}
    bjcp_style = _parse_brewfather_style(style_obj)
    tags = data.get("tags") or []
    if not isinstance(tags, list):
        tags = []

    return LibraryRecipeIn(
        name=(data.get("name") or "Untitled Brewfather Recipe").strip() or "Untitled Brewfather Recipe",
        author=str(data.get("author") or "").strip(),
        style_name=str(style_obj.get("name") or "").strip(),
        style_category=str(style_obj.get("category") or "").strip(),
        recipe_type=str(data.get("type") or "All Grain"),
        source_type="brewfather",
        source_external_id=str(data.get("_id") or "") or None,
        source_url="",
        batch_size_ml=round(l_to_ml(batch_size_l), 2),
        boil_time_min=boil_time,
        efficiency_pct=efficiency,
        recipe_spec=RecipeSpec(
            fermentables=fermentables,
            hops=hops,
            yeasts=yeasts,
            miscs=miscs,
            mash_profile_name=mash_profile_name,
            mash_steps=mash_steps,
            fermentation_profile_name=ferm_profile_name,
            fermentation_steps=ferm_steps,
            water_profile=water_profile,
            bjcp_style=bjcp_style,
            boil_time_min=boil_time,
            carbonation_vol_co2=float(data.get("carbonation") or 2.4),
        ),
        tags=[str(t) for t in tags if t],
        notes=str(data.get("notes") or ""),
        raw_import_payload=json.dumps(data)[:50000],
    )


def parse_beerxml_recipes(xml_content: str) -> list[LibraryRecipeIn]:
    """Parse BeerXML 1.0 (<RECIPES><RECIPE>...) into LibraryRecipeIn items."""
    root = ET.fromstring(xml_content)
    recipe_nodes = root.findall(".//RECIPE") if root.tag.upper() != "RECIPE" else [root]
    results: list[LibraryRecipeIn] = []

    def txt(el: ET.Element, tag: str, default: str = "") -> str:
        child = el.find(tag)
        return (child.text or "").strip() if child is not None else default

    def num(el: ET.Element, tag: str, default: float = 0.0) -> float:
        raw = txt(el, tag, "")
        try:
            return float(raw)
        except ValueError:
            return default

    for r in recipe_nodes:
        name = txt(r, "NAME", "Untitled BeerXML Recipe")
        batch_size_l = num(r, "BATCH_SIZE", 18.927)
        boil_time = int(num(r, "BOIL_TIME", 60))
        efficiency = num(r, "EFFICIENCY", 75.0)

        ferms: list[RecipeFermentable] = []
        for f in r.findall("./FERMENTABLES/FERMENTABLE"):
            fname = txt(f, "NAME", "Unknown Grain")
            amt_kg = num(f, "AMOUNT", 0.0)
            color_srm = num(f, "COLOR", 2.0)
            # BeerXML COLOR is in SRM/Lovibond (closely aligned)
            yield_pct = num(f, "YIELD", 78.0)
            ferms.append(
                RecipeFermentable(
                    name=fname,
                    amount_g=round(kg_to_g(amt_kg), 2),
                    color_lovibond=round(color_srm, 2),
                    potential_sg=yield_pct_to_potential_sg(yield_pct),
                    type=_map_fermentable_type(txt(f, "TYPE", "Grain")),
                    add_after_boil=txt(f, "ADD_AFTER_BOIL", "FALSE").upper() == "TRUE",
                )
            )

        hops: list[RecipeHop] = []
        for h in r.findall("./HOPS/HOP"):
            use = _map_hop_use(txt(h, "USE", "Boil"))
            amt_kg = num(h, "AMOUNT", 0.0)
            hops.append(
                RecipeHop(
                    name=txt(h, "NAME", "Unknown Hop"),
                    amount_g=round(kg_to_g(amt_kg), 2),
                    alpha_acid_pct=num(h, "ALPHA", 5.0),
                    form=txt(h, "FORM", "Pellet").lower(),
                    use=use,
                    time_min=None if use == "dry_hop" else num(h, "TIME", 60.0),
                )
            )

        yeasts: list[RecipeYeast] = []
        for y in r.findall("./YEASTS/YEAST"):
            yeasts.append(
                RecipeYeast(
                    name=txt(y, "NAME", "Unknown Yeast"),
                    lab=txt(y, "LABORATORY", ""),
                    code=txt(y, "PRODUCT_ID", ""),
                    amount_count=1.0,
                    form=txt(y, "FORM", "Dry").lower(),
                    attenuation_pct=num(y, "ATTENUATION", 75.0),
                    min_temp_c=num(y, "MIN_TEMPERATURE", 18.0) or None,
                    max_temp_c=num(y, "MAX_TEMPERATURE", 22.0) or None,
                )
            )

        miscs: list[RecipeMisc] = []
        for m in r.findall("./MISCS/MISC"):
            amt = num(m, "AMOUNT", 0.0)
            is_weight = txt(m, "AMOUNT_IS_WEIGHT", "TRUE").upper() == "TRUE"
            use_val = txt(m, "USE", "Boil").lower()
            miscs.append(
                RecipeMisc(
                    name=txt(m, "NAME", "Misc"),
                    amount=round(kg_to_g(amt) if is_weight else l_to_ml(amt), 2),
                    unit_kind="mass_g" if is_weight else "volume_ml",
                    unit="g" if is_weight else "ml",
                    use=use_val,
                    time_min=num(m, "TIME", 0.0) or None,
                    type=txt(m, "TYPE", "Other").lower(),
                )
            )

        mash_el = r.find("MASH")
        mash_profile_name = txt(mash_el, "NAME", "") if mash_el is not None else ""
        mash_steps: list[MashStep] = []
        for st in r.findall("./MASH/MASH_STEPS/MASH_STEP"):
            mash_steps.append(
                MashStep(
                    name=txt(st, "NAME", "Mash Step"),
                    step_type=txt(st, "TYPE", "Infusion").lower(),
                    target_temp_c=num(st, "STEP_TEMP", 66.7),
                    duration_min=int(num(st, "STEP_TIME", 60)),
                )
            )
        if not mash_steps:
            mash_steps = [MashStep(name="Saccharification", target_temp_c=66.7, duration_min=60)]

        ferm_temp = num(r, "PRIMARY_TEMP", 20.0)
        ferm_days = int(num(r, "PRIMARY_AGE", 14))
        ferm_steps = [FermentationStep(name="Primary", target_temp_c=ferm_temp, duration_days=ferm_days)]
        sec_days = int(num(r, "SECONDARY_AGE", 0))
        if sec_days > 0:
            ferm_steps.append(
                FermentationStep(
                    name="Secondary",
                    target_temp_c=num(r, "SECONDARY_TEMP", ferm_temp),
                    duration_days=sec_days,
                )
            )
        tert_days = int(num(r, "TERTIARY_AGE", 0))
        if tert_days > 0:
            ferm_steps.append(
                FermentationStep(
                    name="Tertiary",
                    target_temp_c=num(r, "TERTIARY_TEMP", ferm_temp),
                    duration_days=tert_days,
                )
            )

        water_profile: WaterProfile | None = None
        water_el = r.find("./WATERS/WATER")
        if water_el is not None:
            ca = _to_float(txt(water_el, "CALCIUM", ""))
            mg = _to_float(txt(water_el, "MAGNESIUM", ""))
            na = _to_float(txt(water_el, "SODIUM", ""))
            cl = _to_float(txt(water_el, "CHLORIDE", ""))
            so4 = _to_float(txt(water_el, "SULFATE", ""))
            hco3 = _to_float(txt(water_el, "BICARBONATE", ""))
            ph = _to_float(txt(water_el, "PH", ""))
            ratio = round(so4 / cl, 2) if (so4 is not None and cl is not None and cl > 0) else None
            water_profile = WaterProfile(
                name=txt(water_el, "NAME", ""),
                calcium_ppm=_round_opt(ca, 1),
                magnesium_ppm=_round_opt(mg, 1),
                sodium_ppm=_round_opt(na, 1),
                chloride_ppm=_round_opt(cl, 1),
                sulfate_ppm=_round_opt(so4, 1),
                bicarbonate_ppm=_round_opt(hco3, 1),
                ph=_round_opt(ph, 2),
                so4_cl_ratio=ratio,
            )

        style_el = r.find("STYLE")
        style_name = txt(style_el, "NAME", "") if style_el is not None else ""
        style_cat = txt(style_el, "CATEGORY", "") if style_el is not None else ""
        bjcp_style: BjcpStyle | None = None
        if style_el is not None and (style_name or txt(style_el, "CATEGORY_NUMBER", "")):
            code = f"{txt(style_el, 'CATEGORY_NUMBER', '')}{txt(style_el, 'STYLE_LETTER', '')}".strip()
            bjcp_style = BjcpStyle(
                code=code,
                guide=txt(style_el, "STYLE_GUIDE", ""),
                name=style_name,
                category=style_cat,
                og_min=_to_float(txt(style_el, "OG_MIN", "")),
                og_max=_to_float(txt(style_el, "OG_MAX", "")),
                fg_min=_to_float(txt(style_el, "FG_MIN", "")),
                fg_max=_to_float(txt(style_el, "FG_MAX", "")),
                ibu_min=_to_float(txt(style_el, "IBU_MIN", "")),
                ibu_max=_to_float(txt(style_el, "IBU_MAX", "")),
                abv_min=_to_float(txt(style_el, "ABV_MIN", "")),
                abv_max=_to_float(txt(style_el, "ABV_MAX", "")),
                color_srm_min=_to_float(txt(style_el, "COLOR_MIN", "")),
                color_srm_max=_to_float(txt(style_el, "COLOR_MAX", "")),
            )

        results.append(
            LibraryRecipeIn(
                name=name,
                author=txt(r, "BREWER", ""),
                style_name=style_name,
                style_category=style_cat,
                recipe_type=txt(r, "TYPE", "All Grain"),
                source_type="beerxml",
                source_external_id=None,
                batch_size_ml=round(l_to_ml(batch_size_l), 2),
                boil_time_min=boil_time,
                efficiency_pct=efficiency,
                recipe_spec=RecipeSpec(
                    fermentables=ferms,
                    hops=hops,
                    yeasts=yeasts,
                    miscs=miscs,
                    mash_profile_name=mash_profile_name,
                    mash_steps=mash_steps,
                    fermentation_steps=ferm_steps,
                    water_profile=water_profile,
                    bjcp_style=bjcp_style,
                    boil_time_min=boil_time,
                    carbonation_vol_co2=num(r, "CARBONATION", 2.4),
                ),
                notes=txt(r, "NOTES", ""),
            )
        )
    return results


def parse_uploaded_recipe_file(filename: str, content_bytes: bytes) -> list[LibraryRecipeIn]:
    text = content_bytes.decode("utf-8", errors="replace").strip()
    low_name = filename.lower()

    if low_name.endswith(".xml") or text.startswith("<"):
        return parse_beerxml_recipes(text)

    data = json.loads(text)
    if isinstance(data, list):
        return [parse_brewfather_recipe(item) for item in data if isinstance(item, dict)]
    if isinstance(data, dict):
        # Handle BeerJSON wrapper or single Brewfather recipe
        if "beerjson" in data and isinstance(data["beerjson"], dict):
            # Basic BeerJSON compatibility
            bj_recipes = data["beerjson"].get("recipes") or []
            return [_parse_beerjson_recipe(r) for r in bj_recipes]
        if "recipes" in data and isinstance(data["recipes"], list):
            return [parse_brewfather_recipe(item) for item in data["recipes"] if isinstance(item, dict)]
        return [parse_brewfather_recipe(data)]
    return []


def _parse_beerjson_recipe(r: dict[str, Any]) -> LibraryRecipeIn:
    batch_vol = r.get("batch_size") or {}
    val = float(batch_vol.get("value") or 18.927)
    unit = str(batch_vol.get("unit") or "l").lower()
    batch_ml = l_to_ml(val) if unit == "l" else val * 3785.411784
    boil_min = int((r.get("boil") or {}).get("boil_time", {}).get("value") or 60)
    eff = float((r.get("efficiency") or {}).get("brewhouse", {}).get("value") or 75.0)
    ingredients = r.get("ingredients") or {}

    ferms = []
    for f in ingredients.get("fermentable_additions") or []:
        amt = f.get("amount") or {}
        a_val = float(amt.get("value") or 0.0)
        a_unit = str(amt.get("unit") or "kg").lower()
        amt_g = kg_to_g(a_val) if a_unit == "kg" else (a_val * 453.59237 if a_unit == "lb" else a_val)
        col = float((f.get("color") or {}).get("value") or 2.0)
        ferms.append(
            RecipeFermentable(
                name=str(f.get("name") or "Malt"),
                amount_g=round(amt_g, 2),
                color_lovibond=round(col, 2),
                potential_sg=1.036,
                type=str(f.get("type") or "grain"),
            )
        )

    hops = []
    for h in ingredients.get("hop_additions") or []:
        amt = h.get("amount") or {}
        a_val = float(amt.get("value") or 0.0)
        a_unit = str(amt.get("unit") or "g").lower()
        amt_g = a_val * 28.349523125 if a_unit == "oz" else a_val
        aa = float((h.get("alpha_acid") or {}).get("value") or 5.0)
        timing = h.get("timing") or {}
        use = _map_hop_use(str(timing.get("use") or "boil"))
        t_val = float((timing.get("duration") or {}).get("value") or 60.0)
        hops.append(
            RecipeHop(
                name=str(h.get("name") or "Hop"),
                amount_g=round(amt_g, 2),
                alpha_acid_pct=aa,
                form=str(h.get("form") or "pellet"),
                use=use,
                time_min=None if use == "dry_hop" else t_val,
            )
        )

    yeasts = []
    for y in ingredients.get("culture_additions") or []:
        yeasts.append(
            RecipeYeast(
                name=str(y.get("name") or "Yeast"),
                lab=str(y.get("producer") or ""),
                code=str(y.get("product_id") or ""),
                amount_count=1.0,
                form=str(y.get("form") or "dry"),
                attenuation_pct=75.0,
            )
        )

    miscs: list[RecipeMisc] = []
    for m in ingredients.get("miscellaneous_additions") or []:
        amt = m.get("amount") or {}
        a_val = float(amt.get("value") or 0.0)
        a_unit = str(amt.get("unit") or "g").strip()
        u_low = a_unit.lower()
        if u_low == "kg":
            unit_kind, a_val, a_unit = "mass_g", kg_to_g(a_val), "g"
        elif u_low == "g":
            unit_kind = "mass_g"
        elif u_low in ("ml", "l"):
            unit_kind = "volume_ml"
            if u_low == "l":
                a_val, a_unit = l_to_ml(a_val), "ml"
        else:
            unit_kind = "count"
        timing = m.get("timing") or {}
        dur = timing.get("duration") or {}
        t_val = _to_float(dur.get("value"))
        t_is_days = str(dur.get("unit") or "").lower().startswith("day")
        miscs.append(
            RecipeMisc(
                name=str(m.get("name") or "Misc"),
                amount=round(a_val, 2),
                unit_kind=unit_kind,  # type: ignore[arg-type]
                unit=a_unit,
                use=str(timing.get("use") or "boil").lower(),
                time_min=t_val,
                time_is_days=t_is_days,
                type=str(m.get("type") or "other").lower(),
            )
        )

    mash_obj = r.get("mash") or {}
    mash_profile_name = str(mash_obj.get("name") or "").strip() if isinstance(mash_obj, dict) else ""
    mash_steps: list[MashStep] = []
    for st in (mash_obj.get("mash_steps") or []) if isinstance(mash_obj, dict) else []:
        t_obj = st.get("step_temperature") or {}
        t_val = _to_float(t_obj.get("value")) or 66.7
        if str(t_obj.get("unit") or "C").upper() == "F":
            t_val = (t_val - 32.0) * 5.0 / 9.0
        d_obj = st.get("step_time") or {}
        d_val = int(_to_float(d_obj.get("value")) or 60)
        mash_steps.append(
            MashStep(
                name=str(st.get("name") or "Mash Step"),
                step_type=str(st.get("type") or "temperature").lower(),
                target_temp_c=round(t_val, 2),
                duration_min=d_val,
            )
        )
    if not mash_steps:
        mash_steps = [MashStep(name="Saccharification", target_temp_c=66.7, duration_min=60)]

    ferm_obj = r.get("fermentation") or {}
    ferm_profile_name = str(ferm_obj.get("name") or "").strip() if isinstance(ferm_obj, dict) else ""
    ferm_steps: list[FermentationStep] = []
    for st in (ferm_obj.get("fermentation_steps") or []) if isinstance(ferm_obj, dict) else []:
        t_obj = st.get("start_temperature") or {}
        t_val = _to_float(t_obj.get("value")) or 20.0
        if str(t_obj.get("unit") or "C").upper() == "F":
            t_val = (t_val - 32.0) * 5.0 / 9.0
        d_obj = st.get("step_time") or {}
        d_val = int(_to_float(d_obj.get("value")) or 14)
        ferm_steps.append(
            FermentationStep(
                name=str(st.get("name") or "Primary"),
                target_temp_c=round(t_val, 2),
                duration_days=d_val,
            )
        )
    if not ferm_steps:
        ferm_steps = [FermentationStep(name="Primary", target_temp_c=20.0, duration_days=14)]

    water_profile: WaterProfile | None = None
    water_list = ingredients.get("water_additions") or []
    if water_list and isinstance(water_list[0], dict):
        w0 = water_list[0]
        ca = _to_float((w0.get("calcium") or {}).get("value"))
        mg = _to_float((w0.get("magnesium") or {}).get("value"))
        na = _to_float((w0.get("sodium") or {}).get("value"))
        cl = _to_float((w0.get("chloride") or {}).get("value"))
        so4 = _to_float((w0.get("sulfate") or {}).get("value"))
        hco3 = _to_float((w0.get("bicarbonate") or {}).get("value"))
        ph = _to_float((w0.get("ph") or {}).get("value"))
        ratio = round(so4 / cl, 2) if (so4 is not None and cl is not None and cl > 0) else None
        water_profile = WaterProfile(
            name=str(w0.get("name") or ""),
            calcium_ppm=_round_opt(ca, 1),
            magnesium_ppm=_round_opt(mg, 1),
            sodium_ppm=_round_opt(na, 1),
            chloride_ppm=_round_opt(cl, 1),
            sulfate_ppm=_round_opt(so4, 1),
            bicarbonate_ppm=_round_opt(hco3, 1),
            ph=_round_opt(ph, 2),
            so4_cl_ratio=ratio,
        )

    st_obj = r.get("style") or {}
    st_name = str(st_obj.get("name") or "").strip()
    st_cat = str(st_obj.get("category") or "").strip()
    st_code = f"{st_obj.get('category_id') or ''}{st_obj.get('style_letter') or ''}".strip()
    bjcp_style = (
        BjcpStyle(
            code=st_code,
            guide=str(st_obj.get("style_guide") or "").strip(),
            name=st_name,
            category=st_cat,
        )
        if (st_name or st_code)
        else None
    )

    return LibraryRecipeIn(
        name=str(r.get("name") or "BeerJSON Recipe"),
        author=str(r.get("author") or ""),
        style_name=st_name,
        style_category=st_cat,
        recipe_type=str(r.get("type") or "All Grain"),
        source_type="beerjson",
        batch_size_ml=round(batch_ml, 2),
        boil_time_min=boil_min,
        efficiency_pct=eff,
        recipe_spec=RecipeSpec(
            fermentables=ferms,
            hops=hops,
            yeasts=yeasts,
            miscs=miscs,
            mash_profile_name=mash_profile_name,
            mash_steps=mash_steps,
            fermentation_profile_name=ferm_profile_name,
            fermentation_steps=ferm_steps,
            water_profile=water_profile,
            bjcp_style=bjcp_style,
            boil_time_min=boil_min,
        ),
        notes=str(r.get("notes") or ""),
    )


async def fetch_brewfather_recipes_api(user_id: str, api_key: str) -> list[LibraryRecipeIn]:
    """Fetch all recipes (complete=true) from Brewfather API v2."""
    recipes: list[LibraryRecipeIn] = []
    async with httpx.AsyncClient(
        auth=(user_id, api_key),
        timeout=20.0,
    ) as client:
        start_after: str | None = None
        for _ in range(20):
            params: dict[str, Any] = {"complete": "true", "limit": 50}
            if start_after:
                params["start_after"] = start_after
            resp = await client.get(f"{BREWFATHER_API_BASE}/recipes", params=params)
            resp.raise_for_status()
            batch = resp.json()
            if not batch:
                break
            for item in batch:
                recipes.append(parse_brewfather_recipe(item))
            if len(batch) < 50:
                break
            start_after = batch[-1].get("_id")
            if not start_after:
                break
    return recipes


def parse_brewfather_inventory_item(category: str, item: dict[str, Any]) -> InventoryItemIn:
    """Convert a Brewfather inventory object (fermentable/hop/yeast/misc) into InventoryItemIn."""
    name = (item.get("name") or "Unnamed Item").strip()
    bf_id = str(item.get("_id") or "") or None
    inv_amount = float(item.get("inventory") or 0.0)
    best_before = None
    if item.get("bestBeforeDate"):
        # Brewfather sometimes stores epoch ms or ISO string
        raw_bb = item["bestBeforeDate"]
        if isinstance(raw_bb, str):
            best_before = raw_bb[:10]

    if category == "fermentable":
        raw_col = item.get("color")
        lov = round(ebc_to_lovibond(float(raw_col)), 2) if raw_col is not None else guess_malt_specs(name)[0]
        _, ppg, ftype = guess_malt_specs(name)
        if item.get("potential") and float(item["potential"]) > 1.0:
            ppg = float(item["potential"])
        elif item.get("yield"):
            ppg = yield_pct_to_potential_sg(float(item["yield"]))
        return InventoryItemIn(
            name=name,
            category="fermentable",
            quantity=round(kg_to_g(inv_amount), 2),
            unit_kind="mass_g",
            color_lovibond=lov,
            fermentable_type=ftype,
            potential_sg=ppg,
            yield_pct=float(item["yield"]) if item.get("yield") else None,
            maltster=str(item.get("supplier") or "") or None,
            manufacturer_brand=str(item.get("supplier") or ""),
            best_before_date=best_before,
            brewfather_id=bf_id,
            notes=str(item.get("notes") or ""),
        )

    if category == "hop":
        return InventoryItemIn(
            name=name,
            category="hop",
            quantity=round(inv_amount, 2),  # Brewfather hop inventory is in grams
            unit_kind="mass_g",
            alpha_acid_pct=float(item["alpha"]) if item.get("alpha") is not None else None,
            hop_form=str(item.get("type") or "pellet").lower(),
            crop_year=int(item["year"]) if item.get("year") else None,
            best_before_date=best_before,
            brewfather_id=bf_id,
            notes=str(item.get("notes") or ""),
        )

    if category == "yeast":
        return InventoryItemIn(
            name=name,
            category="yeast",
            quantity=round(inv_amount, 2),
            unit_kind="count",
            yeast_form=str(item.get("form") or "dry").lower(),
            yeast_lab=str(item.get("laboratory") or "") or None,
            yeast_code=str(item.get("productId") or "") or None,
            manufacturer_brand=str(item.get("laboratory") or ""),
            attenuation_pct=float(item["attenuation"]) if item.get("attenuation") is not None else None,
            ferm_temp_min_c=float(item["minTemp"]) if item.get("minTemp") is not None else None,
            ferm_temp_max_c=float(item["maxTemp"]) if item.get("maxTemp") is not None else None,
            best_before_date=best_before,
            brewfather_id=bf_id,
            notes=str(item.get("notes") or ""),
        )

    return InventoryItemIn(
        name=name,
        category="misc",
        quantity=round(inv_amount, 2),
        unit_kind="count",
        misc_type=str(item.get("type") or "other").lower(),
        misc_use=str(item.get("use") or "boil").lower(),
        best_before_date=best_before,
        brewfather_id=bf_id,
        notes=str(item.get("notes") or ""),
    )


async def fetch_brewfather_inventory_api(user_id: str, api_key: str) -> list[InventoryItemIn]:
    items: list[InventoryItemIn] = []
    endpoints = [
        ("fermentable", "inventory/fermentables"),
        ("hop", "inventory/hops"),
        ("yeast", "inventory/yeasts"),
        ("misc", "inventory/miscs"),
    ]
    async with httpx.AsyncClient(auth=(user_id, api_key), timeout=20.0) as client:
        for cat, path in endpoints:
            resp = await client.get(f"{BREWFATHER_API_BASE}/{path}", params={"complete": "true", "limit": 50})
            resp.raise_for_status()
            for row in resp.json() or []:
                items.append(parse_brewfather_inventory_item(cat, row))
    return items
