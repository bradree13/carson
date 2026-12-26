from __future__ import annotations

from datetime import date
from typing import Any
from fastapi import APIRouter

from carson.db import get_db
from carson.routers.recipes import format_recipe_logo_url

router = APIRouter(prefix="/api/v1/dashboard", tags=["dashboard"])


def _days_since(iso_str: str | None, today: date) -> int | None:
    if not iso_str:
        return None
    try:
        d = date.fromisoformat(iso_str[:10])
        return max(0, (today - d).days)
    except ValueError:
        return None


@router.get("")
def get_dashboard() -> dict[str, Any]:
    today = date.today()
    today_iso = today.isoformat()

    with get_db() as conn:
        library_count = conn.execute("SELECT COUNT(*) FROM library_recipes").fetchone()[0]
        recipes_count = conn.execute("SELECT COUNT(*) FROM recipes WHERE status != 'archived'").fetchone()[0]
        inventory_counts = {
            r["category"]: r["cnt"]
            for r in conn.execute("SELECT category, COUNT(*) AS cnt FROM inventory_items GROUP BY category").fetchall()
        }
        low_stock = [
            dict(r)
            for r in conn.execute(
                """
                SELECT id, name, category, quantity, unit_kind, reorder_threshold, location_text, supplier_name, supplier_url
                FROM inventory_items
                WHERE reorder_threshold IS NOT NULL AND quantity <= reorder_threshold
                ORDER BY name ASC
                LIMIT 10
                """
            ).fetchall()
        ]

        # Active fermenting & serving batches indexed by vessel id
        ferm_batches = {
            r["fermenter_vessel_id"]: dict(r)
            for r in conn.execute(
                """
                SELECT b.id, b.batch_number, b.name, b.fermenter_vessel_id,
                       b.fermentation_started_at, b.target_ferm_temp_c, b.target_og,
                       b.actual_og, b.target_color_srm, COALESCE(rec.style_name, '') AS style_name
                FROM batches b
                LEFT JOIN recipes rec ON rec.id = b.recipe_id
                WHERE b.status = 'fermenting' AND b.fermenter_vessel_id IS NOT NULL
                """
            ).fetchall()
        }
        keg_batches: dict[str, dict[str, Any]] = {}
        for r in conn.execute(
            """
            SELECT b.id, b.batch_number, b.name, b.recipe_id, b.keg_vessel_id,
                   b.kegged_at, b.actual_fg, b.actual_abv_pct, b.target_abv_pct,
                   b.carbonation_vol_co2, b.target_color_srm, COALESCE(rec.style_name, '') AS style_name,
                   rl.sha256 AS logo_sha256
            FROM batches b
            LEFT JOIN recipes rec ON rec.id = b.recipe_id
            LEFT JOIN recipe_logos rl ON rl.recipe_id = rec.id
            WHERE b.status = 'serving' AND b.keg_vessel_id IS NOT NULL
            """
        ).fetchall():
            item = dict(r)
            logo_sha256 = item.pop("logo_sha256", None)
            item["logo_url"] = (
                format_recipe_logo_url(str(item["recipe_id"]), logo_sha256)
                if item.get("recipe_id")
                else None
            )
            keg_batches[item["keg_vessel_id"]] = item

        fermenters = []
        for r in conn.execute(
            "SELECT * FROM vessels WHERE vessel_type = 'fermenter' ORDER BY vessel_code ASC"
        ).fetchall():
            v = dict(r)
            ab = ferm_batches.get(v["id"])
            if ab:
                ab["days_fermenting"] = _days_since(ab.get("fermentation_started_at"), today)
                last_reading = conn.execute(
                    """
                    SELECT gravity_sg, temperature_c, recorded_at
                    FROM fermentation_readings
                    WHERE batch_id = ?
                    ORDER BY recorded_at DESC
                    LIMIT 1
                    """,
                    (ab["id"],),
                ).fetchone()
                if last_reading:
                    ab["latest_gravity_sg"] = last_reading["gravity_sg"]
                    ab["latest_temp_c"] = last_reading["temperature_c"]
            v["active_batch"] = ab
            fermenters.append(v)

        kegs = []
        for r in conn.execute(
            "SELECT * FROM vessels WHERE vessel_type = 'keg' ORDER BY vessel_code ASC"
        ).fetchall():
            v = dict(r)
            ab = keg_batches.get(v["id"])
            if ab:
                ab["days_on_tap"] = _days_since(ab.get("kegged_at"), today)
            v["active_batch"] = ab
            kegs.append(v)

        upcoming_batches = [
            dict(r)
            for r in conn.execute(
                """
                SELECT b.id, b.batch_number, b.name, b.status, b.scheduled_brew_date, b.schedule_order,
                       b.target_og, b.target_abv_pct, b.target_ibu, b.target_color_srm,
                       COALESCE(rec.style_name, '') AS style_name
                FROM batches b
                LEFT JOIN recipes rec ON rec.id = b.recipe_id
                WHERE b.status IN ('brewing', 'prepped', 'ready_to_prep', 'scheduled')
                  AND (b.status IN ('brewing', 'prepped') OR b.scheduled_brew_date IS NULL OR b.scheduled_brew_date >= ?)
                ORDER BY
                    CASE b.status WHEN 'brewing' THEN 0 WHEN 'prepped' THEN 1 ELSE 2 END,
                    b.schedule_order ASC,
                    b.scheduled_brew_date ASC
                LIMIT 8
                """,
                (today_iso,),
            ).fetchall()
        ]

        batch_status_rows = conn.execute("SELECT status, COUNT(*) AS cnt FROM batches GROUP BY status").fetchall()
        batch_counts = {r["status"]: int(r["cnt"]) for r in batch_status_rows}
        pending_orders = conn.execute(
            "SELECT COUNT(*) FROM order_items WHERE status IN ('needed', 'ordered')"
        ).fetchone()[0]

        recent_recipes = []
        for r in conn.execute(
            """
            SELECT r.id, r.name, r.style_name, r.status, r.og, r.fg, r.abv_pct, r.ibu,
                   r.color_srm, r.batch_size_ml, r.updated_at, rl.sha256 AS logo_sha256
            FROM recipes r
            LEFT JOIN recipe_logos rl ON rl.recipe_id = r.id
            WHERE r.status != 'archived'
            ORDER BY r.updated_at DESC
            LIMIT 6
            """
        ).fetchall():
            item = dict(r)
            logo_sha256 = item.pop("logo_sha256", None)
            item["logo_url"] = format_recipe_logo_url(str(item["id"]), logo_sha256)
            recent_recipes.append(item)

    return {
        "counts": {
            "library_recipes": library_count,
            "my_recipes": recipes_count,
            "inventory_total": sum(inventory_counts.values()),
            "inventory_by_category": inventory_counts,
            "batches_by_status": batch_counts,
            "active_batches": (
                batch_counts.get("prepped", 0)
                + batch_counts.get("brewing", 0)
                + batch_counts.get("fermenting", 0)
                + batch_counts.get("serving", 0)
            ),
            "pending_order_items": int(pending_orders),
        },
        "fermenters": fermenters,
        "kegs": kegs,
        "upcoming_batches": upcoming_batches,
        "low_stock": low_stock,
        "recent_recipes": recent_recipes,
    }
