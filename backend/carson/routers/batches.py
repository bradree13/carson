from __future__ import annotations

from datetime import date
from typing import Any

from fastapi import APIRouter, HTTPException, Query

from carson.db import get_db, new_id, utc_now
from carson.engine.batch_service import (
    _load_inventory_lookup,
    find_original_spec_ingredient,
    load_batch_detail,
    load_batch_summary,
    resolve_inventory_row,
    snapshot_batch_from_recipe,
    sync_batch_readiness_for_schedule,
)
from carson.engine.brewing import calculate_abv
from carson.engine.units import compute_shortage, stock_tolerance
from carson.schemas import (
    BatchCreateIn,
    BatchDetailOut,
    BatchIngredientPullIn,
    BatchIngredientSubstituteIn,
    BatchPatchIn,
    BatchSummaryOut,
    CompleteBrewDayIn,
    FermentationReadingIn,
    KegBatchIn,
    KickBatchIn,
    StartFermentationIn,
)

router = APIRouter(prefix="/api/v1/batches", tags=["batches"])


@router.get("", response_model=list[BatchSummaryOut])
def list_batches(
    status: str | None = Query(default=None),
    q: str | None = Query(default=None),
    include_completed: bool = Query(default=True),
) -> list[BatchSummaryOut]:
    where = ["1=1"]
    params: list[Any] = []
    if status and status != "all":
        where.append("status = ?")
        params.append(status)
    elif not include_completed:
        where.append("status NOT IN ('completed', 'cancelled')")
    if q:
        where.append("LOWER(name) LIKE ?")
        params.append(f"%{q.strip().lower()}%")

    with get_db() as conn:
        rows = conn.execute(
            f"""
            SELECT * FROM batches
            WHERE {' AND '.join(where)}
            ORDER BY
                COALESCE(SUBSTR(brewed_at, 1, 10), SUBSTR(scheduled_brew_date, 1, 10), SUBSTR(created_at, 1, 10)) ASC,
                COALESCE(scheduled_brew_date, created_at) ASC,
                batch_number ASC
            """,
            params,
        ).fetchall()
        return [load_batch_summary(conn, r) for r in rows]


@router.post("", response_model=BatchDetailOut, status_code=201)
def create_batch(payload: BatchCreateIn) -> BatchDetailOut:
    with get_db() as conn:
        conn.execute("BEGIN IMMEDIATE")
        recipe_row = conn.execute("SELECT * FROM recipes WHERE id = ?", (payload.recipe_id,)).fetchone()
        if recipe_row is None:
            raise HTTPException(status_code=404, detail="Recipe not found.")

        brew_date = payload.scheduled_brew_date or date.today().isoformat()
        max_order = conn.execute(
            """
            SELECT COALESCE(MAX(schedule_order), -1) + 1 AS next_order
            FROM batches
            WHERE status IN ('scheduled', 'ready_to_prep')
            """
        ).fetchone()["next_order"]

        batch_id = snapshot_batch_from_recipe(
            conn,
            recipe_row=recipe_row,
            equipment_profile_id=payload.equipment_profile_id,
            scheduled_brew_date=brew_date,
            schedule_order=int(max_order),
            name_override=payload.name,
        )
        detail = load_batch_detail(conn, batch_id)
        assert detail is not None
        return detail


@router.get("/{batch_id}", response_model=BatchDetailOut)
def get_batch(batch_id: str) -> BatchDetailOut:
    with get_db() as conn:
        detail = load_batch_detail(conn, batch_id)
        if detail is None:
            raise HTTPException(status_code=404, detail="Batch not found.")
        return detail


@router.patch("/{batch_id}", response_model=BatchDetailOut)
def patch_batch(batch_id: str, payload: BatchPatchIn) -> BatchDetailOut:
    now = utc_now()
    with get_db() as conn:
        row = conn.execute("SELECT * FROM batches WHERE id = ?", (batch_id,)).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="Batch not found.")

        data = payload.model_dump(exclude_unset=True)
        updates: list[str] = ["updated_at = ?"]
        params: list[Any] = [now]

        allowed_fields = (
            "name",
            "scheduled_brew_date",
            "brewed_at",
            "status",
            "actual_preboil_sg",
            "actual_preboil_vol_ml",
            "actual_og",
            "actual_fermenter_vol_ml",
            "actual_mash_temp_c",
            "actual_mash_ph",
            "actual_fg",
            "carbonation_vol_co2",
            "target_ferm_temp_c",
            "brew_day_notes",
            "tasting_notes",
        )
        for field in allowed_fields:
            if field in data:
                updates.append(f"{field} = ?")
                params.append(data[field])

        # Automatically set brewed_at when transitioning into brewing or logging actual_og
        if data.get("status") == "brewing" and not row["brewed_at"]:
            updates.append("brewed_at = ?")
            params.append(now)

        # Auto-recompute actual_abv_pct if OG and FG are known
        og_val = data.get("actual_og", row["actual_og"]) or row["target_og"]
        fg_val = data.get("actual_fg", row["actual_fg"])
        if og_val is not None and fg_val is not None and ("actual_og" in data or "actual_fg" in data):
            updates.append("actual_abv_pct = ?")
            params.append(calculate_abv(float(og_val), float(fg_val)))

        params.append(batch_id)
        conn.execute(f"UPDATE batches SET {', '.join(updates)} WHERE id = ?", params)

        detail = load_batch_detail(conn, batch_id)
        assert detail is not None
        return detail


