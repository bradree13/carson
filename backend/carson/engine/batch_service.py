from __future__ import annotations

import json
import sqlite3
from datetime import date
from typing import Any
from urllib.parse import quote_plus

from carson.db import new_id, utc_now
from carson.engine.brewing import calculate_abv, calculate_water_and_mash
from carson.engine.units import compute_shortage, normalize_ingredient_name, stock_tolerance
from carson.routers.settings import apply_water_equations_to_equipment, load_water_equations_settings
from carson.schemas import (
    BatchDetailOut,
    BatchIngredientOut,
    BatchSummaryOut,
    BrewDayDryHop,
    BrewDayFermStep,
    BrewDayMashStep,
    BrewDayPlan,
    BrewDayTimelineItem,
    BrewDayYeastPitch,
    FermentationReadingOut,
    IngredientCategory,
    RecipeSpec,
    ScheduleIngredientContribution,
    ScheduleIngredientImpact,
    UnitKind,
)

CATEGORY_ORDER = {"fermentable": 0, "hop": 1, "yeast": 2, "misc": 3}


def resolve_local_date(local_date: str | None) -> str:
    if local_date and len(local_date) == 10:
        try:
            date.fromisoformat(local_date)
            return local_date
        except ValueError:
            pass
    return date.today().isoformat()


def get_equipment_profile_dict(conn: sqlite3.Connection, equipment_profile_id: str | None = None) -> dict[str, Any]:
    row = None
    if equipment_profile_id:
        row = conn.execute("SELECT * FROM equipment_profiles WHERE id = ?", (equipment_profile_id,)).fetchone()
    if row is None:
        row = conn.execute("SELECT * FROM equipment_profiles ORDER BY is_default DESC, name ASC LIMIT 1").fetchone()
    if row is None:
        raise ValueError("No equipment profile found in database.")
    return dict(row)


def build_fallback_search_url(vendors: list[dict[str, Any]], ingredient_name: str, vendor_id: str | None = None) -> str:
    target = None
    if vendor_id:
        for v in vendors:
            if v["id"] == vendor_id and v.get("search_url_template"):
                target = v
                break
    if target is None:
        for v in vendors:
            if v.get("search_url_template"):
                target = v
                break
    if target is None:
        return f"https://www.morebeer.com/search?search={quote_plus(ingredient_name)}"
    tmpl = str(target.get("search_url_template") or "")
    if "{query}" in tmpl:
        return tmpl.replace("{query}", quote_plus(ingredient_name))
    return tmpl or str(target.get("website_url") or "")


def _iter_spec_ingredients(spec: RecipeSpec) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    for f in spec.fermentables:
        items.append(
            {
                "category": "fermentable",
                "name": f.name,
                "quantity": float(f.amount_g or 0.0),
                "unit_kind": "mass_g",
                "inventory_item_id": f.inventory_item_id,
                "color_lovibond": f.color_lovibond,
                "alpha_acid_pct": None,
                "stage": "boil" if f.add_after_boil else "mash",
                "addition_time_min": None,
                "addition_temp_c": None,
            }
        )
    for h in spec.hops:
        items.append(
            {
                "category": "hop",
                "name": h.name,
                "quantity": float(h.amount_g or 0.0),
                "unit_kind": "mass_g",
                "inventory_item_id": h.inventory_item_id,
                "color_lovibond": None,
                "alpha_acid_pct": h.alpha_acid_pct,
                "stage": h.use or "boil",
                "addition_time_min": h.time_min,
                "addition_temp_c": h.temp_c,
            }
        )
    for y in spec.yeasts:
        items.append(
            {
                "category": "yeast",
                "name": y.name,
                "quantity": float(y.amount_count or 1.0),
                "unit_kind": "count",
                "inventory_item_id": y.inventory_item_id,
                "color_lovibond": None,
                "alpha_acid_pct": None,
                "stage": "pitch",
                "addition_time_min": None,
                "addition_temp_c": y.min_temp_c,
            }
        )
    for m in spec.miscs:
        unit_kind: UnitKind = m.unit_kind if m.unit_kind in ("mass_g", "volume_ml", "count") else "mass_g"
        items.append(
            {
                "category": "misc",
                "name": m.name,
                "quantity": float(m.amount or 0.0),
                "unit_kind": unit_kind,
                "inventory_item_id": m.inventory_item_id,
                "color_lovibond": None,
                "alpha_acid_pct": None,
                "stage": m.use or "boil",
                "addition_time_min": m.time_min,
                "addition_temp_c": None,
            }
        )
    return items


