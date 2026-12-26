from __future__ import annotations

import json
import sqlite3
from typing import Any

from fastapi import APIRouter, HTTPException, Query

from carson.db import get_db, new_id, utc_now
from carson.engine.batch_service import sync_batch_readiness_for_schedule
from carson.engine.units import normalize_ingredient_name
from carson.importers.suppliers import (
    VendorRateLimitedError,
    fetch_supplier_product,
    validate_allowed_vendor_url,
)
from carson.importers.vendor_search import VendorSearchHit, search_preferred_vendors
from carson.schemas import (
    InventoryAdjustIn,
    InventoryFromUrlIn,
    InventoryItemIn,
    InventoryItemOut,
    InventoryTransactionOut,
    InventoryUserPatchIn,
    ProductVariant,
    SupplierFetchRequest,
    SupplierProductPreview,
)

router = APIRouter(prefix="/api/v1/inventory", tags=["inventory"])



def _load_approved_vendors() -> list[dict[str, Any]]:
    with get_db() as conn:
        rows = conn.execute("SELECT * FROM vendors ORDER BY priority_rank ASC, name ASC").fetchall()
    return [dict(r) for r in rows]

def _get_reserved_map(conn: sqlite3.Connection) -> dict[str, float]:
    from datetime import date

    today_local = date.today().isoformat()
    rows = conn.execute(
        """
        SELECT bi.inventory_item_id, SUM(COALESCE(bi.actual_pulled_quantity, bi.required_quantity)) AS total_reserved
        FROM batch_ingredients bi
        JOIN batches b ON b.id = bi.batch_id
        WHERE bi.inventory_item_id IS NOT NULL
          AND b.status IN ('scheduled', 'ready_to_prep')
          AND b.inventory_deducted_at IS NULL
          AND (b.scheduled_brew_date IS NULL OR b.scheduled_brew_date >= ?)
        GROUP BY bi.inventory_item_id
        """,
        (today_local,),
    ).fetchall()
    return {r["inventory_item_id"]: float(r["total_reserved"] or 0.0) for r in rows}


def _row_to_inventory_out(row: sqlite3.Row, reserved_map: dict[str, float]) -> InventoryItemOut:
    d = dict(row)
    variants_raw = json.loads(d.pop("pack_variants_json", "[]") or "[]")
    similar_raw = json.loads(d.pop("similar_varieties_json", "[]") or "[]")
    reserved = round(reserved_map.get(d["id"], 0.0), 2)
    qty = round(float(d["quantity"]), 2)
    return InventoryItemOut(
        **d,
        pack_variants=[ProductVariant(**v) for v in variants_raw],
        similar_varieties=similar_raw,
        reserved_quantity=reserved,
        available_quantity=round(max(0.0, qty - reserved), 2),
    )


def _resolve_location_and_vendor(
    conn: sqlite3.Connection,
    location_id: str | None,
    location_text: str,
    vendor_id: str | None,
    supplier_name: str,
) -> tuple[str | None, str, str | None, str]:
    loc_id = None
    loc_text = location_text.strip()

    v_id = vendor_id
    s_name = supplier_name.strip()
    if v_id and not s_name:
        r = conn.execute("SELECT name FROM vendors WHERE id = ?", (v_id,)).fetchone()
        if r:
            s_name = r["name"]
    elif s_name and not v_id:
        r = conn.execute("SELECT id FROM vendors WHERE LOWER(name) = LOWER(?)", (s_name,)).fetchone()
        if r:
            v_id = r["id"]

    return loc_id, loc_text, v_id, s_name


