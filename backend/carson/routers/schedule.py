from __future__ import annotations

import json
import sqlite3
from typing import Any

from fastapi import APIRouter, HTTPException, Query

from carson.db import get_db, new_id, utc_now
from carson.engine.batch_service import (
    compute_schedule_ingredient_impacts,
    resolve_local_date,
    snapshot_batch_from_recipe,
    sync_batch_readiness_for_schedule,
)
from carson.engine.units import normalize_ingredient_name
from carson.routers.orders import build_order_list_response
from carson.schemas import (
    BrewScheduleDraftPayload,
    BrewScheduleResponse,
    OrderListResponse,
    PastBrewDatePatchIn,
    RecipeSpec,
    ScheduledBatchEntry,
)

router = APIRouter(prefix="/api/v1/schedule", tags=["schedule"])


def _row_to_scheduled_entry(conn: sqlite3.Connection, row: sqlite3.Row, is_past: bool) -> ScheduledBatchEntry:
    style_name = ""
    if row["recipe_id"]:
        r = conn.execute("SELECT style_name FROM recipes WHERE id = ?", (row["recipe_id"],)).fetchone()
        if r:
            style_name = str(r["style_name"] or "")
    if not style_name:
        try:
            spec_d = json.loads(row["brewing_spec_json"] or "{}")
            style_name = str((spec_d.get("bjcp_style") or {}).get("name") or "")
        except Exception:
            style_name = ""

    return ScheduledBatchEntry(
        id=row["id"],
        batch_number=int(row["batch_number"]),
        recipe_id=row["recipe_id"],
        recipe_name=row["name"],
        style_name=style_name,
        equipment_profile_id=row["equipment_profile_id"],
        scheduled_brew_date=row["scheduled_brew_date"] or "",
        schedule_order=int(row["schedule_order"] or 0),
        status=row["status"],
        is_past=is_past,
        target_og=row["target_og"],
        target_abv_pct=row["target_abv_pct"],
        target_ibu=row["target_ibu"],
        target_color_srm=row["target_color_srm"],
    )


def _load_persisted_schedule(conn: sqlite3.Connection, today_local: str) -> BrewScheduleResponse:
    current_rows = conn.execute(
        """
        SELECT * FROM batches
        WHERE status IN ('scheduled', 'ready_to_prep')
          AND inventory_deducted_at IS NULL
          AND (scheduled_brew_date IS NULL OR scheduled_brew_date >= ?)
        ORDER BY scheduled_brew_date ASC, created_at ASC
        """,
        (today_local,),
    ).fetchall()

    past_rows = conn.execute(
        """
        SELECT * FROM batches
        WHERE status IN ('scheduled', 'ready_to_prep')
          AND inventory_deducted_at IS NULL
          AND scheduled_brew_date IS NOT NULL
          AND scheduled_brew_date < ?
        ORDER BY scheduled_brew_date DESC, schedule_order ASC, created_at DESC
        """,
        (today_local,),
    ).fetchall()

    current_entries: list[ScheduledBatchEntry] = []
    impact_inputs: list[dict[str, Any]] = []
    for idx, row in enumerate(current_rows):
        entry = _row_to_scheduled_entry(conn, row, is_past=False)
        current_entries.append(entry)
        spec = RecipeSpec(**json.loads(row["brewing_spec_json"]))
        impact_inputs.append(
            {
                "entry_key": row["id"],
                "recipe_id": row["recipe_id"],
                "recipe_name": row["name"],
                "scheduled_brew_date": row["scheduled_brew_date"] or today_local,
                "schedule_order": idx,
                "spec": spec,
            }
        )

    past_entries = [_row_to_scheduled_entry(conn, row, is_past=True) for row in past_rows]
    impacts = compute_schedule_ingredient_impacts(conn, impact_inputs)
    shortage_count = sum(1 for imp in impacts if imp.has_shortage)

    return BrewScheduleResponse(
        today_local_date=today_local,
        current_schedule=current_entries,
        past_brews=past_entries,
        ingredient_impacts=impacts,
        shortage_count=shortage_count,
    )


@router.get("", response_model=BrewScheduleResponse)
def get_schedule(local_date: str | None = Query(default=None)) -> BrewScheduleResponse:
    today_local = resolve_local_date(local_date)
    with get_db() as conn:
        return _load_persisted_schedule(conn, today_local)


@router.post("/refresh", response_model=BrewScheduleResponse)
def refresh_schedule(local_date: str | None = Query(default=None)) -> BrewScheduleResponse:
    """Re-sync scheduled batch readiness against live inventory and return fresh ingredient impacts."""
    today_local = resolve_local_date(local_date)
    with get_db() as conn:
        conn.execute("BEGIN IMMEDIATE")
        sync_batch_readiness_for_schedule(conn, today_local)
        return _load_persisted_schedule(conn, today_local)