@router.delete("/{batch_id}", status_code=204)
def delete_batch(batch_id: str) -> None:
    now = utc_now()
    with get_db() as conn:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute("SELECT * FROM batches WHERE id = ?", (batch_id,)).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="Batch not found.")

        # Release any occupied vessel cleanly if deleting an active batch
        if row["status"] == "fermenting" and row["fermenter_vessel_id"]:
            conn.execute(
                "UPDATE vessels SET status = 'available', updated_at = ? WHERE id = ?",
                (now, row["fermenter_vessel_id"]),
            )
        if row["status"] == "serving" and row["keg_vessel_id"]:
            conn.execute(
                "UPDATE vessels SET status = 'available', updated_at = ? WHERE id = ?",
                (now, row["keg_vessel_id"]),
            )

        conn.execute("DELETE FROM batches WHERE id = ?", (batch_id,))


@router.patch("/{batch_id}/ingredients/{ing_id}/pull", response_model=BatchDetailOut)
def pull_batch_ingredient(batch_id: str, ing_id: str, payload: BatchIngredientPullIn) -> BatchDetailOut:
    now = utc_now()
    with get_db() as conn:
        batch = conn.execute("SELECT id, inventory_deducted_at FROM batches WHERE id = ?", (batch_id,)).fetchone()
        if batch is None:
            raise HTTPException(status_code=404, detail="Batch not found.")
        if batch["inventory_deducted_at"] is not None:
            raise HTTPException(
                status_code=409,
                detail="Prep has already been committed and deducted from inventory. Undo Prep first to edit pulled quantities.",
            )

        ing = conn.execute(
            "SELECT * FROM batch_ingredients WHERE id = ? AND batch_id = ?", (ing_id, batch_id)
        ).fetchone()
        if ing is None:
            raise HTTPException(status_code=404, detail="Batch ingredient not found.")

        pulled_flag = 1 if payload.pulled else 0
        if payload.pulled:
            actual_qty = (
                round(float(payload.actual_pulled_quantity), 4)
                if payload.actual_pulled_quantity is not None
                else round(float(ing["actual_pulled_quantity"] or ing["required_quantity"]), 4)
            )
            pulled_at = now
        else:
            actual_qty = (
                round(float(payload.actual_pulled_quantity), 4)
                if payload.actual_pulled_quantity is not None
                else ing["actual_pulled_quantity"]
            )
            pulled_at = None

        conn.execute(
            """
            UPDATE batch_ingredients
            SET pulled = ?, actual_pulled_quantity = ?, pulled_at = ?
            WHERE id = ?
            """,
            (pulled_flag, actual_qty, pulled_at, ing_id),
        )
        conn.execute("UPDATE batches SET updated_at = ? WHERE id = ?", (now, batch_id))
        detail = load_batch_detail(conn, batch_id)
        assert detail is not None
        return detail


