from __future__ import annotations

import json
import sqlite3
from typing import Any

from fastapi import APIRouter, HTTPException, Query

from carson.db import get_db, new_id, utc_now
from carson.engine.batch_service import (
    build_fallback_search_url,
    sync_batch_readiness_for_schedule,
)
from carson.engine.units import normalize_ingredient_name
from carson.schemas import (
    OrderItemOut,
    OrderItemPatchIn,
    OrderListResponse,
    OrderReceiveIn,
    OrderSourceBatchRef,
    SupplierOrderGroup,
)

router = APIRouter(prefix="/api/v1/orders", tags=["orders"])


def build_order_list_response(
    conn: sqlite3.Connection,
    include_received: bool = True,
) -> OrderListResponse:
    vendors = [dict(r) for r in conn.execute("SELECT * FROM vendors ORDER BY priority_rank ASC, name ASC").fetchall()]
    vendor_by_id = {v["id"]: v for v in vendors}
    vendor_by_name = {v["name"].lower(): v for v in vendors}

    where = "WHERE status != 'cancelled'"
    if not include_received:
        where += " AND status IN ('needed', 'ordered')"

    rows = conn.execute(
        f"""
        SELECT * FROM order_items
        {where}
        ORDER BY CASE status WHEN 'needed' THEN 0 WHEN 'ordered' THEN 1 ELSE 2 END,
                 ingredient_name COLLATE NOCASE ASC
        """
    ).fetchall()

    # Preload referenced batches for friendly badges
    all_batch_ids: set[str] = set()
    parsed_batch_ids: dict[str, list[str]] = {}
    for r in rows:
        raw_ids = []
        try:
            raw_ids = json.loads(r["source_batch_ids_json"] or "[]")
        except Exception:
            raw_ids = []
        if not raw_ids and r["batch_id"]:
            raw_ids = [r["batch_id"]]
        clean_ids = [str(bid) for bid in raw_ids if bid]
        parsed_batch_ids[r["id"]] = clean_ids
        all_batch_ids.update(clean_ids)

    batch_map: dict[str, OrderSourceBatchRef] = {}
    if all_batch_ids:
        placeholders = ",".join("?" for _ in all_batch_ids)
        b_rows = conn.execute(
            f"SELECT id, batch_number, name, scheduled_brew_date FROM batches WHERE id IN ({placeholders})",
            list(all_batch_ids),
        ).fetchall()
        for br in b_rows:
            batch_map[br["id"]] = OrderSourceBatchRef(
                id=br["id"],
                batch_number=br["batch_number"],
                name=br["name"],
                scheduled_brew_date=br["scheduled_brew_date"],
            )

    groups_map: dict[str, dict[str, Any]] = {}
    needed_count = 0
    ordered_count = 0
    received_count = 0

    for r in rows:
        st = r["status"]
        if st == "needed":
            needed_count += 1
        elif st == "ordered":
            ordered_count += 1
        elif st == "received":
            received_count += 1

        v_id = r["vendor_id"]
        s_name = (r["supplier_name"] or "").strip() or "Unassigned Vendor"
        vendor = vendor_by_id.get(v_id) if v_id else vendor_by_name.get(s_name.lower())
        if vendor is not None:
            v_id = vendor["id"]
            s_name = vendor["name"]
            v_priority = int(vendor["priority_rank"])
            v_site = str(vendor.get("website_url") or "")
        else:
            v_priority = 999
            v_site = ""

        group_key = f"vendor:{v_id}" if v_id else f"name:{s_name.lower()}"
        if group_key not in groups_map:
            groups_map[group_key] = {
                "vendor_id": v_id,
                "supplier_name": s_name,
                "vendor_priority": v_priority,
                "website_url": v_site,
                "items": [],
            }

        src_ids = parsed_batch_ids.get(r["id"], [])
        src_refs = [batch_map[bid] for bid in src_ids if bid in batch_map]

        fallback_url = build_fallback_search_url(vendors, r["ingredient_name"], vendor_id=v_id)
        groups_map[group_key]["items"].append(
            OrderItemOut(
                id=r["id"],
                batch_id=r["batch_id"],
                inventory_item_id=r["inventory_item_id"],
                ingredient_name=r["ingredient_name"],
                category=r["category"],
                quantity_needed=round(float(r["quantity_needed"]), 2),
                quantity_to_order=round(float(r["quantity_to_order"]), 2),
                unit_kind=r["unit_kind"],
                vendor_id=v_id,
                supplier_name=s_name,
                supplier_url=(r["supplier_url"] or "").strip(),
                fallback_search_url=fallback_url,
                source_batch_ids=src_ids,
                source_batches=src_refs,
                status=r["status"],
                ordered_at=r["ordered_at"],
                received_at=r["received_at"],
                notes=r["notes"] or "",
                created_at=r["created_at"],
                updated_at=r["updated_at"],
            )
        )

    groups = [
        SupplierOrderGroup(**g)
        for g in sorted(
            groups_map.values(),
            key=lambda x: (x["vendor_priority"], x["supplier_name"].lower()),
        )
    ]

    return OrderListResponse(
        groups=groups,
        total_items=len(rows),
        needed_count=needed_count,
        ordered_count=ordered_count,
        received_count=received_count,
    )