@router.post("/preview", response_model=BrewScheduleResponse)
def preview_schedule(payload: BrewScheduleDraftPayload) -> BrewScheduleResponse:
    """Stateless draft preview: computes live aggregated ingredient totals & red shortages without DB writes."""
    today_local = resolve_local_date(payload.local_date)
    with get_db() as conn:
        # Preload existing persisted batches & recipes referenced by the draft
        recipe_ids = {e.recipe_id for e in payload.entries if e.recipe_id}
        recipes_by_id: dict[str, sqlite3.Row] = {}
        if recipe_ids:
            placeholders = ",".join("?" for _ in recipe_ids)
            for r in conn.execute(f"SELECT * FROM recipes WHERE id IN ({placeholders})", list(recipe_ids)).fetchall():
                recipes_by_id[r["id"]] = r

        existing_ids = {e.id for e in payload.entries if e.id}
        batches_by_id: dict[str, sqlite3.Row] = {}
        if existing_ids:
            placeholders = ",".join("?" for _ in existing_ids)
            for b in conn.execute(f"SELECT * FROM batches WHERE id IN ({placeholders})", list(existing_ids)).fetchall():
                batches_by_id[b["id"]] = b

        sorted_draft = sorted(payload.entries, key=lambda x: x.scheduled_brew_date or '')

        current_entries: list[ScheduledBatchEntry] = []
        draft_past_entries: list[ScheduledBatchEntry] = []
        impact_inputs: list[dict[str, Any]] = []

        for idx, item in enumerate(sorted_draft):
            is_past = item.scheduled_brew_date < today_local
            existing_b = batches_by_id.get(item.id) if item.id else None
            recipe_r = recipes_by_id.get(item.recipe_id)

            if existing_b is not None and (not item.recipe_id or existing_b["recipe_id"] == item.recipe_id):
                spec = RecipeSpec(**json.loads(existing_b["brewing_spec_json"]))
                entry_obj = ScheduledBatchEntry(
                    id=existing_b["id"],
                    client_temp_id=item.client_temp_id,
                    batch_number=int(existing_b["batch_number"]),
                    recipe_id=existing_b["recipe_id"],
                    recipe_name=existing_b["name"],
                    style_name=str(recipe_r["style_name"] or "") if recipe_r else "",
                    equipment_profile_id=item.equipment_profile_id or existing_b["equipment_profile_id"],
                    scheduled_brew_date=item.scheduled_brew_date,
                    schedule_order=idx,
                    status=existing_b["status"],
                    is_past=is_past,
                    target_og=existing_b["target_og"],
                    target_abv_pct=existing_b["target_abv_pct"],
                    target_ibu=existing_b["target_ibu"],
                    target_color_srm=existing_b["target_color_srm"],
                )
            elif recipe_r is not None:
                spec = RecipeSpec(**json.loads(recipe_r["recipe_spec_json"]))
                entry_obj = ScheduledBatchEntry(
                    id=item.id,
                    client_temp_id=item.client_temp_id,
                    batch_number=None,
                    recipe_id=recipe_r["id"],
                    recipe_name=recipe_r["name"],
                    style_name=str(recipe_r["style_name"] or ""),
                    equipment_profile_id=item.equipment_profile_id or recipe_r["equipment_profile_id"],
                    scheduled_brew_date=item.scheduled_brew_date,
                    schedule_order=idx,
                    status="scheduled",
                    is_past=is_past,
                    target_og=recipe_r["og"],
                    target_abv_pct=recipe_r["abv_pct"],
                    target_ibu=recipe_r["ibu"],
                    target_color_srm=recipe_r["color_srm"],
                )
            else:
                raise HTTPException(status_code=404, detail=f"Recipe {item.recipe_id} not found.")

            if is_past:
                draft_past_entries.append(entry_obj)
            else:
                current_entries.append(entry_obj)
                impact_inputs.append(
                    {
                        "entry_key": item.id or item.client_temp_id or f"draft-{idx}",
                        "recipe_id": entry_obj.recipe_id,
                        "recipe_name": entry_obj.recipe_name,
                        "scheduled_brew_date": entry_obj.scheduled_brew_date,
                        "schedule_order": len(current_entries) - 1,
                        "spec": spec,
                    }
                )

        # Include persisted Past Brews that weren't in the draft
        persisted_past_rows = conn.execute(
            """
            SELECT * FROM batches
            WHERE status IN ('scheduled', 'ready_to_prep')
              AND inventory_deducted_at IS NULL
              AND scheduled_brew_date IS NOT NULL
              AND scheduled_brew_date < ?
            ORDER BY scheduled_brew_date DESC, schedule_order ASC
            """,
            (today_local,),
        ).fetchall()
        draft_ids = {e.id for e in payload.entries if e.id}
        past_entries = list(draft_past_entries) + [
            _row_to_scheduled_entry(conn, r, is_past=True)
            for r in persisted_past_rows
            if r["id"] not in draft_ids
        ]

        impacts = compute_schedule_ingredient_impacts(conn, impact_inputs)
        shortage_count = sum(1 for imp in impacts if imp.has_shortage)

        return BrewScheduleResponse(
            today_local_date=today_local,
            current_schedule=current_entries,
            past_brews=past_entries,
            ingredient_impacts=impacts,
            shortage_count=shortage_count,
        )