def _load_inventory_lookup(
    conn: sqlite3.Connection,
) -> tuple[dict[str, dict[str, Any]], dict[tuple[str, str], dict[str, Any]], list[dict[str, Any]]]:
    inv_rows = [dict(r) for r in conn.execute("SELECT * FROM inventory_items").fetchall()]
    alias_rows = conn.execute(
        "SELECT alias_normalized, category, inventory_item_id FROM ingredient_aliases"
    ).fetchall()
    vendors = [dict(r) for r in conn.execute("SELECT * FROM vendors ORDER BY priority_rank ASC, name ASC").fetchall()]

    by_id: dict[str, dict[str, Any]] = {r["id"]: r for r in inv_rows}
    by_cat_norm: dict[tuple[str, str], dict[str, Any]] = {}
    for r in inv_rows:
        key = (str(r["category"]), str(r["normalized_name"]))
        prev = by_cat_norm.get(key)
        if prev is None or float(r["quantity"] or 0.0) > float(prev["quantity"] or 0.0):
            by_cat_norm[key] = r
    for a in alias_rows:
        inv_r = by_id.get(str(a["inventory_item_id"]))
        if inv_r is not None:
            by_cat_norm.setdefault((str(a["category"]), str(a["alias_normalized"])), inv_r)

    return by_id, by_cat_norm, vendors


def resolve_inventory_row(
    item: dict[str, Any],
    by_id: dict[str, dict[str, Any]],
    by_cat_norm: dict[tuple[str, str], dict[str, Any]],
) -> dict[str, Any] | None:
    inv_id = item.get("inventory_item_id")
    if inv_id and inv_id in by_id:
        return by_id[inv_id]
    return by_cat_norm.get((str(item["category"]), normalize_ingredient_name(str(item["name"]))))


def find_original_spec_ingredient(
    brewing_spec_json: str,
    category: str,
    recipe_ingredient_name: str,
    stage: str = "",
    addition_time_min: float | None = None,
) -> dict[str, Any] | None:
    """Locate the original ingredient entry from a batch's frozen brewing_spec_json."""
    try:
        spec = RecipeSpec(**json.loads(brewing_spec_json))
    except Exception:
        return None
    target_norm = normalize_ingredient_name(recipe_ingredient_name)
    candidates = [
        item
        for item in _iter_spec_ingredients(spec)
        if item["category"] == category and normalize_ingredient_name(str(item["name"])) == target_norm
    ]
    if not candidates:
        return None
    for item in candidates:
        same_stage = (item.get("stage") or "") == (stage or "")
        same_time = item.get("addition_time_min") == addition_time_min
        if same_stage and same_time:
            return item
    return candidates[0]


