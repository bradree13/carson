from __future__ import annotations

import json
import sqlite3
from typing import Any

from fastapi import APIRouter, File, HTTPException, Query, UploadFile

from carson.db import get_db, new_id, utc_now
from carson.engine.units import normalize_ingredient_name
from carson.importers.brewfather import (
    fetch_brewfather_inventory_api,
    parse_brewfather_inventory_item,
)
from carson.importers.suppliers import canonicalize_product_url, fetch_supplier_product
from carson.schemas import (
    BrewfatherSyncRequest,
    InventoryAdjustIn,
    InventoryItemIn,
    InventoryItemOut,
    InventoryTransactionOut,
    ProductVariant,
    SupplierFetchRequest,
    SupplierProductPreview,
)

router = APIRouter(prefix="/api/v1/inventory", tags=["inventory"])


def _get_reserved_map(conn: sqlite3.Connection) -> dict[str, float]:
    rows = conn.execute(
        """
        SELECT bi.inventory_item_id, SUM(bi.required_quantity) AS total_reserved
        FROM batch_ingredients bi
        JOIN batches b ON b.id = bi.batch_id
        WHERE bi.inventory_item_id IS NOT NULL
          AND b.status IN ('scheduled', 'converting', 'ready_to_prep')
          AND b.inventory_deducted_at IS NULL
        GROUP BY bi.inventory_item_id
        """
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


def _resolve_location_and_vendor(conn: sqlite3.Connection, payload: InventoryItemIn) -> tuple[str | None, str, str | None, str]:
    loc_id = payload.location_id
    loc_text = payload.location_text.strip()
    if loc_id and not loc_text:
        r = conn.execute("SELECT name FROM storage_locations WHERE id = ?", (loc_id,)).fetchone()
        if r:
            loc_text = r["name"]
    elif loc_text and not loc_id:
        r = conn.execute("SELECT id FROM storage_locations WHERE LOWER(name) = LOWER(?)", (loc_text,)).fetchone()
        if r:
            loc_id = r["id"]

    vendor_id = payload.vendor_id
    supplier_name = payload.supplier_name.strip()
    if vendor_id and not supplier_name:
        r = conn.execute("SELECT name FROM vendors WHERE id = ?", (vendor_id,)).fetchone()
        if r:
            supplier_name = r["name"]
    elif supplier_name and not vendor_id:
        r = conn.execute("SELECT id FROM vendors WHERE LOWER(name) = LOWER(?)", (supplier_name,)).fetchone()
        if r:
            vendor_id = r["id"]

    return loc_id, loc_text, vendor_id, supplier_name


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


@router.post("/fetch-supplier-url", response_model=SupplierProductPreview)
async def fetch_supplier_url_preview(req: SupplierFetchRequest) -> SupplierProductPreview:
    try:
        preview = await fetch_supplier_product(req.url)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Could not fetch supplier URL: {exc}") from exc

    # Match vendor_id from seeded Preferred Vendors if available
    with get_db() as conn:
        row = conn.execute(
            "SELECT id FROM vendors WHERE LOWER(name) = LOWER(?)",
            (preview.supplier_name,),
        ).fetchone()
        if row:
            preview.vendor_id = row["id"]
    return preview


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
    iid = new_id()
    now = utc_now()
    canonical_url = canonicalize_product_url(payload.supplier_url) if payload.supplier_url.strip() else ""
    norm = normalize_ingredient_name(payload.name)

    with get_db() as conn:
        loc_id, loc_text, vendor_id, supplier_name = _resolve_location_and_vendor(conn, payload)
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
        row = conn.execute("SELECT * FROM inventory_items WHERE id = ?", (iid,)).fetchone()
        reserved_map = _get_reserved_map(conn)
    return _row_to_inventory_out(row, reserved_map)


@router.put("/{item_id}", response_model=InventoryItemOut)
def update_inventory_item(item_id: str, payload: InventoryItemIn) -> InventoryItemOut:
    now = utc_now()
    canonical_url = canonicalize_product_url(payload.supplier_url) if payload.supplier_url.strip() else ""
    norm = normalize_ingredient_name(payload.name)

    with get_db() as conn:
        existing = conn.execute("SELECT quantity FROM inventory_items WHERE id = ?", (item_id,)).fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail="Inventory item not found")

        loc_id, loc_text, vendor_id, supplier_name = _resolve_location_and_vendor(conn, payload)
        old_qty = float(existing["quantity"])
        delta = round(payload.quantity - old_qty, 4)

        conn.execute(
            """
            UPDATE inventory_items SET
                name=?, normalized_name=?, category=?, quantity=?, unit_kind=?, preferred_display_unit=?,
                reorder_threshold=?, manufacturer_brand=?, color_lovibond=?, location_id=?, location_text=?,
                vendor_id=?, supplier_name=?, supplier_url=?, supplier_sku=?, unit_price_usd=?,
                pack_variants_json=?, datasheet_url=?, flavor_notes=?,
                fermentable_type=?, milled_state=?, potential_sg=?, yield_pct=?, diastatic_power_lintner=?,
                max_usage_pct=?, maltster=?,
                alpha_acid_pct=?, alpha_acid_min_pct=?, alpha_acid_max_pct=?, beta_acid_min_pct=?,
                beta_acid_max_pct=?, alpha_beta_ratio=?, cohumulone_pct_range=?, total_oils_ml_100g=?,
                similar_varieties_json=?, hop_form=?, crop_year=?,
                yeast_form=?, yeast_lab=?, yeast_code=?, pack_weight_g=?, attenuation_pct=?,
                attenuation_min_pct=?, attenuation_max_pct=?, sedimentation=?,
                alcohol_tolerance_min_abv=?, alcohol_tolerance_max_abv=?,
                ferm_temp_min_c=?, ferm_temp_max_c=?, rehydration_notes=?,
                misc_type=?, misc_use=?, best_before_date=?, notes=?, updated_at=?
            WHERE id=?
            """,
            (
                payload.name.strip(), norm, payload.category, payload.quantity, payload.unit_kind,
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
                payload.misc_type, payload.misc_use, payload.best_before_date, payload.notes, now, item_id,
            ),
        )

        if abs(delta) > 1e-6:
            conn.execute(
                """
                INSERT INTO inventory_transactions (
                    id, inventory_item_id, transaction_type, delta_quantity, balance_after, notes, created_at
                ) VALUES (?, ?, 'manual_adjust', ?, ?, 'Edited item stock', ?)
                """,
                (new_id(), item_id, delta, payload.quantity, now),
            )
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


