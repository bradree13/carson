from __future__ import annotations

from typing import Any
from fastapi import APIRouter

from carson.db import get_db

router = APIRouter(prefix="/api/v1/dashboard", tags=["dashboard"])


@router.get("")
def get_dashboard() -> dict[str, Any]:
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
        fermenters = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM vessels WHERE vessel_type = 'fermenter' ORDER BY vessel_code ASC"
            ).fetchall()
        ]
        kegs = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM vessels WHERE vessel_type = 'keg' ORDER BY vessel_code ASC"
            ).fetchall()
        ]
        recent_recipes = [
            dict(r)
            for r in conn.execute(
                """
                SELECT id, name, style_name, status, og, fg, abv_pct, ibu, color_srm, batch_size_ml, updated_at
                FROM recipes
                WHERE status != 'archived'
                ORDER BY updated_at DESC
                LIMIT 6
                """
            ).fetchall()
        ]

    return {
        "counts": {
            "library_recipes": library_count,
            "my_recipes": recipes_count,
            "inventory_total": sum(inventory_counts.values()),
            "inventory_by_category": inventory_counts,
        },
        "fermenters": fermenters,
        "kegs": kegs,
        "low_stock": low_stock,
        "recent_recipes": recent_recipes,
    }