def build_brew_day_plan(
    conn: sqlite3.Connection,
    spec: RecipeSpec,
    equipment: dict[str, Any],
    batch_size_ml_override: float | None = None,
) -> BrewDayPlan:
    water_eq, is_custom = load_water_equations_settings(conn)
    eq_for_calc = apply_water_equations_to_equipment(equipment, water_eq, is_custom)
    if batch_size_ml_override and batch_size_ml_override > 0:
        eq_for_calc["batch_size_ml"] = batch_size_ml_override

    spec_dict = spec.model_dump()
    water = calculate_water_and_mash(
        spec_dict,
        eq_for_calc,
        grain_temp_c=water_eq.grain_temp_c,
        strike_temp_constant=water_eq.strike_temp_constant,
    )

    boil_time_min = int(spec.boil_time_min or eq_for_calc.get("boil_time_min") or 60)

    # Mash steps
    mash_steps: list[BrewDayMashStep] = []
    has_mash_out = False
    for ms in spec.mash_steps:
        is_mo = ("mash out" in (ms.name or "").lower()) or (float(ms.target_temp_c) >= 74.5)
        if is_mo:
            has_mash_out = True
        mash_steps.append(
            BrewDayMashStep(
                name=ms.name or "Saccharification",
                target_temp_c=round(float(ms.target_temp_c), 2),
                duration_min=float(ms.duration_min),
                is_mash_out=is_mo,
            )
        )
    if not mash_steps:
        mash_steps.append(
            BrewDayMashStep(name="Saccharification", target_temp_c=66.67, duration_min=60.0, is_mash_out=False)
        )
    if not has_mash_out:
        mash_steps.append(
            BrewDayMashStep(
                name="Mash Out",
                target_temp_c=round(float(eq_for_calc.get("default_mash_out_temp_c") or 75.56), 2),
                duration_min=10.0,
                is_mash_out=True,
            )
        )

    # Ordered boil timeline: First Wort -> Boil descending -> Flameout -> Hopstand/Whirlpool
    def _stage_rank(stage: str) -> int:
        s = stage.lower()
        if s == "first_wort":
            return 0
        if s == "boil":
            return 1
        if s in ("flameout", "aroma"):
            return 2
        if s in ("hopstand", "whirlpool"):
            return 3
        return 4

    timeline: list[BrewDayTimelineItem] = []
    dry_hops: list[BrewDayDryHop] = []

    for h in spec.hops:
        use = (h.use or "boil").lower()
        if use == "dry_hop":
            dry_hops.append(
                BrewDayDryHop(
                    name=h.name,
                    amount_g=round(float(h.amount_g), 2),
                    day_offset=float(h.dry_hop_day) if h.dry_hop_day is not None else h.time_min,
                    alpha_acid_pct=h.alpha_acid_pct,
                )
            )
            continue
        offset = float(h.time_min or 0.0)
        if use == "first_wort":
            offset = float(boil_time_min)
        elif use in ("flameout", "aroma"):
            offset = 0.0
        notes = f"{h.form.title()} hop"
        if use in ("hopstand", "whirlpool") and h.time_min:
            notes = f"{int(h.time_min)} min hopstand"
        timeline.append(
            BrewDayTimelineItem(
                offset_from_end_min=offset,
                stage=use,
                ingredient_name=h.name,
                amount=round(float(h.amount_g), 2),
                unit_kind="mass_g",
                category="hop",
                alpha_acid_pct=h.alpha_acid_pct,
                temp_c=h.temp_c,
                notes=notes,
            )
        )

    for m in spec.miscs:
        use = (m.use or "boil").lower()
        if use in ("boil", "flameout", "whirlpool", "hopstand", "mash", "sparge"):
            unit_kind: UnitKind = m.unit_kind if m.unit_kind in ("mass_g", "volume_ml", "count") else "mass_g"
            timeline.append(
                BrewDayTimelineItem(
                    offset_from_end_min=float(m.time_min or 0.0),
                    stage=use,
                    ingredient_name=m.name,
                    amount=round(float(m.amount), 2),
                    unit_kind=unit_kind,
                    category="misc",
                    notes=m.type or "",
                )
            )

    timeline.sort(key=lambda t: (_stage_rank(t.stage), -t.offset_from_end_min, t.ingredient_name.lower()))

    yeast_pitch = [
        BrewDayYeastPitch(
            name=y.name,
            amount_count=float(y.amount_count or 1.0),
            lab=y.lab or "",
            product_id=y.code or "",
            form=y.form or "dry",
        )
        for y in spec.yeasts
    ]

    ferm_schedule = [
        BrewDayFermStep(
            name=fs.name or "Primary",
            target_temp_c=round(float(fs.target_temp_c), 2),
            duration_days=float(fs.duration_days),
        )
        for fs in spec.fermentation_steps
    ]
    if not ferm_schedule:
        default_temp = 19.44  # ~67 F
        if spec.yeasts and spec.yeasts[0].min_temp_c and spec.yeasts[0].max_temp_c:
            default_temp = round((spec.yeasts[0].min_temp_c + spec.yeasts[0].max_temp_c) / 2.0, 2)
        ferm_schedule.append(BrewDayFermStep(name="Primary", target_temp_c=default_temp, duration_days=14.0))

    pitch_temp_c = ferm_schedule[0].target_temp_c

    return BrewDayPlan(
        total_grain_mass_g=water.total_grain_mass_g,
        strike_water_ml=water.strike_water_ml,
        strike_water_temp_c=water.strike_water_temp_c,
        sparge_water_ml=water.sparge_water_ml,
        sparge_water_temp_c=water.sparge_water_temp_c,
        total_water_ml=water.total_water_ml,
        pre_boil_volume_ml=water.pre_boil_volume_ml,
        pre_boil_gravity_sg=water.pre_boil_gravity_sg,
        post_boil_volume_ml=water.post_boil_volume_ml,
        fermenter_volume_ml=water.fermenter_volume_ml,
        boil_time_min=boil_time_min,
        no_sparge=bool(eq_for_calc.get("no_sparge") or False),
        mash_steps=mash_steps,
        boil_timeline=timeline,
        pitch_temp_c=pitch_temp_c,
        yeast_pitch=yeast_pitch,
        fermentation_schedule=ferm_schedule,
        dry_hop_additions=dry_hops,
    )