def _upsert_imported_inventory(items: list[InventoryItemIn]) -> dict[str, int]:
    created = 0
    updated = 0
    now = utc_now()
    with get_db() as conn:
        for item in items:
            norm = normalize_ingredient_name(item.name)
            existing = None
            if item.brewfather_id:
                existing = conn.execute(
                    "SELECT id, quantity FROM inventory_items WHERE brewfather_id = ?",
                    (item.brewfather_id,),
                ).fetchone()
            if not existing:
                existing = conn.execute(
                    "SELECT id, quantity FROM inventory_items WHERE normalized_name = ? AND category = ?",
                    (norm, item.category),
                ).fetchone()

            if existing:
                eid = existing["id"]
                delta = round(item.quantity - float(existing["quantity"]), 4)
                conn.execute(
                    """
                    UPDATE inventory_items SET
                        quantity = ?,
                        color_lovibond = COALESCE(?, color_lovibond),
                        alpha_acid_pct = COALESCE(?, alpha_acid_pct),
                        attenuation_pct = COALESCE(?, attenuation_pct),
                        brewfather_id = COALESCE(?, brewfather_id),
                        updated_at = ?
                    WHERE id = ?
                    """,
                    (item.quantity, item.color_lovibond, item.alpha_acid_pct, item.attenuation_pct, item.brewfather_id, now, eid),
                )
                if abs(delta) > 1e-6:
                    conn.execute(
                        """
                        INSERT INTO inventory_transactions (
                            id, inventory_item_id, transaction_type, delta_quantity, balance_after, notes, created_at
                        ) VALUES (?, ?, 'initial_import', ?, ?, 'Brewfather inventory sync', ?)
                        """,
                        (new_id(), eid, delta, item.quantity, now),
                    )
                updated += 1
            else:
                iid = new_id()
                conn.execute(
                    """
                    INSERT INTO inventory_items (
                        id, name, normalized_name, category, quantity, unit_kind,
                        manufacturer_brand, color_lovibond, fermentable_type, potential_sg,
                        yield_pct, maltster, alpha_acid_pct, hop_form, crop_year,
                        yeast_form, yeast_lab, yeast_code, attenuation_pct,
                        ferm_temp_min_c, ferm_temp_max_c, misc_type, misc_use,
                        best_before_date, brewfather_id, notes, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        iid, item.name, norm, item.category, item.quantity, item.unit_kind,
                        item.manufacturer_brand, item.color_lovibond, item.fermentable_type,
                        item.potential_sg, item.yield_pct, item.maltster, item.alpha_acid_pct,
                        item.hop_form, item.crop_year, item.yeast_form, item.yeast_lab,
                        item.yeast_code, item.attenuation_pct, item.ferm_temp_min_c,
                        item.ferm_temp_max_c, item.misc_type, item.misc_use,
                        item.best_before_date, item.brewfather_id, item.notes, now, now,
                    ),
                )
                if item.quantity > 0:
                    conn.execute(
                        """
                        INSERT INTO inventory_transactions (
                            id, inventory_item_id, transaction_type, delta_quantity, balance_after, notes, created_at
                        ) VALUES (?, ?, 'initial_import', ?, ?, 'Brewfather inventory import', ?)
                        """,
                        (new_id(), iid, item.quantity, item.quantity, now),
                    )
                created += 1
    return {"created": created, "updated": updated, "total": len(items)}


@router.post("/import/brewfather-api")
async def import_inventory_from_brewfather_api(req: BrewfatherSyncRequest) -> dict[str, int]:
    user_id = req.user_id
    api_key = req.api_key
    if not (user_id and api_key):
        with get_db() as conn:
            row = conn.execute("SELECT value_json FROM app_settings WHERE key = 'brewfather'").fetchone()
            if row:
                cfg = json.loads(row["value_json"])
                user_id = user_id or cfg.get("user_id")
                api_key = api_key or cfg.get("api_key")
    if not (user_id and api_key):
        raise HTTPException(status_code=400, detail="Brewfather User ID and API Key are required (configure in Settings or pass in request).")

    try:
        items = await fetch_brewfather_inventory_api(user_id, api_key)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Brewfather API error: {exc}") from exc
    return _upsert_imported_inventory(items)


@router.post("/import/file")
async def import_inventory_from_file(file: UploadFile = File(...)) -> dict[str, int]:
    raw = await file.read()
    try:
        data = json.loads(raw.decode("utf-8"))
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Invalid JSON file: {exc}") from exc

    parsed: list[InventoryItemIn] = []
    if isinstance(data, dict):
        for key, cat in [
            ("fermentables", "fermentable"),
            ("hops", "hop"),
            ("yeasts", "yeast"),
            ("miscs", "misc"),
        ]:
            for row in data.get(key) or []:
                parsed.append(parse_brewfather_inventory_item(cat, row))
    elif isinstance(data, list):
        for row in data:
            cat = str(row.get("category") or "fermentable")
            parsed.append(parse_brewfather_inventory_item(cat, row))
    return _upsert_imported_inventory(parsed)
