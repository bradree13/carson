from __future__ import annotations

import json
import sqlite3
from typing import Any

from fastapi import APIRouter, HTTPException, Query

from carson.db import get_db, new_id, utc_now
from carson.engine.brewing import (
    calculate_recipe_summary,
    calculate_water_and_mash,
    scale_recipe_spec,
)
from carson.engine.units import has_sufficient_stock, normalize_ingredient_name
from carson.routers.settings import apply_water_equations_to_equipment, load_water_equations_settings
from carson.schemas import (
    IngredientInventoryMeta,
    RecipeCalculateRequest,
    RecipeCalculationResult,
    RecipeIn,
    RecipeOut,
    RecipeScaleRequest,
    RecipeSpec,
    StockReadiness,
)

router = APIRouter(prefix="/api/v1/recipes", tags=["recipes"])


def _compute_stock_readiness(conn: sqlite3.Connection, spec: RecipeSpec) -> StockReadiness:
    inv_rows = conn.execute("SELECT id, normalized_name, category, quantity, unit_kind FROM inventory_items").fetchall()
    alias_rows = conn.execute(
        """
        SELECT a.alias_normalized, a.category, i.quantity, i.unit_kind
        FROM ingredient_aliases a
        JOIN inventory_items i ON i.id = a.inventory_item_id
        """
    ).fetchall()

    stock_by_id: dict[str, float] = {r["id"]: float(r["quantity"] or 0.0) for r in inv_rows}
    unit_by_id: dict[str, str] = {r["id"]: str(r["unit_kind"] or "") for r in inv_rows}
    stock: dict[tuple[str, str], float] = {}
    unit_by_key: dict[tuple[str, str], str] = {}
    for r in inv_rows:
        key = (r["category"], r["normalized_name"])
        stock[key] = stock.get(key, 0.0) + float(r["quantity"] or 0.0)
        unit_by_key.setdefault(key, str(r["unit_kind"] or ""))
    for r in alias_rows:
        key = (r["category"], r["alias_normalized"])
        stock[key] = stock.get(key, 0.0) + float(r["quantity"] or 0.0)
        unit_by_key.setdefault(key, str(r["unit_kind"] or ""))

    required: list[tuple[str, str, float, str | None, str | None]] = []
    for f in spec.fermentables:
        required.append(("fermentable", f.name, f.amount_g, f.inventory_item_id, "mass_g"))
    for h in spec.hops:
        required.append(("hop", h.name, h.amount_g, h.inventory_item_id, "mass_g"))
    for y in spec.yeasts:
        required.append(("yeast", y.name, y.amount_count, y.inventory_item_id, "count"))
    for m in spec.miscs:
        required.append(("misc", m.name, m.amount, m.inventory_item_id, None))

    if not required:
        return StockReadiness(status="empty", matched_count=0, total_count=0, missing_items=[])

    matched = 0
    missing: list[str] = []
    for cat, name, amt, inv_id, default_unit in required:
        if inv_id and inv_id in stock_by_id:
            avail = stock_by_id[inv_id]
            unit_kind = unit_by_id.get(inv_id) or default_unit
        else:
            norm_key = (cat, normalize_ingredient_name(name))
            avail = stock.get(norm_key, 0.0)
            unit_kind = unit_by_key.get(norm_key) or default_unit
        if has_sufficient_stock(avail, amt, unit_kind):
            matched += 1
        else:
            missing.append(name)

    if matched == len(required):
        status = "in_stock"
    elif matched > 0:
        status = "partial"
    else:
        status = "missing"
    return StockReadiness(status=status, matched_count=matched, total_count=len(required), missing_items=missing)