@router.put("", response_model=BrewScheduleResponse)
def save_schedule(payload: BrewScheduleDraftPayload) -> BrewScheduleResponse:
    """Atomically commit staged Brew Schedule edits (add, remove, date change, reorder)."""
    today_local = resolve_local_date(payload.local_date)
    now = utc_now()

    with get_db() as conn:
        conn.execute("BEGIN IMMEDIATE")
        existing_current_rows = conn.execute(
            """
            SELECT * FROM batches
            WHERE status IN ('scheduled', 'ready_to_prep')
              AND inventory_deducted_at IS NULL
              AND (scheduled_brew_date IS NULL OR scheduled_brew_date >= ?)
            """,
            (today_local,),
        ).fetchall()
        existing_current_by_id = {r["id"]: r for r in existing_current_rows}

        sorted_entries = sorted(payload.entries, key=lambda x: x.scheduled_brew_date or '')
        kept_ids: set[str] = set()

        for order_idx, entry in enumerate(sorted_entries):
            if entry.id and entry.id in existing_current_by_id:
                kept_ids.add(entry.id)
                conn.execute(
                    """
                    UPDATE batches
                    SET scheduled_brew_date = ?, schedule_order = ?, updated_at = ?
                    WHERE id = ?
                    """,
                    (entry.scheduled_brew_date, order_idx, now, entry.id),
                )
            elif entry.id:
                # Could be a past brew moved into current draft or invalid id
                existing_other = conn.execute("SELECT * FROM batches WHERE id = ?", (entry.id,)).fetchone()
                if existing_other is not None and existing_other["status"] in ("scheduled", "ready_to_prep"):
                    kept_ids.add(entry.id)
                    conn.execute(
                        """
                        UPDATE batches
                        SET scheduled_brew_date = ?, schedule_order = ?, updated_at = ?
                        WHERE id = ?
                        """,
                        (entry.scheduled_brew_date, order_idx, now, entry.id),
                    )
                else:
                    raise HTTPException(status_code=404, detail=f"Scheduled batch {entry.id} not found or already started.")
            else:
                recipe_row = conn.execute("SELECT * FROM recipes WHERE id = ?", (entry.recipe_id,)).fetchone()
                if recipe_row is None:
                    raise HTTPException(status_code=404, detail=f"Recipe {entry.recipe_id} not found.")
                new_batch_id = snapshot_batch_from_recipe(
                    conn,
                    recipe_row=recipe_row,
                    equipment_profile_id=entry.equipment_profile_id,
                    scheduled_brew_date=entry.scheduled_brew_date,
                    schedule_order=order_idx,
                )
                kept_ids.add(new_batch_id)

        # Delete any Current Brew Schedule batches removed by the user
        removed_ids = set(existing_current_by_id.keys()) - kept_ids
        for rem_id in removed_ids:
            conn.execute("DELETE FROM batches WHERE id = ?", (rem_id,))

        sync_batch_readiness_for_schedule(conn, today_local)
        return _load_persisted_schedule(conn, today_local)