def compute_schedule_ingredient_impacts(
    conn: sqlite3.Connection,
    ordered_entries: list[dict[str, Any]],
) -> list[ScheduleIngredientImpact]:
    """
    Pure server-side multi-batch aggregated ingredient rollup & order-aware shortage detector.
    Each entry dict must include:
      entry_key, recipe_id, recipe_name, scheduled_brew_date, schedule_order, spec (RecipeSpec)
    """
    by_id, by_cat_norm, vendors = _load_inventory_lookup(conn)
    vendor_by_id = {v["id"]: v for v in vendors}

    buckets: dict[str, dict[str, Any]] = {}

    for entry in ordered_entries:
        spec: RecipeSpec = entry["spec"]
        # First aggregate identical ingredients within the same batch so per-batch contribution is 1 row per batch
        per_batch: dict[str, dict[str, Any]] = {}
        for ing in _iter_spec_ingredients(spec):
            qty = float(ing["quantity"] or 0.0)
            if qty <= 0:
                continue
            inv_row = resolve_inventory_row(ing, by_id, by_cat_norm)
            unit_kind: UnitKind = ing["unit_kind"]
            cat: IngredientCategory = ing["category"]
            if inv_row is not None:
                inv_unit = str(inv_row["unit_kind"])
                key = f"inv:{inv_row['id']}:{inv_unit}"
                display_name = str(inv_row["name"])
                unit_kind = inv_unit  # type: ignore[assignment]
            else:
                norm = normalize_ingredient_name(str(ing["name"]))
                key = f"unmatched:{cat}:{norm}:{unit_kind}"
                display_name = str(ing["name"])

            if key not in per_batch:
                per_batch[key] = {
                    "key": key,
                    "inv_row": inv_row,
                    "category": cat,
                    "ingredient_name": display_name,
                    "unit_kind": unit_kind,
                    "required": 0.0,
                    "color_lovibond": ing.get("color_lovibond"),
                    "alpha_acid_pct": ing.get("alpha_acid_pct"),
                }
            per_batch[key]["required"] += qty

        for key, item in per_batch.items():
            inv_row = item["inv_row"]
            if key not in buckets:
                on_hand = float(inv_row["quantity"] or 0.0) if inv_row is not None else 0.0
                vendor_id = inv_row["vendor_id"] if inv_row is not None else None
                supplier_name = (inv_row["supplier_name"] or "").strip() if inv_row is not None else ""
                if not supplier_name and vendor_id and vendor_id in vendor_by_id:
                    supplier_name = str(vendor_by_id[vendor_id]["name"])
                if not supplier_name:
                    supplier_name = "Unassigned Vendor"
                supplier_url = (inv_row["supplier_url"] or "").strip() if inv_row is not None else ""
                fallback_url = build_fallback_search_url(vendors, item["ingredient_name"], vendor_id=vendor_id)
                location_text = (inv_row["location_text"] or "").strip() if inv_row is not None else ""
                color_lov = inv_row["color_lovibond"] if (inv_row and inv_row["color_lovibond"] is not None) else item["color_lovibond"]
                aa_pct = inv_row["alpha_acid_pct"] if (inv_row and inv_row["alpha_acid_pct"] is not None) else item["alpha_acid_pct"]

                buckets[key] = {
                    "key": key,
                    "inventory_item_id": inv_row["id"] if inv_row is not None else None,
                    "ingredient_name": item["ingredient_name"],
                    "category": item["category"],
                    "unit_kind": item["unit_kind"],
                    "on_hand": on_hand,
                    "cumulative": 0.0,
                    "vendor_id": vendor_id,
                    "supplier_name": supplier_name,
                    "supplier_url": supplier_url,
                    "fallback_search_url": fallback_url,
                    "location_text": location_text,
                    "color_lovibond": color_lov,
                    "alpha_acid_pct": aa_pct,
                    "contributions": [],
                }

            b = buckets[key]
            b["cumulative"] += item["required"]
            raw_running = b["on_hand"] - b["cumulative"]
            run_tol = stock_tolerance(b["cumulative"], b["unit_kind"])
            causes_short = raw_running < -run_tol
            running_after = 0.0 if (not causes_short and raw_running < 0) else round(raw_running, 4)
            b["contributions"].append(
                ScheduleIngredientContribution(
                    entry_key=str(entry["entry_key"]),
                    recipe_id=entry.get("recipe_id"),
                    recipe_name=str(entry["recipe_name"]),
                    scheduled_brew_date=str(entry["scheduled_brew_date"]),
                    schedule_order=int(entry["schedule_order"]),
                    required_quantity=round(item["required"], 2),
                    running_balance_after=round(running_after, 2),
                    causes_shortage=causes_short,
                )
            )

    impacts: list[ScheduleIngredientImpact] = []
    for b in buckets.values():
        raw_shortage = compute_shortage(b["on_hand"], b["cumulative"], b["unit_kind"])
        total_req = round(b["cumulative"], 2)
        on_hand = round(b["on_hand"], 2)
        has_shortage = raw_shortage > 0.0
        shortage = round(raw_shortage, 2)
        raw_net = b["on_hand"] - b["cumulative"]
        net_rem = 0.0 if (not has_shortage and raw_net < 0) else round(raw_net, 2)
        impacts.append(
            ScheduleIngredientImpact(
                key=b["key"],
                inventory_item_id=b["inventory_item_id"],
                ingredient_name=b["ingredient_name"],
                category=b["category"],
                unit_kind=b["unit_kind"],
                total_required=total_req,
                on_hand_quantity=on_hand,
                net_remaining=net_rem,
                shortage_quantity=shortage,
                has_shortage=has_shortage,
                vendor_id=b["vendor_id"],
                supplier_name=b["supplier_name"],
                supplier_url=b["supplier_url"],
                fallback_search_url=b["fallback_search_url"],
                location_text=b["location_text"],
                color_lovibond=b["color_lovibond"],
                alpha_acid_pct=b["alpha_acid_pct"],
                contributions=b["contributions"],
            )
        )

    # Sort shortages first, then category order, then ingredient name A-Z
    impacts.sort(
        key=lambda x: (
            0 if x.has_shortage else 1,
            CATEGORY_ORDER.get(x.category, 99),
            x.ingredient_name.lower(),
        )
    )
    return impacts