def _resolve_ingredient_links(
    conn: sqlite3.Connection,
    spec: RecipeSpec,
) -> dict[str, IngredientInventoryMeta]:
    inv_rows = conn.execute(
        """
        SELECT id, normalized_name, category, supplier_name, supplier_url, location_text, quantity, unit_kind
        FROM inventory_items
        """
    ).fetchall()
    alias_rows = conn.execute(
        """
        SELECT a.alias_normalized, a.category, a.inventory_item_id
        FROM ingredient_aliases a
        """
    ).fetchall()

    by_id: dict[str, sqlite3.Row] = {str(r["id"]): r for r in inv_rows}
    by_cat_norm: dict[tuple[str, str], sqlite3.Row] = {}
    for r in inv_rows:
        key = (str(r["category"]), str(r["normalized_name"]))
        # Prefer an item with a location or higher quantity if multiple share normalized name
        prev = by_cat_norm.get(key)
        if prev is None or (float(r["quantity"] or 0.0) > float(prev["quantity"] or 0.0)):
            by_cat_norm[key] = r
    for a in alias_rows:
        inv_r = by_id.get(str(a["inventory_item_id"]))
        if inv_r is not None:
            by_cat_norm.setdefault((str(a["category"]), str(a["alias_normalized"])), inv_r)

    links: dict[str, IngredientInventoryMeta] = {}
    groups: list[tuple[str, list[Any]]] = [
        ("fermentable", list(spec.fermentables)),
        ("hop", list(spec.hops)),
        ("yeast", list(spec.yeasts)),
        ("misc", list(spec.miscs)),
    ]
    for cat, items in groups:
        for idx, item in enumerate(items):
            inv_row = None
            if item.inventory_item_id:
                inv_row = by_id.get(item.inventory_item_id)
            if inv_row is None:
                inv_row = by_cat_norm.get((cat, normalize_ingredient_name(item.name)))
            if inv_row is not None:
                links[f"{cat}:{idx}"] = IngredientInventoryMeta(
                    inventory_item_id=str(inv_row["id"]),
                    supplier_name=str(inv_row["supplier_name"] or ""),
                    supplier_url=str(inv_row["supplier_url"] or ""),
                    location_text=str(inv_row["location_text"] or ""),
                    quantity=float(inv_row["quantity"] or 0.0),
                    unit_kind=inv_row["unit_kind"],
                )
    return links


def _row_to_recipe_out(conn: sqlite3.Connection, row: sqlite3.Row) -> RecipeOut:
    d = dict(row)
    spec = RecipeSpec(**json.loads(d.pop("recipe_spec_json")))
    tags = json.loads(d.pop("tags_json", "[]") or "[]")
    readiness = _compute_stock_readiness(conn, spec)
    links = _resolve_ingredient_links(conn, spec)
    return RecipeOut(
        **d,
        recipe_spec=spec,
        tags=tags,
        stock_readiness=readiness,
        ingredient_links=links,
    )


def _get_equipment_dict(conn: sqlite3.Connection, equipment_profile_id: str | None) -> dict[str, Any]:
    row = None
    if equipment_profile_id:
        row = conn.execute("SELECT * FROM equipment_profiles WHERE id = ?", (equipment_profile_id,)).fetchone()
    if not row:
        row = conn.execute("SELECT * FROM equipment_profiles ORDER BY is_default DESC LIMIT 1").fetchone()
    return dict(row) if row else {
        "batch_size_ml": 18927.06,
        "boil_time_min": 60,
        "boil_off_rate_ml_hr": 3785.41,
        "trub_chiller_loss_ml": 1892.71,
        "mash_tun_deadspace_ml": 3500.0,
        "grain_absorption_ml_g": 1.0,
        "water_to_grist_ml_g": 3.13,
        "no_sparge": 0,
        "brewhouse_efficiency_pct": 77.0,
        "default_sparge_temp_c": 76.67,
    }


@router.get("", response_model=list[RecipeOut])
def list_recipes(
    q: str | None = Query(default=None),
    status: str | None = Query(default=None),
) -> list[RecipeOut]:
    clauses: list[str] = []
    params: list[Any] = []
    if q:
        like = f"%{q.lower()}%"
        clauses.append("(LOWER(name) LIKE ? OR LOWER(style_name) LIKE ? OR LOWER(author) LIKE ?)")
        params.extend([like, like, like])
    if status and status != "all":
        clauses.append("status = ?")
        params.append(status)

    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    with get_db() as conn:
        rows = conn.execute(f"SELECT * FROM recipes {where} ORDER BY LOWER(name) ASC, name ASC", params).fetchall()
        return [_row_to_recipe_out(conn, r) for r in rows]