@router.patch("/{batch_id}/ingredients/{ing_id}/substitute", response_model=BatchDetailOut)
def substitute_batch_ingredient(
    batch_id: str,
    ing_id: str,
    payload: BatchIngredientSubstituteIn,
) -> BatchDetailOut:
    """Substitute a batch prep ingredient with an item from Inventory, or revert to the original recipe ingredient."""
    now = utc_now()
    with get_db() as conn:
        conn.execute("BEGIN IMMEDIATE")
        batch = conn.execute(
            "SELECT id, inventory_deducted_at, brewing_spec_json FROM batches WHERE id = ?",
            (batch_id,),
        ).fetchone()
        if batch is None:
            raise HTTPException(status_code=404, detail="Batch not found.")
        if batch["inventory_deducted_at"] is not None:
            raise HTTPException(
                status_code=409,
                detail="Prep has already been committed and deducted from inventory. Undo Prep first to substitute ingredients.",
            )

        ing = conn.execute(
            "SELECT * FROM batch_ingredients WHERE id = ? AND batch_id = ?",
            (ing_id, batch_id),
        ).fetchone()
        if ing is None:
            raise HTTPException(status_code=404, detail="Batch ingredient not found.")

        inv_id = (payload.inventory_item_id or "").strip() or None

        if inv_id is not None:
            inv = conn.execute("SELECT * FROM inventory_items WHERE id = ?", (inv_id,)).fetchone()
            if inv is None:
                raise HTTPException(status_code=404, detail="Selected inventory item not found.")
            if inv["category"] != ing["category"]:
                raise HTTPException(
                    status_code=400,
                    detail=f"Cannot substitute a {inv['category']} ('{inv['name']}') for a {ing['category']}.",
                )

            new_unit_kind = str(inv["unit_kind"])
            if payload.actual_pulled_quantity is not None:
                actual_qty: float | None = round(float(payload.actual_pulled_quantity), 4)
            elif new_unit_kind != ing["unit_kind"]:
                actual_qty = 1.0 if new_unit_kind == "count" else None
            else:
                actual_qty = None

            qty_needed = actual_qty if actual_qty is not None else float(ing["required_quantity"] or 0.0)
            on_hand = float(inv["quantity"] or 0.0)
            shortage = round(compute_shortage(on_hand, qty_needed, new_unit_kind), 4)

            color_lov = (
                inv["color_lovibond"]
                if (ing["category"] == "fermentable" and inv["color_lovibond"] is not None)
                else ing["color_lovibond"]
            )
            aa_pct = (
                inv["alpha_acid_pct"]
                if (ing["category"] == "hop" and inv["alpha_acid_pct"] is not None)
                else ing["alpha_acid_pct"]
            )

            conn.execute(
                """
                UPDATE batch_ingredients
                SET inventory_item_id = ?,
                    allocation_status = 'substituted',
                    shortage_quantity = ?,
                    unit_kind = ?,
                    color_lovibond = ?,
                    alpha_acid_pct = ?,
                    location_snapshot = ?,
                    pulled = 0,
                    actual_pulled_quantity = ?,
                    pulled_at = NULL
                WHERE id = ?
                """,
                (
                    inv["id"],
                    shortage,
                    new_unit_kind,
                    color_lov,
                    aa_pct,
                    str(inv["location_text"] or ""),
                    actual_qty,
                    ing_id,
                ),
            )
        else:
            # Revert substitution back to original recipe ingredient
            orig = find_original_spec_ingredient(
                batch["brewing_spec_json"],
                ing["category"],
                ing["recipe_ingredient_name"],
                ing["stage"] or "",
                ing["addition_time_min"],
            )
            by_id, by_cat_norm, _ = _load_inventory_lookup(conn)
            lookup_item = {
                "inventory_item_id": orig.get("inventory_item_id") if orig else None,
                "category": ing["category"],
                "name": ing["recipe_ingredient_name"],
            }
            matched_inv = resolve_inventory_row(lookup_item, by_id, by_cat_norm)

            req = float(ing["required_quantity"] or 0.0)
            restored_unit_kind = str(orig["unit_kind"]) if orig and orig.get("unit_kind") else str(ing["unit_kind"])
            orig_color = orig.get("color_lovibond") if orig else None
            orig_aa = orig.get("alpha_acid_pct") if orig else None

            if matched_inv is not None:
                on_hand = float(matched_inv["quantity"] or 0.0)
                shortage = round(compute_shortage(on_hand, req, restored_unit_kind), 4)
                alloc_status = "matched" if shortage <= 0.0 else "shortage"
                restored_inv_id = matched_inv["id"]
                loc_snap = str(matched_inv["location_text"] or "")
                color_lov = orig_color if orig_color is not None else matched_inv["color_lovibond"]
                aa_pct = orig_aa if orig_aa is not None else matched_inv["alpha_acid_pct"]
            else:
                shortage = round(req, 4)
                alloc_status = "unmatched"
                restored_inv_id = None
                loc_snap = ""
                color_lov = orig_color
                aa_pct = orig_aa

            conn.execute(
                """
                UPDATE batch_ingredients
                SET inventory_item_id = ?,
                    allocation_status = ?,
                    shortage_quantity = ?,
                    unit_kind = ?,
                    color_lovibond = ?,
                    alpha_acid_pct = ?,
                    location_snapshot = ?,
                    pulled = 0,
                    actual_pulled_quantity = NULL,
                    pulled_at = NULL
                WHERE id = ?
                """,
                (
                    restored_inv_id,
                    alloc_status,
                    shortage,
                    restored_unit_kind,
                    color_lov,
                    aa_pct,
                    loc_snap,
                    ing_id,
                ),
            )

        conn.execute("UPDATE batches SET updated_at = ? WHERE id = ?", (now, batch_id))
        sync_batch_readiness_for_schedule(conn)
        detail = load_batch_detail(conn, batch_id)
        assert detail is not None
        return detail