def _insert_inventory_record(conn: sqlite3.Connection, payload: InventoryItemIn, canonical_url: str) -> str:
    iid = new_id()
    now = utc_now()
    norm = normalize_ingredient_name(payload.name)
    loc_id, loc_text, vendor_id, supplier_name = _resolve_location_and_vendor(
        conn, payload.location_id, payload.location_text, payload.vendor_id, payload.supplier_name
    )

    conn.execute(
        """
        INSERT INTO inventory_items (
            id, name, normalized_name, category, quantity, unit_kind, preferred_display_unit,
            reorder_threshold, manufacturer_brand, color_lovibond, location_id, location_text,
            vendor_id, supplier_name, supplier_url, supplier_sku, unit_price_usd,
            pack_variants_json, datasheet_url, flavor_notes,
            fermentable_type, milled_state, potential_sg, yield_pct, diastatic_power_lintner,
            max_usage_pct, maltster,
            alpha_acid_pct, alpha_acid_min_pct, alpha_acid_max_pct, beta_acid_min_pct,
            beta_acid_max_pct, alpha_beta_ratio, cohumulone_pct_range, total_oils_ml_100g,
            similar_varieties_json, hop_form, crop_year,
            yeast_form, yeast_lab, yeast_code, pack_weight_g, attenuation_pct,
            attenuation_min_pct, attenuation_max_pct, sedimentation,
            alcohol_tolerance_min_abv, alcohol_tolerance_max_abv,
            ferm_temp_min_c, ferm_temp_max_c, rehydration_notes,
            misc_type, misc_use, best_before_date, brewfather_id, notes, created_at, updated_at
        ) VALUES (
            ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?,
            ?, ?, ?, ?, ?, ?, ?,
            ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?,
            ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?,
            ?, ?, ?, ?, ?, ?, ?
        )
        """,
        (
            iid, payload.name.strip(), norm, payload.category, payload.quantity, payload.unit_kind,
            payload.preferred_display_unit, payload.reorder_threshold, payload.manufacturer_brand,
            payload.color_lovibond, loc_id, loc_text, vendor_id, supplier_name, canonical_url,
            payload.supplier_sku, payload.unit_price_usd,
            json.dumps([v.model_dump() for v in payload.pack_variants]),
            payload.datasheet_url, payload.flavor_notes,
            payload.fermentable_type, payload.milled_state, payload.potential_sg, payload.yield_pct,
            payload.diastatic_power_lintner, payload.max_usage_pct, payload.maltster,
            payload.alpha_acid_pct, payload.alpha_acid_min_pct, payload.alpha_acid_max_pct,
            payload.beta_acid_min_pct, payload.beta_acid_max_pct, payload.alpha_beta_ratio,
            payload.cohumulone_pct_range, payload.total_oils_ml_100g,
            json.dumps(payload.similar_varieties), payload.hop_form, payload.crop_year,
            payload.yeast_form, payload.yeast_lab, payload.yeast_code, payload.pack_weight_g,
            payload.attenuation_pct, payload.attenuation_min_pct, payload.attenuation_max_pct,
            payload.sedimentation, payload.alcohol_tolerance_min_abv, payload.alcohol_tolerance_max_abv,
            payload.ferm_temp_min_c, payload.ferm_temp_max_c, payload.rehydration_notes,
            payload.misc_type, payload.misc_use, payload.best_before_date, payload.brewfather_id,
            payload.notes, now, now,
        ),
    )
    if payload.quantity > 0:
        conn.execute(
            """
            INSERT INTO inventory_transactions (
                id, inventory_item_id, transaction_type, delta_quantity, balance_after, notes, created_at
            ) VALUES (?, ?, 'initial_import', ?, ?, 'Initial stock entry', ?)
            """,
            (new_id(), iid, payload.quantity, payload.quantity, now),
        )
    return iid


def _preview_to_inventory_in(preview: SupplierProductPreview, quantity: float, location_text: str) -> InventoryItemIn:
    return InventoryItemIn(
        name=preview.name,
        category=preview.category,
        quantity=quantity,
        unit_kind=preview.unit_kind,
        manufacturer_brand=preview.manufacturer_brand,
        color_lovibond=preview.color_lovibond,
        location_text=location_text.strip(),
        vendor_id=preview.vendor_id,
        supplier_name=preview.supplier_name,
        supplier_url=preview.canonical_url,
        supplier_sku=preview.supplier_sku,
        unit_price_usd=preview.unit_price_usd,
        pack_variants=preview.pack_variants,
        datasheet_url=preview.datasheet_url,
        flavor_notes=preview.flavor_notes,
        fermentable_type=preview.fermentable_type,
        milled_state=preview.milled_state,
        potential_sg=preview.potential_sg,
        maltster=preview.maltster,
        alpha_acid_pct=preview.alpha_acid_pct,
        alpha_acid_min_pct=preview.alpha_acid_min_pct,
        alpha_acid_max_pct=preview.alpha_acid_max_pct,
        beta_acid_min_pct=preview.beta_acid_min_pct,
        beta_acid_max_pct=preview.beta_acid_max_pct,
        alpha_beta_ratio=preview.alpha_beta_ratio,
        cohumulone_pct_range=preview.cohumulone_pct_range,
        total_oils_ml_100g=preview.total_oils_ml_100g,
        similar_varieties=preview.similar_varieties,
        hop_form=preview.hop_form,
        yeast_form=preview.yeast_form,
        yeast_lab=preview.yeast_lab,
        yeast_code=preview.yeast_code,
        pack_weight_g=preview.pack_weight_g,
        attenuation_pct=preview.attenuation_pct,
        attenuation_min_pct=preview.attenuation_min_pct,
        attenuation_max_pct=preview.attenuation_max_pct,
        sedimentation=preview.sedimentation,
        alcohol_tolerance_min_abv=preview.alcohol_tolerance_min_abv,
        alcohol_tolerance_max_abv=preview.alcohol_tolerance_max_abv,
        ferm_temp_min_c=preview.ferm_temp_min_c,
        ferm_temp_max_c=preview.ferm_temp_max_c,
        rehydration_notes=preview.rehydration_notes,
    )