@router.post("/calculate", response_model=RecipeCalculationResult)
def calculate_recipe(req: RecipeCalculateRequest) -> RecipeCalculationResult:
    with get_db() as conn:
        eq = _get_equipment_dict(conn, req.equipment_profile_id)
        water_eq, is_custom = load_water_equations_settings(conn)
    eq = apply_water_equations_to_equipment(eq, water_eq, is_custom)
    eq["batch_size_ml"] = req.batch_size_ml
    eq["brewhouse_efficiency_pct"] = req.efficiency_pct

    spec_dict = req.recipe_spec.model_dump()
    summary = calculate_recipe_summary(
        spec_dict,
        batch_size_ml=req.batch_size_ml,
        efficiency_pct=req.efficiency_pct,
        boil_off_rate_ml_hr=float(eq["boil_off_rate_ml_hr"]),
        trub_chiller_loss_ml=float(eq["trub_chiller_loss_ml"]),
    )
    water = calculate_water_and_mash(
        spec_dict,
        eq,
        grain_temp_c=water_eq.grain_temp_c,
        strike_temp_constant=water_eq.strike_temp_constant,
    )
    return RecipeCalculationResult(
        og=summary.og,
        fg=summary.fg,
        abv_pct=summary.abv_pct,
        ibu=summary.ibu,
        color_srm=summary.color_srm,
        bu_gu_ratio=summary.bu_gu_ratio,
        pre_boil_gravity=summary.pre_boil_gravity,
        total_fermentables_g=summary.total_fermentables_g,
        total_hops_g=summary.total_hops_g,
        strike_water_ml=water.strike_water_ml,
        strike_water_temp_c=water.strike_water_temp_c,
        sparge_water_ml=water.sparge_water_ml,
        total_water_ml=water.total_water_ml,
        pre_boil_volume_ml=water.pre_boil_volume_ml,
    )