@router.post("/{batch_id}/commit-prep", response_model=BatchDetailOut)
def commit_prep(batch_id: str) -> BatchDetailOut:
    """Atomically deduct all pulled ingredients from inventory, mark batch 'prepped', and guard against double-deduction."""
    now = utc_now()
    warnings: list[str] = []

    with get_db() as conn:
        conn.execute("BEGIN IMMEDIATE")
        batch = conn.execute("SELECT * FROM batches WHERE id = ?", (batch_id,)).fetchone()
        if batch is None:
            raise HTTPException(status_code=404, detail="Batch not found.")
        if batch["inventory_deducted_at"] is not None:
            raise HTTPException(status_code=409, detail="Inventory has already been deducted for this batch.")

        pulled_rows = conn.execute(
            "SELECT * FROM batch_ingredients WHERE batch_id = ? AND pulled = 1",
            (batch_id,),
        ).fetchall()
        if not pulled_rows:
            raise HTTPException(status_code=400, detail="Check off at least one ingredient before deducting inventory.")

        batch_label = f"BTB-{int(batch['batch_number']):03d} ({batch['name']})"

        for ing in pulled_rows:
            inv_id = ing["inventory_item_id"]
            if not inv_id:
                warnings.append(f"'{ing['recipe_ingredient_name']}' is not linked to an inventory SKU (skipped deduction).")
                continue

            inv = conn.execute("SELECT * FROM inventory_items WHERE id = ?", (inv_id,)).fetchone()
            if inv is None:
                warnings.append(f"Inventory SKU for '{ing['recipe_ingredient_name']}' no longer exists.")
                continue

            qty_to_deduct = float(
                ing["actual_pulled_quantity"] if ing["actual_pulled_quantity"] is not None else ing["required_quantity"]
            )
            if qty_to_deduct <= 0:
                continue

            old_qty = float(inv["quantity"] or 0.0)
            raw_new_qty = old_qty - qty_to_deduct
            tol = stock_tolerance(qty_to_deduct, str(inv["unit_kind"]))
            if raw_new_qty < -tol:
                new_qty = round(raw_new_qty, 4)
                warnings.append(
                    f"'{inv['name']}' went negative by {abs(new_qty):.1f} ({inv['unit_kind']}) — clamped to 0 in stock."
                )
                clamped_qty = 0.0
                actual_delta = -old_qty
            elif raw_new_qty < 0:
                clamped_qty = 0.0
                actual_delta = -old_qty
            else:
                clamped_qty = round(raw_new_qty, 4)
                actual_delta = -qty_to_deduct

            conn.execute(
                "UPDATE inventory_items SET quantity = ?, updated_at = ? WHERE id = ?",
                (round(clamped_qty, 4), now, inv_id),
            )
            conn.execute(
                """
                INSERT INTO inventory_transactions (
                    id, inventory_item_id, batch_id, batch_ingredient_id,
                    transaction_type, delta_quantity, balance_after, notes, created_at
                ) VALUES (?, ?, ?, ?, 'batch_pull', ?, ?, ?, ?)
                """,
                (
                    new_id(),
                    inv_id,
                    batch_id,
                    ing["id"],
                    round(actual_delta, 4),
                    round(clamped_qty, 4),
                    f"Pulled for {batch_label} (sub for {ing['recipe_ingredient_name']})" if ing["allocation_status"] == "substituted" else f"Pulled for {batch_label}",
                    now,
                ),
            )

        new_status = "prepped" if batch["status"] in ("scheduled", "ready_to_prep") else batch["status"]
        conn.execute(
            """
            UPDATE batches
            SET status = ?, prepped_at = ?, inventory_deducted_at = ?, updated_at = ?
            WHERE id = ?
            """,
            (new_status, now, now, now, batch_id),
        )
        sync_batch_readiness_for_schedule(conn)

        detail = load_batch_detail(conn, batch_id, warnings=warnings)
        assert detail is not None
        return detail