def snapshot_batch_from_recipe(
    conn: sqlite3.Connection,
    recipe_row: sqlite3.Row,
    equipment_profile_id: str | None = None,
    scheduled_brew_date: str | None = None,
    schedule_order: int = 0,
    name_override: str | None = None,
) -> str:
    """Create a snapshotted batch + batch_ingredients rows inside the active DB transaction."""
    eq = get_equipment_profile_dict(conn, equipment_profile_id or recipe_row["equipment_profile_id"])
    spec = RecipeSpec(**json.loads(recipe_row["recipe_spec_json"]))
    plan = build_brew_day_plan(conn, spec, eq, batch_size_ml_override=float(recipe_row["batch_size_ml"]))

    next_num_row = conn.execute("SELECT COALESCE(MAX(batch_number), 0) + 1 AS next_num FROM batches").fetchone()
    batch_number = int(next_num_row["next_num"])
    batch_id = new_id()
    now = utc_now()
    batch_name = (name_override or recipe_row["name"]).strip()
    target_ferm_temp_c = plan.fermentation_schedule[0].target_temp_c if plan.fermentation_schedule else 19.44

    by_id, by_cat_norm, _ = _load_inventory_lookup(conn)
    ingredients_data = _iter_spec_ingredients(spec)
    all_matched_in_stock = True
    prepared_ing_rows: list[tuple[Any, ...]] = []

    for ing in ingredients_data:
        qty = float(ing["quantity"] or 0.0)
        if qty <= 0:
            continue
        inv_row = resolve_inventory_row(ing, by_id, by_cat_norm)
        if inv_row is not None:
            on_hand = float(inv_row["quantity"] or 0.0)
            shortage = compute_shortage(on_hand, qty, ing["unit_kind"])
            alloc_status = "matched" if shortage <= 0.0 else "shortage"
            if alloc_status != "matched":
                all_matched_in_stock = False
            inv_item_id = inv_row["id"]
            loc_snap = str(inv_row["location_text"] or "")
            color_lov = ing["color_lovibond"] if ing["color_lovibond"] is not None else inv_row["color_lovibond"]
            aa_pct = ing["alpha_acid_pct"] if ing["alpha_acid_pct"] is not None else inv_row["alpha_acid_pct"]
        else:
            all_matched_in_stock = False
            shortage = qty
            alloc_status = "unmatched"
            inv_item_id = None
            loc_snap = ""
            color_lov = ing["color_lovibond"]
            aa_pct = ing["alpha_acid_pct"]

        prepared_ing_rows.append(
            (
                new_id(),
                batch_id,
                ing["category"],
                ing["name"],
                round(qty, 4),
                ing["unit_kind"],
                inv_item_id,
                alloc_status,
                round(shortage, 4),
                color_lov,
                aa_pct,
                ing["stage"],
                ing["addition_time_min"],
                ing["addition_temp_c"],
                loc_snap,
                0,
                None,
                None,
            )
        )

    initial_status = "ready_to_prep" if (prepared_ing_rows and all_matched_in_stock) else "scheduled"

    conn.execute(
        """
        INSERT INTO batches (
            id, batch_number, name, recipe_id, equipment_profile_id, status,
            scheduled_brew_date, schedule_order,
            brewing_spec_json, brew_day_plan_json,
            target_og, target_fg, target_ibu, target_color_srm, target_abv_pct,
            target_ferm_temp_c, carbonation_vol_co2,
            created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            batch_id,
            batch_number,
            batch_name,
            recipe_row["id"],
            eq["id"],
            initial_status,
            scheduled_brew_date,
            schedule_order,
            json.dumps(spec.model_dump()),
            json.dumps(plan.model_dump()),
            recipe_row["og"],
            recipe_row["fg"],
            recipe_row["ibu"],
            recipe_row["color_srm"],
            recipe_row["abv_pct"],
            target_ferm_temp_c,
            spec.carbonation_vol_co2,
            now,
            now,
        ),
    )

    if prepared_ing_rows:
        conn.executemany(
            """
            INSERT INTO batch_ingredients (
                id, batch_id, category, recipe_ingredient_name, required_quantity, unit_kind,
                inventory_item_id, allocation_status, shortage_quantity,
                color_lovibond, alpha_acid_pct, stage, addition_time_min, addition_temp_c,
                location_snapshot, pulled, actual_pulled_quantity, pulled_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            prepared_ing_rows,
        )

    return batch_id


def sync_batch_readiness_for_schedule(conn: sqlite3.Connection, today_local: str | None = None) -> None:
    """Re-evaluate allocation status & scheduled <-> ready_to_prep status for pre-brew batches."""
    cutoff = resolve_local_date(today_local)
    by_id, by_cat_norm, _ = _load_inventory_lookup(conn)
    now = utc_now()

    batches = conn.execute(
        """
        SELECT id, status
        FROM batches
        WHERE status IN ('scheduled', 'ready_to_prep')
          AND inventory_deducted_at IS NULL
          AND (scheduled_brew_date IS NULL OR scheduled_brew_date >= ?)
        ORDER BY schedule_order ASC, scheduled_brew_date ASC, created_at ASC
        """,
        (cutoff,),
    ).fetchall()

    # Track running available stock across the queue in schedule_order
    remaining: dict[str, float] = {inv_id: float(r["quantity"] or 0.0) for inv_id, r in by_id.items()}

    for b in batches:
        ings = conn.execute(
            "SELECT * FROM batch_ingredients WHERE batch_id = ?", (b["id"],)
        ).fetchall()
        all_ok = True
        for ing in ings:
            is_substituted = ing["allocation_status"] == "substituted"
            if is_substituted:
                inv_row = by_id.get(ing["inventory_item_id"]) if ing["inventory_item_id"] else None
            else:
                inv_row = resolve_inventory_row(
                    {
                        "inventory_item_id": ing["inventory_item_id"],
                        "category": ing["category"],
                        "name": ing["recipe_ingredient_name"],
                    },
                    by_id,
                    by_cat_norm,
                )
            req = float(
                ing["actual_pulled_quantity"]
                if ing["actual_pulled_quantity"] is not None
                else (ing["required_quantity"] or 0.0)
            )
            if inv_row is not None:
                avail = remaining.get(inv_row["id"], 0.0)
                shortage = compute_shortage(avail, req, ing["unit_kind"])
                remaining[inv_row["id"]] = 0.0 if (shortage <= 0.0 and avail - req < 0) else (avail - req)
                if shortage > 0.0:
                    all_ok = False
                alloc_status = "substituted" if is_substituted else ("matched" if shortage <= 0.0 else "shortage")
                conn.execute(
                    """
                    UPDATE batch_ingredients
                    SET inventory_item_id = ?, allocation_status = ?, shortage_quantity = ?,
                        location_snapshot = CASE WHEN ? != '' THEN ? ELSE location_snapshot END
                    WHERE id = ?
                    """,
                    (
                        inv_row["id"],
                        alloc_status,
                        round(shortage, 4),
                        str(inv_row["location_text"] or ""),
                        str(inv_row["location_text"] or ""),
                        ing["id"],
                    ),
                )
            else:
                all_ok = False
                conn.execute(
                    "UPDATE batch_ingredients SET allocation_status = 'unmatched', shortage_quantity = ? WHERE id = ?",
                    (round(req, 4), ing["id"]),
                )

        new_status = "ready_to_prep" if (ings and all_ok) else "scheduled"
        if new_status != b["status"]:
            conn.execute("UPDATE batches SET status = ?, updated_at = ? WHERE id = ?", (new_status, now, b["id"]))


def _compute_apparent_attenuation(og: float | None, gravity: float | None) -> float | None:
    if og is None or gravity is None or og <= 1.0:
        return None
    att = ((og - gravity) / (og - 1.0)) * 100.0
    return round(max(0.0, min(120.0, att)), 1)


def load_batch_summary(conn: sqlite3.Connection, row: sqlite3.Row) -> BatchSummaryOut:
    d = dict(row)
    recipe_style = ""
    if d.get("recipe_id"):
        r = conn.execute("SELECT style_name FROM recipes WHERE id = ?", (d["recipe_id"],)).fetchone()
        if r:
            recipe_style = str(r["style_name"] or "")
    if not recipe_style:
        try:
            spec_raw = json.loads(d.get("brewing_spec_json") or "{}")
            bjcp = spec_raw.get("bjcp_style") or {}
            recipe_style = str(bjcp.get("name") or "")
        except Exception:
            recipe_style = ""

    eq_name = ""
    eq_row = conn.execute(
        "SELECT name FROM equipment_profiles WHERE id = ?", (d["equipment_profile_id"],)
    ).fetchone()
    if eq_row:
        eq_name = str(eq_row["name"])

    counts_row = conn.execute(
        """
        SELECT COUNT(*) AS total,
               SUM(CASE WHEN pulled = 1 THEN 1 ELSE 0 END) AS pulled_cnt
        FROM batch_ingredients
        WHERE batch_id = ?
        """,
        (d["id"],),
    ).fetchone()

    return BatchSummaryOut(
        id=d["id"],
        batch_number=int(d["batch_number"]),
        name=d["name"],
        style_name=recipe_style,
        recipe_id=d["recipe_id"],
        equipment_profile_id=d["equipment_profile_id"],
        equipment_profile_name=eq_name,
        status=d["status"],
        scheduled_brew_date=d["scheduled_brew_date"],
        schedule_order=int(d.get("schedule_order") or 0),
        prepped_at=d["prepped_at"],
        inventory_deducted_at=d["inventory_deducted_at"],
        brewed_at=d["brewed_at"],
        target_og=d["target_og"],
        target_fg=d["target_fg"],
        target_ibu=d["target_ibu"],
        target_color_srm=d["target_color_srm"],
        target_abv_pct=d["target_abv_pct"],
        actual_preboil_sg=d["actual_preboil_sg"],
        actual_preboil_vol_ml=d["actual_preboil_vol_ml"],
        actual_og=d["actual_og"],
        actual_fermenter_vol_ml=d["actual_fermenter_vol_ml"],
        actual_mash_temp_c=d["actual_mash_temp_c"],
        actual_mash_ph=d["actual_mash_ph"],
        fermenter_vessel_id=d["fermenter_vessel_id"],
        fermenter_code_snapshot=d["fermenter_code_snapshot"],
        fermentation_started_at=d["fermentation_started_at"],
        fermentation_ended_at=d["fermentation_ended_at"],
        target_ferm_temp_c=d["target_ferm_temp_c"],
        keg_vessel_id=d["keg_vessel_id"],
        keg_code_snapshot=d["keg_code_snapshot"],
        kegged_at=d["kegged_at"],
        actual_fg=d["actual_fg"],
        actual_abv_pct=d["actual_abv_pct"],
        carbonation_vol_co2=d["carbonation_vol_co2"],
        kicked_at=d["kicked_at"],
        brew_day_notes=d["brew_day_notes"] or "",
        tasting_notes=d["tasting_notes"] or "",
        pulled_count=int(counts_row["pulled_cnt"] or 0),
        total_ingredients=int(counts_row["total"] or 0),
        created_at=d["created_at"],
        updated_at=d["updated_at"],
    )


def load_batch_detail(
    conn: sqlite3.Connection,
    batch_id: str,
    warnings: list[str] | None = None,
) -> BatchDetailOut | None:
    row = conn.execute("SELECT * FROM batches WHERE id = ?", (batch_id,)).fetchone()
    if row is None:
        return None
    summary = load_batch_summary(conn, row)
    spec = RecipeSpec(**json.loads(row["brewing_spec_json"]))
    plan = BrewDayPlan(**json.loads(row["brew_day_plan_json"]))

    ing_rows = conn.execute(
        """
        SELECT bi.*,
               i.name AS inv_name,
               i.quantity AS inv_quantity,
               i.location_text AS inv_location,
               i.supplier_name AS inv_supplier_name,
               i.supplier_url AS inv_supplier_url,
               sl.sort_order AS loc_sort_order
        FROM batch_ingredients bi
        LEFT JOIN inventory_items i ON i.id = bi.inventory_item_id
        LEFT JOIN storage_locations sl ON sl.id = i.location_id
        WHERE bi.batch_id = ?
        """,
        (batch_id,),
    ).fetchall()

    ingredients: list[BatchIngredientOut] = []
    for ir in ing_rows:
        loc = (ir["inv_location"] or ir["location_snapshot"] or "").strip()
        ingredients.append(
            BatchIngredientOut(
                id=ir["id"],
                batch_id=ir["batch_id"],
                category=ir["category"],
                recipe_ingredient_name=ir["recipe_ingredient_name"],
                required_quantity=round(float(ir["required_quantity"]), 2),
                unit_kind=ir["unit_kind"],
                inventory_item_id=ir["inventory_item_id"],
                inventory_item_name=ir["inv_name"],
                inventory_on_hand=round(float(ir["inv_quantity"]), 2) if ir["inv_quantity"] is not None else None,
                supplier_name=str(ir["inv_supplier_name"] or ""),
                supplier_url=str(ir["inv_supplier_url"] or ""),
                allocation_status=ir["allocation_status"],
                shortage_quantity=round(float(ir["shortage_quantity"] or 0.0), 2),
                color_lovibond=ir["color_lovibond"],
                alpha_acid_pct=ir["alpha_acid_pct"],
                stage=ir["stage"] or "",
                addition_time_min=ir["addition_time_min"],
                addition_temp_c=ir["addition_temp_c"],
                location_snapshot=loc,
                pulled=bool(ir["pulled"]),
                actual_pulled_quantity=(
                    round(float(ir["actual_pulled_quantity"]), 2)
                    if ir["actual_pulled_quantity"] is not None
                    else None
                ),
                pulled_at=ir["pulled_at"],
            )
        )

    # Sort Pull Sheet by Storage Location (non-empty locations first alphabetically, then unassigned), then category, then name
    ingredients.sort(
        key=lambda x: (
            0 if x.location_snapshot else 1,
            x.location_snapshot.lower(),
            CATEGORY_ORDER.get(x.category, 99),
            (
                x.inventory_item_name
                if x.allocation_status == "substituted" and x.inventory_item_name
                else x.recipe_ingredient_name
            ).lower(),
        )
    )

    ref_og = summary.actual_og or summary.target_og
    reading_rows = conn.execute(
        "SELECT * FROM fermentation_readings WHERE batch_id = ? ORDER BY recorded_at ASC",
        (batch_id,),
    ).fetchall()
    readings: list[FermentationReadingOut] = []
    for rr in reading_rows:
        g = rr["gravity_sg"]
        readings.append(
            FermentationReadingOut(
                id=rr["id"],
                batch_id=rr["batch_id"],
                recorded_at=rr["recorded_at"],
                gravity_sg=g,
                temperature_c=rr["temperature_c"],
                source=rr["source"],
                notes=rr["notes"] or "",
                apparent_attenuation_pct=_compute_apparent_attenuation(ref_og, g),
                abv_pct=calculate_abv(ref_og, g) if (ref_og and g) else None,
            )
        )

    return BatchDetailOut(
        **summary.model_dump(),
        brewing_spec=spec,
        brew_day_plan=plan,
        ingredients=ingredients,
        readings=readings,
        warnings=warnings or [],
    )