@router.get("", response_model=list[InventoryItemOut])
def list_inventory(
    category: str | None = Query(default=None),
    location: str | None = Query(default=None),
    q: str | None = Query(default=None),
    low_stock: bool = Query(default=False),
) -> list[InventoryItemOut]:
    clauses: list[str] = []
    params: list[Any] = []

    if category and category != "all":
        clauses.append("category = ?")
        params.append(category)
    if location:
        clauses.append("LOWER(location_text) LIKE ?")
        params.append(f"%{location.lower()}%")
    if q:
        clauses.append("(LOWER(name) LIKE ? OR LOWER(manufacturer_brand) LIKE ? OR LOWER(location_text) LIKE ? OR LOWER(supplier_name) LIKE ?)")
        like = f"%{q.lower()}%"
        params.extend([like, like, like, like])
    if low_stock:
        clauses.append("reorder_threshold IS NOT NULL AND quantity <= reorder_threshold")

    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    with get_db() as conn:
        rows = conn.execute(
            f"SELECT * FROM inventory_items {where} ORDER BY category ASC, name ASC",
            params,
        ).fetchall()
        reserved_map = _get_reserved_map(conn)
    return [_row_to_inventory_out(r, reserved_map) for r in rows]


@router.get("/vendor-search", response_model=list[VendorSearchHit])
async def vendor_search(
    q: str = Query(min_length=2),
    category: str | None = Query(default=None),
) -> list[VendorSearchHit]:
    """Live product search across MoreBeer, Williams Brewing, and Great Fermentations."""
    return await search_preferred_vendors(q, category=category, limit_per_vendor=3, approved_vendors=_load_approved_vendors())