@router.post("/{batch_id}/undo-prep", response_model=BatchDetailOut)
def undo_prep(batch_id: str) -> BatchDetailOut:
    """Reverse every batch_pull ledger entry for this batch and re-open Prep."""
    now = utc_now()
    with get_db() as conn:
        conn.execute("BEGIN IMMEDIATE")
        batch = conn.execute("SELECT * FROM batches WHERE id = ?", (batch_id,)).fetchone()
        if batch is None:
            raise HTTPException(status_code=404, detail="Batch not found.")
        if batch["inventory_deducted_at"] is None:
            raise HTTPException(status_code=400, detail="Prep has not been deducted for this batch.")

        # Find net un-reversed batch_pull transactions for this batch
        tx_rows = conn.execute(
            """
            SELECT inventory_item_id, batch_ingredient_id, SUM(delta_quantity) AS net_delta
            FROM inventory_transactions
            WHERE batch_id = ? AND transaction_type IN ('batch_pull', 'batch_pull_reversal')
            GROUP BY inventory_item_id, batch_ingredient_id
            """,
            (batch_id,),
        ).fetchall()

        batch_label = f"BTB-{int(batch['batch_number']):03d} ({batch['name']})"

        for tx in tx_rows:
            net_delta = float(tx["net_delta"] or 0.0)
            if abs(net_delta) < 1e-6:
                continue
            restore_delta = round(-net_delta, 4)
            inv = conn.execute(
                "SELECT id, quantity FROM inventory_items WHERE id = ?", (tx["inventory_item_id"],)
            ).fetchone()
            if inv is None:
                continue
            new_balance = round(float(inv["quantity"] or 0.0) + restore_delta, 4)
            conn.execute(
                "UPDATE inventory_items SET quantity = ?, updated_at = ? WHERE id = ?",
                (new_balance, now, inv["id"]),
            )
            conn.execute(
                """
                INSERT INTO inventory_transactions (
                    id, inventory_item_id, batch_id, batch_ingredient_id,
                    transaction_type, delta_quantity, balance_after, notes, created_at
                ) VALUES (?, ?, ?, ?, 'batch_pull_reversal', ?, ?, ?, ?)
                """,
                (
                    new_id(),
                    inv["id"],
                    batch_id,
                    tx["batch_ingredient_id"],
                    restore_delta,
                    new_balance,
                    f"Undo prep for {batch_label}",
                    now,
                ),
            )

        reverted_status = "ready_to_prep" if batch["status"] in ("prepped", "brewing") else batch["status"]
        conn.execute(
            """
            UPDATE batches
            SET status = ?, prepped_at = NULL, inventory_deducted_at = NULL, updated_at = ?
            WHERE id = ?
            """,
            (reverted_status, now, batch_id),
        )
        sync_batch_readiness_for_schedule(conn)

        detail = load_batch_detail(conn, batch_id)
        assert detail is not None
        return detail