@router.post("/generate-orders", response_model=OrderListResponse)
def generate_orders_from_schedule(local_date: str | None = Query(default=None)) -> OrderListResponse:
    """Aggregate net shortages across the saved Current Brew Schedule into supplier-grouped order_items."""
    today_local = resolve_local_date(local_date)
    now = utc_now()

    with get_db() as conn:
        conn.execute("BEGIN IMMEDIATE")
        sched = _load_persisted_schedule(conn, today_local)
        shortages = [imp for imp in sched.ingredient_impacts if imp.has_shortage]

        # Clear stale 'needed' rows while preserving 'ordered' & 'received' rows
        conn.execute("DELETE FROM order_items WHERE status = 'needed'")

        # Compute already-'ordered' quantities so we don't double-order
        ordered_rows = conn.execute(
            "SELECT inventory_item_id, category, ingredient_name, unit_kind, quantity_to_order FROM order_items WHERE status = 'ordered'"
        ).fetchall()
        ordered_by_key: dict[str, float] = {}
        for r in ordered_rows:
            if r["inventory_item_id"]:
                k = f"inv:{r['inventory_item_id']}:{r['unit_kind']}"
            else:
                k = f"unmatched:{r['category']}:{normalize_ingredient_name(r['ingredient_name'])}:{r['unit_kind']}"
            ordered_by_key[k] = ordered_by_key.get(k, 0.0) + float(r["quantity_to_order"] or 0.0)

        for imp in shortages:
            already_ordered = ordered_by_key.get(imp.key, 0.0)
            remaining_to_order = round(imp.shortage_quantity - already_ordered, 4)
            if remaining_to_order <= 1e-6:
                continue

            src_batch_ids = [c.entry_key for c in imp.contributions if c.entry_key]
            primary_batch_id = src_batch_ids[0] if src_batch_ids else None
            conn.execute(
                """
                INSERT INTO order_items (
                    id, batch_id, inventory_item_id, ingredient_name, category,
                    quantity_needed, quantity_to_order, unit_kind,
                    vendor_id, supplier_name, supplier_url,
                    source_batch_ids_json, status, notes, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'needed', '', ?, ?)
                """,
                (
                    new_id(),
                    primary_batch_id,
                    imp.inventory_item_id,
                    imp.ingredient_name,
                    imp.category,
                    round(remaining_to_order, 4),
                    round(remaining_to_order, 4),
                    imp.unit_kind,
                    imp.vendor_id,
                    imp.supplier_name or "Unassigned Vendor",
                    imp.supplier_url or "",
                    json.dumps(src_batch_ids),
                    now,
                    now,
                ),
            )

        return build_order_list_response(conn)


@router.patch("/past/{batch_id}", response_model=BrewScheduleResponse)
def reschedule_past_brew(batch_id: str, payload: PastBrewDatePatchIn) -> BrewScheduleResponse:
    """Update scheduled_brew_date on a Past Brew; setting date >= today moves it back into Current Brew Schedule."""
    today_local = resolve_local_date(payload.local_date)
    now = utc_now()

    with get_db() as conn:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute("SELECT * FROM batches WHERE id = ?", (batch_id,)).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="Past brew not found.")
        if row["status"] not in ("scheduled", "ready_to_prep") or row["inventory_deducted_at"] is not None:
            raise HTTPException(status_code=400, detail="Only unstarted scheduled batches can be rescheduled here.")

        new_order = int(row["schedule_order"] or 0)
        if payload.scheduled_brew_date >= today_local:
            max_row = conn.execute(
                """
                SELECT COALESCE(MAX(schedule_order), -1) + 1 AS next_order
                FROM batches
                WHERE status IN ('scheduled', 'ready_to_prep')
                  AND inventory_deducted_at IS NULL
                  AND (scheduled_brew_date IS NULL OR scheduled_brew_date >= ?)
                  AND id != ?
                """,
                (today_local, batch_id),
            ).fetchone()
            new_order = int(max_row["next_order"])

        conn.execute(
            """
            UPDATE batches
            SET scheduled_brew_date = ?, schedule_order = ?, updated_at = ?
            WHERE id = ?
            """,
            (payload.scheduled_brew_date, new_order, now, batch_id),
        )
        sync_batch_readiness_for_schedule(conn, today_local)
        return _load_persisted_schedule(conn, today_local)


@router.delete("/past/{batch_id}", response_model=BrewScheduleResponse)
def delete_past_brew(batch_id: str, local_date: str | None = Query(default=None)) -> BrewScheduleResponse:
    """Permanently delete a Past Brew entry."""
    today_local = resolve_local_date(local_date)
    with get_db() as conn:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute("SELECT * FROM batches WHERE id = ?", (batch_id,)).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="Past brew not found.")
        if row["status"] not in ("scheduled", "ready_to_prep") or row["inventory_deducted_at"] is not None:
            raise HTTPException(status_code=400, detail="Cannot delete a batch that has already been prepped or brewed.")

        conn.execute("DELETE FROM batches WHERE id = ?", (batch_id,))
        # Prune stale needed order items referencing only this batch
        conn.execute("DELETE FROM order_items WHERE status = 'needed' AND batch_id = ?", (batch_id,))
        return _load_persisted_schedule(conn, today_local)