@router.post("/fetch-supplier-url", response_model=SupplierProductPreview)
async def fetch_supplier_url_preview(req: SupplierFetchRequest) -> SupplierProductPreview:
    approved = _load_approved_vendors()
    try:
        preview = await fetch_supplier_product(req.url, approved_vendors=approved, enforce_allowed_vendors=True)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except VendorRateLimitedError as exc:
        raise HTTPException(status_code=429, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Could not fetch supplier URL: {exc}") from exc
    return preview


@router.post("/from-url", response_model=InventoryItemOut, status_code=201)
async def create_inventory_from_url(req: InventoryFromUrlIn) -> InventoryItemOut:
    """
    Create an inventory item directly from a MoreBeer, Williams Brewing, or Great Fermentations URL.
    Ingredient name and characteristics come strictly from the vendor website; quantity defaults to 0
    and storage location defaults to blank (both optional and user-editable).
    """
    approved = _load_approved_vendors()
    try:
        canonical_url, _matched_vendor = validate_allowed_vendor_url(req.url, approved_vendors=approved)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    # Idempotent check: if this canonical product URL is already in inventory, return it
    with get_db() as conn:
        existing = conn.execute(
            "SELECT * FROM inventory_items WHERE supplier_url = ?",
            (canonical_url,),
        ).fetchone()
        if existing:
            reserved_map = _get_reserved_map(conn)
            return _row_to_inventory_out(existing, reserved_map)

    try:
        preview = await fetch_supplier_product(canonical_url, approved_vendors=approved, enforce_allowed_vendors=True)
    except VendorRateLimitedError as exc:
        raise HTTPException(status_code=429, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Failed to scrape vendor product page: {exc}") from exc

    payload = _preview_to_inventory_in(preview, quantity=req.quantity, location_text=req.location_text)
    with get_db() as conn:
        iid = _insert_inventory_record(conn, payload, canonical_url)
        sync_batch_readiness_for_schedule(conn)
        row = conn.execute("SELECT * FROM inventory_items WHERE id = ?", (iid,)).fetchone()
        reserved_map = _get_reserved_map(conn)
    return _row_to_inventory_out(row, reserved_map)


@router.get("/{item_id}", response_model=InventoryItemOut)
def get_inventory_item(item_id: str) -> InventoryItemOut:
    with get_db() as conn:
        row = conn.execute("SELECT * FROM inventory_items WHERE id = ?", (item_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Inventory item not found")
        reserved_map = _get_reserved_map(conn)
    return _row_to_inventory_out(row, reserved_map)


@router.post("", response_model=InventoryItemOut, status_code=201)
def create_inventory_item(payload: InventoryItemIn) -> InventoryItemOut:
    """Create an inventory item (enforces MoreBeer, Williams Brewing, or Great Fermentations URL)."""
    approved = _load_approved_vendors()
    try:
        canonical_url, matched_vendor = validate_allowed_vendor_url(payload.supplier_url, approved_vendors=approved)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if not payload.supplier_name:
        payload.supplier_name = str(matched_vendor["name"])
    if not payload.vendor_id and matched_vendor.get("id"):
        payload.vendor_id = str(matched_vendor["id"])

    with get_db() as conn:
        iid = _insert_inventory_record(conn, payload, canonical_url)
        sync_batch_readiness_for_schedule(conn)
        row = conn.execute("SELECT * FROM inventory_items WHERE id = ?", (iid,)).fetchone()
        reserved_map = _get_reserved_map(conn)
    return _row_to_inventory_out(row, reserved_map)


_CATEGORY_TO_SPEC_KEY = {
    "fermentable": "fermentables",
    "hop": "hops",
    "yeast": "yeasts",
    "misc": "miscs",
}


def _propagate_inventory_rename_to_recipes(
    conn: sqlite3.Connection,
    item_id: str,
    category: str,
    old_norm: str,
    new_name: str,
    now: str,
) -> None:
    """Reflect an inventory ingredient rename across all My Recipes referencing this item."""
    spec_key = _CATEGORY_TO_SPEC_KEY.get(category)
    if not spec_key:
        return
    recipe_rows = conn.execute("SELECT id, recipe_spec_json FROM recipes").fetchall()
    for r in recipe_rows:
        try:
            spec = json.loads(r["recipe_spec_json"])
        except Exception:
            continue
        items = spec.get(spec_key)
        if not isinstance(items, list):
            continue
        changed = False
        for ing in items:
            if not isinstance(ing, dict):
                continue
            linked_match = ing.get("inventory_item_id") == item_id
            name_match = (
                not ing.get("inventory_item_id")
                and normalize_ingredient_name(str(ing.get("name") or "")) == old_norm
            )
            if linked_match or name_match:
                if ing.get("name") != new_name:
                    ing["name"] = new_name
                    changed = True
                if name_match:
                    ing["inventory_item_id"] = item_id
                    changed = True
        if changed:
            conn.execute(
                "UPDATE recipes SET recipe_spec_json = ?, updated_at = ? WHERE id = ?",
                (json.dumps(spec), now, r["id"]),
            )


@router.patch("/{item_id}", response_model=InventoryItemOut)
def patch_inventory_user_fields(item_id: str, payload: InventoryUserPatchIn) -> InventoryItemOut:
    """
    Update user-editable fields (Ingredient Name, Ingredient Type/Category, Quantity on Hand,
    freeform Storage Location, reorder threshold, best-before date, notes). Website-sourced specs
    (Lovibond, AA%, vendor URL) remain locked. Renaming an ingredient automatically updates
    references in My Recipes.
    """
    now = utc_now()
    with get_db() as conn:
        existing = conn.execute("SELECT * FROM inventory_items WHERE id = ?", (item_id,)).fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail="Inventory item not found")

        old_name = str(existing["name"])
        old_norm = str(existing["normalized_name"])
        old_category = str(existing["category"])
        old_unit_kind = str(existing["unit_kind"])
        if payload.name is not None:
            cleaned_name = payload.name.strip()
            if not cleaned_name:
                raise HTTPException(status_code=422, detail="Ingredient name cannot be blank")
            new_name = cleaned_name
        else:
            new_name = old_name
        new_norm = normalize_ingredient_name(new_name)

        new_category = old_category if payload.category is None else payload.category
        if new_category != old_category:
            if new_category == "yeast":
                new_unit_kind = "count"
            elif new_category in ("fermentable", "hop"):
                new_unit_kind = "mass_g"
            else:
                new_unit_kind = old_unit_kind
        else:
            new_unit_kind = old_unit_kind

        old_qty = float(existing["quantity"])
        new_qty = old_qty if payload.quantity is None else round(payload.quantity, 4)
        delta = round(new_qty - old_qty, 4)

        loc_text = existing["location_text"] if payload.location_text is None else payload.location_text.strip()
        loc_id = None

        reorder = existing["reorder_threshold"] if payload.reorder_threshold is None else payload.reorder_threshold
        best_before = existing["best_before_date"] if payload.best_before_date is None else payload.best_before_date
        notes = existing["notes"] if payload.notes is None else payload.notes

        conn.execute(
            """
            UPDATE inventory_items SET
                name=?, normalized_name=?, category=?, unit_kind=?, quantity=?, location_id=?, location_text=?,
                reorder_threshold=?, best_before_date=?, notes=?, updated_at=?
            WHERE id=?
            """,
            (new_name, new_norm, new_category, new_unit_kind, new_qty, loc_id, loc_text, reorder, best_before, notes, now, item_id),
        )
        if new_category != old_category:
            conn.execute(
                """
                UPDATE OR IGNORE ingredient_aliases
                SET category = ?
                WHERE inventory_item_id = ?
                """,
                (new_category, item_id),
            )
            conn.execute(
                """
                DELETE FROM ingredient_aliases
                WHERE inventory_item_id = ? AND category != ?
                """,
                (item_id, new_category),
            )
        if new_name != old_name:
            if old_norm and old_norm != new_norm:
                conn.execute(
                    """
                    INSERT OR IGNORE INTO ingredient_aliases (id, alias_normalized, category, inventory_item_id)
                    VALUES (?, ?, ?, ?)
                    """,
                    (new_id(), old_norm, new_category, item_id),
                )
            _propagate_inventory_rename_to_recipes(
                conn,
                item_id=item_id,
                category=old_category,
                old_norm=old_norm,
                new_name=new_name,
                now=now,
            )
            if new_category != old_category:
                _propagate_inventory_rename_to_recipes(
                    conn,
                    item_id=item_id,
                    category=new_category,
                    old_norm=old_norm,
                    new_name=new_name,
                    now=now,
                )
        if abs(delta) > 1e-6:
            conn.execute(
                """
                INSERT INTO inventory_transactions (
                    id, inventory_item_id, transaction_type, delta_quantity, balance_after, notes, created_at
                ) VALUES (?, ?, 'manual_adjust', ?, ?, 'Updated quantity on hand', ?)
                """,
                (new_id(), item_id, delta, new_qty, now),
            )
        sync_batch_readiness_for_schedule(conn)
        row = conn.execute("SELECT * FROM inventory_items WHERE id = ?", (item_id,)).fetchone()
        reserved_map = _get_reserved_map(conn)
    return _row_to_inventory_out(row, reserved_map)


@router.post("/{item_id}/refresh", response_model=InventoryItemOut)
async def refresh_inventory_from_vendor(item_id: str) -> InventoryItemOut:
    """Re-scrape the vendor product URL to refresh name & characteristics without touching quantity or location."""
    now = utc_now()
    with get_db() as conn:
        existing = conn.execute("SELECT supplier_url FROM inventory_items WHERE id = ?", (item_id,)).fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail="Inventory item not found")
        supplier_url = existing["supplier_url"]

    try:
        preview = await fetch_supplier_product(supplier_url, approved_vendors=_load_approved_vendors(), enforce_allowed_vendors=True)
    except VendorRateLimitedError as exc:
        raise HTTPException(status_code=429, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Could not refresh vendor page: {exc}") from exc

    norm = normalize_ingredient_name(preview.name)
    with get_db() as conn:
        conn.execute(
            """
            UPDATE inventory_items SET
                name=?, normalized_name=?, category=?, unit_kind=?,
                manufacturer_brand=?, color_lovibond=?, supplier_name=?, supplier_url=?,
                supplier_sku=?, unit_price_usd=?, pack_variants_json=?, datasheet_url=?, flavor_notes=?,
                fermentable_type=?, milled_state=?, potential_sg=?, maltster=?,
                alpha_acid_pct=?, alpha_acid_min_pct=?, alpha_acid_max_pct=?,
                beta_acid_min_pct=?, beta_acid_max_pct=?, alpha_beta_ratio=?,
                cohumulone_pct_range=?, total_oils_ml_100g=?, similar_varieties_json=?, hop_form=?,
                yeast_form=?, yeast_lab=?, yeast_code=?, pack_weight_g=?,
                attenuation_pct=?, attenuation_min_pct=?, attenuation_max_pct=?, sedimentation=?,
                alcohol_tolerance_min_abv=?, alcohol_tolerance_max_abv=?,
                ferm_temp_min_c=?, ferm_temp_max_c=?, rehydration_notes=?, updated_at=?
            WHERE id=?
            """,
            (
                preview.name, norm, preview.category, preview.unit_kind,
                preview.manufacturer_brand, preview.color_lovibond, preview.supplier_name, preview.canonical_url,
                preview.supplier_sku, preview.unit_price_usd,
                json.dumps([v.model_dump() for v in preview.pack_variants]),
                preview.datasheet_url, preview.flavor_notes,
                preview.fermentable_type, preview.milled_state, preview.potential_sg, preview.maltster,
                preview.alpha_acid_pct, preview.alpha_acid_min_pct, preview.alpha_acid_max_pct,
                preview.beta_acid_min_pct, preview.beta_acid_max_pct, preview.alpha_beta_ratio,
                preview.cohumulone_pct_range, preview.total_oils_ml_100g,
                json.dumps(preview.similar_varieties), preview.hop_form,
                preview.yeast_form, preview.yeast_lab, preview.yeast_code, preview.pack_weight_g,
                preview.attenuation_pct, preview.attenuation_min_pct, preview.attenuation_max_pct,
                preview.sedimentation, preview.alcohol_tolerance_min_abv, preview.alcohol_tolerance_max_abv,
                preview.ferm_temp_min_c, preview.ferm_temp_max_c, preview.rehydration_notes, now, item_id,
            ),
        )
        sync_batch_readiness_for_schedule(conn)
        row = conn.execute("SELECT * FROM inventory_items WHERE id = ?", (item_id,)).fetchone()
        reserved_map = _get_reserved_map(conn)
    return _row_to_inventory_out(row, reserved_map)


@router.post("/{item_id}/adjust", response_model=InventoryItemOut)
def adjust_inventory_quantity(item_id: str, payload: InventoryAdjustIn) -> InventoryItemOut:
    now = utc_now()
    with get_db() as conn:
        row = conn.execute("SELECT quantity FROM inventory_items WHERE id = ?", (item_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Inventory item not found")
        current = float(row["quantity"])
        new_qty = max(0.0, payload.amount if payload.mode == "set" else current + payload.amount)
        delta = round(new_qty - current, 4)

        conn.execute(
            "UPDATE inventory_items SET quantity = ?, updated_at = ? WHERE id = ?",
            (round(new_qty, 4), now, item_id),
        )
        conn.execute(
            """
            INSERT INTO inventory_transactions (
                id, inventory_item_id, transaction_type, delta_quantity, balance_after, notes, created_at
            ) VALUES (?, ?, 'manual_adjust', ?, ?, ?, ?)
            """,
            (new_id(), item_id, delta, round(new_qty, 4), payload.notes or "Quick stock adjustment", now),
        )
        sync_batch_readiness_for_schedule(conn)
        updated = conn.execute("SELECT * FROM inventory_items WHERE id = ?", (item_id,)).fetchone()
        reserved_map = _get_reserved_map(conn)
    return _row_to_inventory_out(updated, reserved_map)


@router.get("/{item_id}/transactions", response_model=list[InventoryTransactionOut])
def list_item_transactions(item_id: str) -> list[InventoryTransactionOut]:
    with get_db() as conn:
        rows = conn.execute(
            "SELECT * FROM inventory_transactions WHERE inventory_item_id = ? ORDER BY created_at DESC LIMIT 100",
            (item_id,),
        ).fetchall()
    return [InventoryTransactionOut(**dict(r)) for r in rows]


@router.delete("/{item_id}", status_code=204)
def delete_inventory_item(item_id: str) -> None:
    with get_db() as conn:
        cur = conn.execute("DELETE FROM inventory_items WHERE id = ?", (item_id,))
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="Inventory item not found")
        sync_batch_readiness_for_schedule(conn)