@router.post("/{batch_id}/complete-brewday", response_model=BatchDetailOut)
def complete_brewday(batch_id: str, payload: CompleteBrewDayIn) -> BatchDetailOut:
    """Atomically log Brew Date (brewed_at), Actual OG, optional brew-day actuals/notes, and assign Fermenter to start fermenting."""
    now = utc_now()
    with get_db() as conn:
        conn.execute("BEGIN IMMEDIATE")
        batch = conn.execute("SELECT * FROM batches WHERE id = ?", (batch_id,)).fetchone()
        if batch is None:
            raise HTTPException(status_code=404, detail="Batch not found.")

        brewed_at = payload.brewed_at or batch["brewed_at"] or date.today().isoformat()
        actual_og = payload.actual_og if payload.actual_og is not None else batch["actual_og"]
        preboil_sg = payload.actual_preboil_sg if payload.actual_preboil_sg is not None else batch["actual_preboil_sg"]
        preboil_vol = (
            payload.actual_preboil_vol_ml
            if payload.actual_preboil_vol_ml is not None
            else batch["actual_preboil_vol_ml"]
        )
        ferm_vol = (
            payload.actual_fermenter_vol_ml
            if payload.actual_fermenter_vol_ml is not None
            else batch["actual_fermenter_vol_ml"]
        )
        mash_temp = (
            payload.actual_mash_temp_c
            if payload.actual_mash_temp_c is not None
            else batch["actual_mash_temp_c"]
        )
        mash_ph = payload.actual_mash_ph if payload.actual_mash_ph is not None else batch["actual_mash_ph"]
        notes = payload.brew_day_notes if payload.brew_day_notes is not None else (batch["brew_day_notes"] or "")

        fermenter_vessel_id = batch["fermenter_vessel_id"]
        fermenter_code = batch["fermenter_code_snapshot"]
        ferm_started = batch["fermentation_started_at"]
        new_status = batch["status"]

        if payload.fermenter_vessel_id:
            vessel = conn.execute("SELECT * FROM vessels WHERE id = ?", (payload.fermenter_vessel_id,)).fetchone()
            if vessel is None:
                raise HTTPException(status_code=404, detail="Fermenter vessel not found.")
            if vessel["vessel_type"] != "fermenter":
                raise HTTPException(status_code=400, detail=f"Vessel {vessel['vessel_code']} is not a fermenter.")
            if vessel["status"] != "available" and batch["fermenter_vessel_id"] != vessel["id"]:
                raise HTTPException(
                    status_code=409,
                    detail=f"Fermenter {vessel['vessel_code']} is currently '{vessel['status']}'. Choose an available fermenter.",
                )

            if batch["fermenter_vessel_id"] and batch["fermenter_vessel_id"] != vessel["id"]:
                conn.execute(
                    "UPDATE vessels SET status = 'available', updated_at = ? WHERE id = ?",
                    (now, batch["fermenter_vessel_id"]),
                )

            conn.execute(
                "UPDATE vessels SET status = 'in_use', updated_at = ? WHERE id = ?",
                (now, vessel["id"]),
            )
            fermenter_vessel_id = vessel["id"]
            fermenter_code = vessel["vessel_code"]
            ferm_started = ferm_started or brewed_at
            if new_status in ("scheduled", "ready_to_prep", "prepped", "brewing"):
                new_status = "fermenting"
        else:
            if new_status in ("scheduled", "ready_to_prep", "prepped"):
                new_status = "brewing"

        abv_val = batch["actual_abv_pct"]
        if actual_og is not None and batch["actual_fg"] is not None:
            abv_val = calculate_abv(float(actual_og), float(batch["actual_fg"]))

        conn.execute(
            """
            UPDATE batches
            SET status = ?,
                brewed_at = ?,
                actual_preboil_sg = ?,
                actual_preboil_vol_ml = ?,
                actual_og = ?,
                actual_fermenter_vol_ml = ?,
                actual_mash_temp_c = ?,
                actual_mash_ph = ?,
                actual_abv_pct = ?,
                fermenter_vessel_id = ?,
                fermenter_code_snapshot = ?,
                fermentation_started_at = ?,
                brew_day_notes = ?,
                updated_at = ?
            WHERE id = ?
            """,
            (
                new_status,
                brewed_at,
                preboil_sg,
                preboil_vol,
                actual_og,
                ferm_vol,
                mash_temp,
                mash_ph,
                abv_val,
                fermenter_vessel_id,
                fermenter_code,
                ferm_started,
                notes,
                now,
                batch_id,
            ),
        )

        # Log an initial OG reading when transitioning to fermenting if actual_og present and no readings yet
        if payload.fermenter_vessel_id and actual_og is not None:
            existing_r = conn.execute(
                "SELECT COUNT(*) FROM fermentation_readings WHERE batch_id = ?", (batch_id,)
            ).fetchone()[0]
            if existing_r == 0:
                rec_ts = ferm_started if (ferm_started and "T" in ferm_started) else f"{(ferm_started or brewed_at)[:10]}T12:00:00Z"
                conn.execute(
                    """
                    INSERT INTO fermentation_readings (id, batch_id, recorded_at, gravity_sg, temperature_c, source, notes)
                    VALUES (?, ?, ?, ?, ?, 'manual', 'Initial brew-day OG')
                    """,
                    (new_id(), batch_id, rec_ts, actual_og, batch["target_ferm_temp_c"]),
                )

        detail = load_batch_detail(conn, batch_id)
        assert detail is not None
        return detail