@router.get("", response_model=OrderListResponse)
def list_orders(include_received: bool = Query(default=True)) -> OrderListResponse:
    with get_db() as conn:
        return build_order_list_response(conn, include_received=include_received)


@router.patch("/{order_id}", response_model=OrderListResponse)
def patch_order_item(order_id: str, payload: OrderItemPatchIn) -> OrderListResponse:
    now = utc_now()
    with get_db() as conn:
        row = conn.execute("SELECT * FROM order_items WHERE id = ?", (order_id,)).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="Order item not found.")

        updates: list[str] = ["updated_at = ?"]
        params: list[Any] = [now]

        if payload.quantity_to_order is not None:
            updates.append("quantity_to_order = ?")
            params.append(round(float(payload.quantity_to_order), 4))
        if payload.notes is not None:
            updates.append("notes = ?")
            params.append(payload.notes)
        if payload.supplier_url is not None:
            updates.append("supplier_url = ?")
            params.append(payload.supplier_url.strip())
        if payload.status is not None:
            if payload.status == "received":
                raise HTTPException(
                    status_code=400,
                    detail="Use POST /api/v1/orders/{id}/receive to receive stock into Inventory.",
                )
            updates.append("status = ?")
            params.append(payload.status)
            if payload.status == "ordered" and not row["ordered_at"]:
                updates.append("ordered_at = ?")
                params.append(now)

        params.append(order_id)
        conn.execute(f"UPDATE order_items SET {', '.join(updates)} WHERE id = ?", params)
        return build_order_list_response(conn)


@router.post("/{order_id}/receive", response_model=OrderListResponse)
def receive_order_item(order_id: str, payload: OrderReceiveIn) -> OrderListResponse:
    now = utc_now()
    with get_db() as conn:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute("SELECT * FROM order_items WHERE id = ?", (order_id,)).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="Order item not found.")
        if row["status"] == "received":
            raise HTTPException(status_code=409, detail="Order item has already been received into inventory.")

        qty_received = float(payload.quantity_received if payload.quantity_received is not None else row["quantity_to_order"])
        if qty_received <= 0:
            raise HTTPException(status_code=400, detail="Received quantity must be positive.")

        inv_id = row["inventory_item_id"]
        inv_row = None
        if inv_id:
            inv_row = conn.execute("SELECT * FROM inventory_items WHERE id = ?", (inv_id,)).fetchone()

        if inv_row is None:
            # Try matching by (category, normalized_name) before creating a new SKU
            norm = normalize_ingredient_name(row["ingredient_name"])
            inv_row = conn.execute(
                "SELECT * FROM inventory_items WHERE category = ? AND normalized_name = ? LIMIT 1",
                (row["category"], norm),
            ).fetchone()

        if inv_row is not None:
            inv_id = inv_row["id"]
            new_qty = round(float(inv_row["quantity"] or 0.0) + qty_received, 4)
            loc_update = payload.location_text.strip()
            if loc_update and not (inv_row["location_text"] or "").strip():
                conn.execute(
                    "UPDATE inventory_items SET quantity = ?, location_text = ?, updated_at = ? WHERE id = ?",
                    (new_qty, loc_update, now, inv_id),
                )
            else:
                conn.execute(
                    "UPDATE inventory_items SET quantity = ?, updated_at = ? WHERE id = ?",
                    (new_qty, now, inv_id),
                )
        else:
            inv_id = new_id()
            new_qty = round(qty_received, 4)
            conn.execute(
                """
                INSERT INTO inventory_items (
                    id, name, normalized_name, category, quantity, unit_kind,
                    location_text, vendor_id, supplier_name, supplier_url,
                    created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    inv_id,
                    row["ingredient_name"],
                    normalize_ingredient_name(row["ingredient_name"]),
                    row["category"],
                    new_qty,
                    row["unit_kind"],
                    payload.location_text.strip(),
                    row["vendor_id"],
                    row["supplier_name"] or "",
                    row["supplier_url"] or "",
                    now,
                    now,
                ),
            )

        note_text = payload.notes.strip() or f"Received order from {row['supplier_name']}"
        conn.execute(
            """
            INSERT INTO inventory_transactions (
                id, inventory_item_id, batch_id, transaction_type, delta_quantity, balance_after, notes, created_at
            ) VALUES (?, ?, ?, 'order_received', ?, ?, ?, ?)
            """,
            (new_id(), inv_id, row["batch_id"], round(qty_received, 4), new_qty, note_text, now),
        )

        conn.execute(
            """
            UPDATE order_items
            SET status = 'received',
                received_at = ?,
                inventory_item_id = ?,
                notes = CASE WHEN ? != '' THEN ? ELSE notes END,
                updated_at = ?
            WHERE id = ?
            """,
            (now, inv_id, payload.notes.strip(), payload.notes.strip(), now, order_id),
        )

        # Re-evaluate readiness of scheduled batches
        sync_batch_readiness_for_schedule(conn)

        return build_order_list_response(conn)


@router.delete("/{order_id}", response_model=OrderListResponse)
def delete_order_item(order_id: str) -> OrderListResponse:
    with get_db() as conn:
        row = conn.execute("SELECT id FROM order_items WHERE id = ?", (order_id,)).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="Order item not found.")
        conn.execute("DELETE FROM order_items WHERE id = ?", (order_id,))
        return build_order_list_response(conn)