@router.get("/{recipe_id}", response_model=RecipeOut)
def get_recipe(recipe_id: str) -> RecipeOut:
    with get_db() as conn:
        row = conn.execute("SELECT * FROM recipes WHERE id = ?", (recipe_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Recipe not found")
        return _row_to_recipe_out(conn, row)


@router.post("", response_model=RecipeOut, status_code=201)
def create_recipe(payload: RecipeIn) -> RecipeOut:
    rid = new_id()
    now = utc_now()
    spec_dict = payload.recipe_spec.model_dump()
    with get_db() as conn:
        eq = _get_equipment_dict(conn, payload.equipment_profile_id)
        summary = calculate_recipe_summary(
            spec_dict,
            batch_size_ml=payload.batch_size_ml,
            efficiency_pct=payload.efficiency_pct,
            boil_off_rate_ml_hr=float(eq["boil_off_rate_ml_hr"]),
            trub_chiller_loss_ml=float(eq["trub_chiller_loss_ml"]),
        )
        conn.execute(
            """
            INSERT INTO recipes (
                id, source_library_id, equipment_profile_id, name, author, style_name,
                recipe_type, status, batch_size_ml, boil_time_min, efficiency_pct,
                og, fg, abv_pct, ibu, color_srm, recipe_spec_json, tags_json, rating,
                notes, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                rid, payload.source_library_id, payload.equipment_profile_id or eq.get("id"),
                payload.name.strip(), payload.author, payload.style_name, payload.recipe_type,
                payload.status, payload.batch_size_ml, payload.boil_time_min, payload.efficiency_pct,
                summary.og, summary.fg, summary.abv_pct, summary.ibu, summary.color_srm,
                json.dumps(spec_dict), json.dumps(payload.tags), payload.rating,
                payload.notes, now, now,
            ),
        )
        row = conn.execute("SELECT * FROM recipes WHERE id = ?", (rid,)).fetchone()
        return _row_to_recipe_out(conn, row)


@router.put("/{recipe_id}", response_model=RecipeOut)
def update_recipe(recipe_id: str, payload: RecipeIn) -> RecipeOut:
    now = utc_now()
    spec_dict = payload.recipe_spec.model_dump()
    with get_db() as conn:
        existing = conn.execute("SELECT id FROM recipes WHERE id = ?", (recipe_id,)).fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail="Recipe not found")
        eq = _get_equipment_dict(conn, payload.equipment_profile_id)
        summary = calculate_recipe_summary(
            spec_dict,
            batch_size_ml=payload.batch_size_ml,
            efficiency_pct=payload.efficiency_pct,
            boil_off_rate_ml_hr=float(eq["boil_off_rate_ml_hr"]),
            trub_chiller_loss_ml=float(eq["trub_chiller_loss_ml"]),
        )
        conn.execute(
            """
            UPDATE recipes SET
                equipment_profile_id=?, name=?, author=?, style_name=?, recipe_type=?,
                status=?, batch_size_ml=?, boil_time_min=?, efficiency_pct=?,
                og=?, fg=?, abv_pct=?, ibu=?, color_srm=?,
                recipe_spec_json=?, tags_json=?, rating=?, notes=?, updated_at=?
            WHERE id=?
            """,
            (
                payload.equipment_profile_id, payload.name.strip(), payload.author,
                payload.style_name, payload.recipe_type, payload.status,
                payload.batch_size_ml, payload.boil_time_min, payload.efficiency_pct,
                summary.og, summary.fg, summary.abv_pct, summary.ibu, summary.color_srm,
                json.dumps(spec_dict), json.dumps(payload.tags), payload.rating,
                payload.notes, now, recipe_id,
            ),
        )
        row = conn.execute("SELECT * FROM recipes WHERE id = ?", (recipe_id,)).fetchone()
        return _row_to_recipe_out(conn, row)


@router.post("/{recipe_id}/scale", response_model=RecipeOut)
def scale_recipe(recipe_id: str, req: RecipeScaleRequest) -> RecipeOut:
    now = utc_now()
    with get_db() as conn:
        row = conn.execute("SELECT * FROM recipes WHERE id = ?", (recipe_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Recipe not found")

        spec_dict = json.loads(row["recipe_spec_json"])
        target_eff = req.target_efficiency_pct or float(row["efficiency_pct"])
        if req.equipment_profile_id:
            eq_row = conn.execute("SELECT * FROM equipment_profiles WHERE id = ?", (req.equipment_profile_id,)).fetchone()
            if eq_row and req.target_efficiency_pct is None:
                target_eff = float(eq_row["brewhouse_efficiency_pct"])

        scaled_spec = scale_recipe_spec(
            spec_dict,
            from_batch_size_ml=float(row["batch_size_ml"]),
            to_batch_size_ml=req.target_batch_size_ml,
            from_efficiency_pct=float(row["efficiency_pct"]),
            to_efficiency_pct=target_eff,
        )
        summary = calculate_recipe_summary(
            scaled_spec,
            batch_size_ml=req.target_batch_size_ml,
            efficiency_pct=target_eff,
        )
        conn.execute(
            """
            UPDATE recipes SET
                equipment_profile_id = COALESCE(?, equipment_profile_id),
                batch_size_ml=?, efficiency_pct=?,
                og=?, fg=?, abv_pct=?, ibu=?, color_srm=?,
                recipe_spec_json=?, updated_at=?
            WHERE id=?
            """,
            (
                req.equipment_profile_id, req.target_batch_size_ml, target_eff,
                summary.og, summary.fg, summary.abv_pct, summary.ibu, summary.color_srm,
                json.dumps(scaled_spec), now, recipe_id,
            ),
        )
        updated = conn.execute("SELECT * FROM recipes WHERE id = ?", (recipe_id,)).fetchone()
        return _row_to_recipe_out(conn, updated)


@router.delete("/{recipe_id}", status_code=204)
def delete_recipe(recipe_id: str) -> None:
    with get_db() as conn:
        cur = conn.execute("DELETE FROM recipes WHERE id = ?", (recipe_id,))
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="Recipe not found")