@router.post("/{batch_id}/start-fermentation", response_model=BatchDetailOut)
def start_fermentation(batch_id: str, payload: StartFermentationIn) -> BatchDetailOut:
    """Assign an available Fermenter vessel, record start date, and transition batch to 'fermenting'."""
    now = utc_now()
    with get_db() as conn:
        conn.execute("BEGIN IMMEDIATE")
        batch = conn.execute("SELECT * FROM batches WHERE id = ?", (batch_id,)).fetchone()
        if batch is None:
            raise HTTPException(status_code=404, detail="Batch not found.")

        vessel = conn.execute("SELECT * FROM vessels WHERE id = ?", (payload.fermenter_vessel_id,)).fetchone()
        if vessel is None:
            raise HTTPException(status_code=404, detail="Fermenter vessel not found.")
        if vessel["vessel_type"] != "fermenter":
            raise HTTPException(status_code=400, detail=f"Vessel {vessel['vessel_code']} is not a fermenter.")
        if vessel["status"] != "available" and batch["fermenter_vessel_id"] != vessel["id"]:
            raise HTTPException(
                status_code=409,
                detail=f"Fermenter {vessel['vessel_code']} is currently '{vessel['status']}'. Choose an available fermenter.",
            )

        # If switching from a previously assigned fermenter, release the old one
        if batch["fermenter_vessel_id"] and batch["fermenter_vessel_id"] != vessel["id"]:
            conn.execute(
                "UPDATE vessels SET status = 'available', updated_at = ? WHERE id = ?",
                (now, batch["fermenter_vessel_id"]),
            )

        conn.execute(
            "UPDATE vessels SET status = 'in_use', updated_at = ? WHERE id = ?",
            (now, vessel["id"]),
        )

        started_at = payload.fermentation_started_at or payload.brewed_at or batch["brewed_at"] or date.today().isoformat()
        actual_og = payload.actual_og if payload.actual_og is not None else batch["actual_og"]
        actual_vol = (
            payload.actual_fermenter_vol_ml
            if payload.actual_fermenter_vol_ml is not None
            else batch["actual_fermenter_vol_ml"]
        )
        target_temp = (
            payload.target_ferm_temp_c
            if payload.target_ferm_temp_c is not None
            else batch["target_ferm_temp_c"]
        )
        notes = batch["brew_day_notes"] or ""
        if payload.notes:
            notes = (notes + "\n" + payload.notes).strip()

        conn.execute(
            """
            UPDATE batches
            SET status = 'fermenting',
                fermenter_vessel_id = ?,
                fermenter_code_snapshot = ?,
                fermentation_started_at = ?,
                target_ferm_temp_c = ?,
                actual_og = ?,
                actual_fermenter_vol_ml = ?,
                brewed_at = COALESCE(?, brewed_at, ?),
                brew_day_notes = ?,
                updated_at = ?
            WHERE id = ?
            """,
            (
                vessel["id"],
                vessel["vessel_code"],
                started_at,
                target_temp,
                actual_og,
                actual_vol,
                payload.brewed_at,
                started_at,
                notes,
                now,
                batch_id,
            ),
        )

        # Log an initial OG reading if actual_og is provided and no readings exist yet
        if actual_og is not None:
            existing_r = conn.execute(
                "SELECT COUNT(*) FROM fermentation_readings WHERE batch_id = ?", (batch_id,)
            ).fetchone()[0]
            if existing_r == 0:
                conn.execute(
                    """
                    INSERT INTO fermentation_readings (id, batch_id, recorded_at, gravity_sg, temperature_c, source, notes)
                    VALUES (?, ?, ?, ?, ?, 'manual', 'Initial pitch / OG')
                    """,
                    (new_id(), batch_id, started_at if "T" in started_at else f"{started_at}T12:00:00Z", actual_og, target_temp),
                )

        detail = load_batch_detail(conn, batch_id)
        assert detail is not None
        return detail


@router.post("/{batch_id}/readings", response_model=BatchDetailOut, status_code=201)
def add_fermentation_reading(batch_id: str, payload: FermentationReadingIn) -> BatchDetailOut:
    """Log a manual or telemetry webhook (Tilt / RAPT Pill / iSpindel / Home Assistant) gravity & temp reading."""
    now = utc_now()
    if payload.gravity_sg is None and payload.temperature_c is None:
        raise HTTPException(status_code=400, detail="Provide at least gravity_sg or temperature_c.")

    with get_db() as conn:
        batch = conn.execute("SELECT id FROM batches WHERE id = ?", (batch_id,)).fetchone()
        if batch is None:
            raise HTTPException(status_code=404, detail="Batch not found.")

        recorded_at = payload.recorded_at or now
        conn.execute(
            """
            INSERT INTO fermentation_readings (id, batch_id, recorded_at, gravity_sg, temperature_c, source, notes)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (new_id(), batch_id, recorded_at, payload.gravity_sg, payload.temperature_c, payload.source, payload.notes),
        )
        conn.execute("UPDATE batches SET updated_at = ? WHERE id = ?", (now, batch_id))

        detail = load_batch_detail(conn, batch_id)
        assert detail is not None
        return detail


@router.delete("/{batch_id}/readings/{reading_id}", response_model=BatchDetailOut)
def delete_fermentation_reading(batch_id: str, reading_id: str) -> BatchDetailOut:
    with get_db() as conn:
        row = conn.execute(
            "SELECT id FROM fermentation_readings WHERE id = ? AND batch_id = ?", (reading_id, batch_id)
        ).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="Reading not found.")
        conn.execute("DELETE FROM fermentation_readings WHERE id = ?", (reading_id,))
        detail = load_batch_detail(conn, batch_id)
        assert detail is not None
        return detail


@router.post("/{batch_id}/keg", response_model=BatchDetailOut)
def keg_batch(batch_id: str, payload: KegBatchIn) -> BatchDetailOut:
    """Package batch into an available Keg, release Fermenter, compute Final ABV, and transition to 'serving'."""
    now = utc_now()
    with get_db() as conn:
        conn.execute("BEGIN IMMEDIATE")
        batch = conn.execute("SELECT * FROM batches WHERE id = ?", (batch_id,)).fetchone()
        if batch is None:
            raise HTTPException(status_code=404, detail="Batch not found.")

        keg = conn.execute("SELECT * FROM vessels WHERE id = ?", (payload.keg_vessel_id,)).fetchone()
        if keg is None:
            raise HTTPException(status_code=404, detail="Keg vessel not found.")
        if keg["vessel_type"] != "keg":
            raise HTTPException(status_code=400, detail=f"Vessel {keg['vessel_code']} is not a keg.")
        if keg["status"] != "available" and batch["keg_vessel_id"] != keg["id"]:
            raise HTTPException(
                status_code=409,
                detail=f"Keg {keg['vessel_code']} is currently '{keg['status']}'. Choose an available keg.",
            )

        # Release fermenter back to cleaning or available
        if batch["fermenter_vessel_id"]:
            conn.execute(
                "UPDATE vessels SET status = ?, updated_at = ? WHERE id = ?",
                (payload.release_fermenter_status, now, batch["fermenter_vessel_id"]),
            )

        # Occupy keg (and update tap_slot if provided)
        if payload.tap_slot is not None:
            conn.execute(
                "UPDATE vessels SET status = 'in_use', tap_slot = ?, updated_at = ? WHERE id = ?",
                (payload.tap_slot.strip() or None, now, keg["id"]),
            )
        else:
            conn.execute(
                "UPDATE vessels SET status = 'in_use', updated_at = ? WHERE id = ?",
                (now, keg["id"]),
            )

        kegged_at = payload.kegged_at or date.today().isoformat()
        fg_val = payload.actual_fg if payload.actual_fg is not None else batch["actual_fg"]
        if fg_val is None:
            # Fallback to latest gravity reading if present
            last_g = conn.execute(
                """
                SELECT gravity_sg FROM fermentation_readings
                WHERE batch_id = ? AND gravity_sg IS NOT NULL
                ORDER BY recorded_at DESC LIMIT 1
                """,
                (batch_id,),
            ).fetchone()
            if last_g:
                fg_val = float(last_g["gravity_sg"])

        og_ref = batch["actual_og"] or batch["target_og"]
        abv_val = calculate_abv(float(og_ref), float(fg_val)) if (og_ref and fg_val) else batch["actual_abv_pct"]
        carb = payload.carbonation_vol_co2 if payload.carbonation_vol_co2 is not None else batch["carbonation_vol_co2"]
        tasting = batch["tasting_notes"] or ""
        if payload.notes:
            tasting = (tasting + "\n" + payload.notes).strip()

        conn.execute(
            """
            UPDATE batches
            SET status = 'serving',
                keg_vessel_id = ?,
                keg_code_snapshot = ?,
                kegged_at = ?,
                fermentation_ended_at = COALESCE(fermentation_ended_at, ?),
                actual_fg = ?,
                actual_abv_pct = ?,
                carbonation_vol_co2 = ?,
                tasting_notes = ?,
                updated_at = ?
            WHERE id = ?
            """,
            (
                keg["id"],
                keg["vessel_code"],
                kegged_at,
                kegged_at,
                fg_val,
                abv_val,
                carb,
                tasting,
                now,
                batch_id,
            ),
        )

        detail = load_batch_detail(conn, batch_id)
        assert detail is not None
        return detail


@router.post("/{batch_id}/kick", response_model=BatchDetailOut)
def kick_batch(batch_id: str, payload: KickBatchIn) -> BatchDetailOut:
    """Record keg kicked date, release keg back to available/cleaning, and archive batch as 'completed'."""
    now = utc_now()
    with get_db() as conn:
        conn.execute("BEGIN IMMEDIATE")
        batch = conn.execute("SELECT * FROM batches WHERE id = ?", (batch_id,)).fetchone()
        if batch is None:
            raise HTTPException(status_code=404, detail="Batch not found.")

        if batch["keg_vessel_id"]:
            conn.execute(
                "UPDATE vessels SET status = ?, updated_at = ? WHERE id = ?",
                (payload.release_keg_status, now, batch["keg_vessel_id"]),
            )

        kicked_at = payload.kicked_at or date.today().isoformat()
        tasting = payload.tasting_notes if payload.tasting_notes is not None else (batch["tasting_notes"] or "")

        conn.execute(
            """
            UPDATE batches
            SET status = 'completed',
                kicked_at = ?,
                tasting_notes = ?,
                updated_at = ?
            WHERE id = ?
            """,
            (kicked_at, tasting, now, batch_id),
        )

        detail = load_batch_detail(conn, batch_id)
        assert detail is not None
        return detail
