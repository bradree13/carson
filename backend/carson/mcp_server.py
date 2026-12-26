from __future__ import annotations

import argparse
import json
import logging
import os
import sys
from typing import Any

from mcp import types
from mcp.server.mcpserver import MCPServer

from carson import __version__
from carson.db import get_db, init_db, new_id, utc_now
from carson.engine.brewing import calculate_recipe_summary, calculate_water_and_mash
from carson.routers.settings import apply_water_equations_to_equipment, load_water_equations_settings
from carson.engine.converter import convert_library_recipe_ingredients
from carson.engine.units import (
    c_to_f,
    g_to_lb,
    g_to_oz,
    kg_to_g,
    lb_to_g,
    ml_to_gal,
    normalize_ingredient_name,
    oz_to_g,
)
from carson.importers.suppliers import (
    fetch_supplier_product,
    validate_allowed_vendor_url,
)
from carson.importers.vendor_search import search_preferred_vendors
from carson.routers.inventory import _insert_inventory_record, _preview_to_inventory_in
from carson.routers.recipes import _compute_stock_readiness, _get_equipment_dict
from carson.schemas import RecipeSpec

# Keep stdio stdout completely clean for JSON-RPC frames — log strictly to stderr
logging.basicConfig(
    stream=sys.stderr,
    level=logging.WARNING,
    format="%(asctime)s [carson-mcp] %(levelname)s %(message)s",
)
logger = logging.getLogger("carson.mcp")

_ALLOW_WRITES = False


def is_writes_enabled() -> bool:
    if _ALLOW_WRITES:
        return True
    return os.environ.get("CARSON_MCP_ALLOW_WRITES", "").strip().lower() in ("1", "true", "yes", "on")


def _ok(payload: dict[str, Any] | list[Any]) -> types.CallToolResult:
    return types.CallToolResult(
        content=[types.TextContent(type="text", text=json.dumps(payload, indent=2))],
        isError=False,
    )


def _err(message: str) -> types.CallToolResult:
    return types.CallToolResult(
        content=[types.TextContent(type="text", text=message)],
        isError=True,
    )


def _require_writes(tool_name: str) -> types.CallToolResult | None:
    if not is_writes_enabled():
        return _err(
            f"Write access is disabled (server is running in least-privilege read-only mode). "
            f"Cannot execute '{tool_name}'. To enable writes, start carson-mcp with '--allow-writes' "
            f"or set CARSON_MCP_ALLOW_WRITES=1."
        )
    return None


def _load_approved_vendors() -> list[dict[str, Any]]:
    with get_db() as conn:
        rows = conn.execute("SELECT * FROM vendors ORDER BY priority_rank ASC, name ASC").fetchall()
    return [dict(r) for r in rows]


def _format_qty_human(qty: float, unit_kind: str, category: str) -> str:
    if unit_kind == "count":
        label = "pkg" if category == "yeast" else "unit"
        return f"{qty:g} {label}"
    if unit_kind == "volume_ml":
        return f"{ml_to_gal(qty):.2f} gal ({qty:.0f} mL)"
    if category == "hop":
        return f"{g_to_oz(qty):.2f} oz ({qty:.1f} g)"
    return f"{g_to_lb(qty):.2f} lb ({qty / 1000.0:.2f} kg)"


def _convert_input_qty(amount: float, unit: str, unit_kind: str, category: str) -> float:
    u = (unit or "canonical").strip().lower()
    if u in ("canonical", ""):
        return amount
    if unit_kind == "count" or u in ("pkg", "pkgs", "pack", "packs", "unit", "units", "count"):
        return amount
    if u in ("lb", "lbs", "pound", "pounds"):
        return round(lb_to_g(amount), 4)
    if u in ("oz", "ounce", "ounces"):
        return round(oz_to_g(amount), 4)
    if u in ("kg", "kilogram", "kilograms"):
        return round(kg_to_g(amount), 4)
    if u in ("g", "gram", "grams"):
        return round(amount, 4)
    return amount


mcp = MCPServer(
    name="carson",
    title="Carson — Big Trees Brewing",
    version=__version__,
    instructions=(
        "Carson is Big Trees Brewing's self-hosted brewery manager. Use these workflow tools to inspect "
        "recipes, check inventory stock and locations, search approved homebrew vendors, and preview "
        "ingredient conversions. Write tools require '--allow-writes' or CARSON_MCP_ALLOW_WRITES=1."
    ),
)


# ---------------------------------------------------------------------------
# READ-ONLY WORKFLOW TOOLS
# ---------------------------------------------------------------------------

@mcp.tool(
    title="Brewery Overview",
    annotations=types.ToolAnnotations(readOnlyHint=True, destructiveHint=False, idempotentHint=True, openWorldHint=False),
)
def brewery_overview() -> types.CallToolResult:
    """Get a concise summary of Big Trees Brewing: counts, fermenters, kegs, low stock, equipment, and approved vendors."""
    init_db()
    with get_db() as conn:
        lib_cnt = conn.execute("SELECT COUNT(*) FROM library_recipes").fetchone()[0]
        rec_cnt = conn.execute("SELECT COUNT(*) FROM recipes WHERE status != 'archived'").fetchone()[0]
        inv_cats = {
            r["category"]: r["cnt"]
            for r in conn.execute("SELECT category, COUNT(*) AS cnt FROM inventory_items GROUP BY category").fetchall()
        }
        vessels = [
            {
                "vessel_code": r["vessel_code"],
                "type": r["vessel_type"],
                "name": r["name"],
                "status": r["status"],
                "tap_slot": r["tap_slot"],
            }
            for r in conn.execute("SELECT * FROM vessels ORDER BY vessel_type, vessel_code").fetchall()
        ]
        vendors = [
            {
                "id": r["id"],
                "priority_rank": r["priority_rank"],
                "name": r["name"],
                "website_url": r["website_url"],
                "platform_type": r["platform_type"],
            }
            for r in conn.execute("SELECT * FROM vendors ORDER BY priority_rank ASC, name ASC").fetchall()
        ]
        low_stock = [
            {
                "id": r["id"],
                "name": r["name"],
                "category": r["category"],
                "quantity": _format_qty_human(float(r["quantity"]), r["unit_kind"], r["category"]),
                "location": r["location_text"],
                "supplier_url": r["supplier_url"],
            }
            for r in conn.execute(
                """
                SELECT id, name, category, quantity, unit_kind, location_text, supplier_url
                FROM inventory_items
                WHERE reorder_threshold IS NOT NULL AND quantity <= reorder_threshold
                ORDER BY name ASC LIMIT 10
                """
            ).fetchall()
        ]

    return _ok(
        {
            "server_mode": "read_write" if is_writes_enabled() else "read_only",
            "counts": {
                "library_recipes": lib_cnt,
                "my_recipes": rec_cnt,
                "inventory_total": sum(inv_cats.values()),
                "inventory_by_category": inv_cats,
            },
            "approved_vendors": vendors,
            "vessels": vessels,
            "low_stock": low_stock,
        }
    )


@mcp.tool(
    title="Search Inventory",
    annotations=types.ToolAnnotations(readOnlyHint=True, destructiveHint=False, idempotentHint=True, openWorldHint=False),
)
def search_inventory(
    query: str = "",
    category: str = "all",
    location: str = "",
    low_stock_only: bool = False,
    limit: int = 25,
    offset: int = 0,
) -> types.CallToolResult:
    """Search brewery inventory (fermentables, hops, yeast, misc) with pagination, Lovibond °L, storage locations, and vendor URLs."""
    init_db()
    limit = max(1, min(100, limit))
    offset = max(0, offset)
    valid_cats = {"all", "fermentable", "hop", "yeast", "misc"}
    if category not in valid_cats:
        return _err(f"Invalid category '{category}'. Choose one of: {', '.join(sorted(valid_cats))}.")

    clauses: list[str] = []
    params: list[Any] = []
    if category != "all":
        clauses.append("category = ?")
        params.append(category)
    if location.strip():
        clauses.append("LOWER(location_text) LIKE ?")
        params.append(f"%{location.strip().lower()}%")
    if query.strip():
        like = f"%{query.strip().lower()}%"
        clauses.append("(LOWER(name) LIKE ? OR LOWER(manufacturer_brand) LIKE ? OR LOWER(supplier_name) LIKE ? OR LOWER(location_text) LIKE ?)")
        params.extend([like, like, like, like])
    if low_stock_only:
        clauses.append("reorder_threshold IS NOT NULL AND quantity <= reorder_threshold")

    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    with get_db() as conn:
        total = conn.execute(f"SELECT COUNT(*) FROM inventory_items {where}", params).fetchone()[0]
        rows = conn.execute(
            f"SELECT * FROM inventory_items {where} ORDER BY category ASC, name ASC LIMIT ? OFFSET ?",
            [*params, limit, offset],
        ).fetchall()

    items = []
    for r in rows:
        entry: dict[str, Any] = {
            "id": r["id"],
            "name": r["name"],
            "category": r["category"],
            "quantity": _format_qty_human(float(r["quantity"]), r["unit_kind"], r["category"]),
            "quantity_canonical": float(r["quantity"]),
            "unit_kind": r["unit_kind"],
            "location": r["location_text"],
            "supplier_name": r["supplier_name"],
            "supplier_url": r["supplier_url"],
        }
        if r["color_lovibond"] is not None:
            entry["color_lovibond"] = float(r["color_lovibond"])
        if r["alpha_acid_pct"] is not None:
            entry["alpha_acid_pct"] = float(r["alpha_acid_pct"])
        if r["attenuation_pct"] is not None:
            entry["attenuation_pct"] = float(r["attenuation_pct"])
        items.append(entry)

    return _ok(
        {
            "total": total,
            "returned": len(items),
            "offset": offset,
            "has_more": (offset + len(items)) < total,
            "next_offset": (offset + len(items)) if (offset + len(items)) < total else None,
            "items": items,
        }
    )


@mcp.tool(
    title="Get Inventory Item Details",
    annotations=types.ToolAnnotations(readOnlyHint=True, destructiveHint=False, idempotentHint=True, openWorldHint=False),
)
def get_inventory_item(item_id: str) -> types.CallToolResult:
    """Get complete vendor-scraped specifications, stock balance, storage location, and recent ledger transactions for an inventory item."""
    init_db()
    with get_db() as conn:
        row = conn.execute("SELECT * FROM inventory_items WHERE id = ?", (item_id,)).fetchone()
        if not row:
            return _err(f"Inventory item '{item_id}' not found. Call search_inventory to find valid item IDs.")
        txs = conn.execute(
            "SELECT transaction_type, delta_quantity, balance_after, notes, created_at FROM inventory_transactions WHERE inventory_item_id = ? ORDER BY created_at DESC LIMIT 10",
            (item_id,),
        ).fetchall()

    d = dict(row)
    d["pack_variants"] = json.loads(d.pop("pack_variants_json", "[]") or "[]")
    d["similar_varieties"] = json.loads(d.pop("similar_varieties_json", "[]") or "[]")
    d["quantity_display"] = _format_qty_human(float(d["quantity"]), d["unit_kind"], d["category"])
    d["recent_transactions"] = [dict(t) for t in txs]
    return _ok(d)


@mcp.tool(
    title="Search Approved Vendors",
    annotations=types.ToolAnnotations(readOnlyHint=True, destructiveHint=False, idempotentHint=True, openWorldHint=True),
)
async def search_approved_vendors(
    query: str,
    category: str = "",
    limit_per_vendor: int = 3,
) -> types.CallToolResult:
    """Search the user's approved homebrew vendors in priority order for ingredients and product links."""
    init_db()
    if len(query.strip()) < 2:
        return _err("Search query must be at least 2 characters.")
    vendors = _load_approved_vendors()
    if not vendors:
        return _err("No approved vendors are configured. Add vendors via manage_approved_vendors or the Equipment & Vendors page.")

    hits = await search_preferred_vendors(
        query.strip(),
        category=category.strip() or None,
        limit_per_vendor=max(1, min(5, limit_per_vendor)),
        approved_vendors=vendors,
    )
    return _ok(
        {
            "query": query.strip(),
            "approved_vendor_order": [f"#{v['priority_rank']} {v['name']}" for v in vendors],
            "count": len(hits),
            "results": [h.model_dump() for h in hits],
        }
    )


@mcp.tool(
    title="Search Recipe Library",
    annotations=types.ToolAnnotations(readOnlyHint=True, destructiveHint=False, idempotentHint=True, openWorldHint=False),
)
def search_recipe_library(
    query: str = "",
    source_type: str = "all",
    limit: int = 20,
    offset: int = 0,
) -> types.CallToolResult:
    """Search imported reference recipes in the Recipe Library (Brewfather, AHA, BeerXML, BeerJSON) with pagination."""
    init_db()
    limit = max(1, min(100, limit))
    offset = max(0, offset)

    clauses: list[str] = []
    params: list[Any] = []
    if query.strip():
        like = f"%{query.strip().lower()}%"
        clauses.append("(LOWER(name) LIKE ? OR LOWER(author) LIKE ? OR LOWER(style_name) LIKE ? OR LOWER(recipe_spec_json) LIKE ?)")
        params.extend([like, like, like, like])
    if source_type != "all":
        clauses.append("source_type = ?")
        params.append(source_type)

    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    with get_db() as conn:
        total = conn.execute(f"SELECT COUNT(*) FROM library_recipes {where}", params).fetchone()[0]
        rows = conn.execute(
            f"SELECT id, name, author, style_name, source_type, batch_size_ml, og, fg, abv_pct, ibu, color_srm FROM library_recipes {where} ORDER BY LOWER(name) ASC, name ASC LIMIT ? OFFSET ?",
            [*params, limit, offset],
        ).fetchall()
        promoted = {
            r["source_library_id"]
            for r in conn.execute("SELECT DISTINCT source_library_id FROM recipes WHERE source_library_id IS NOT NULL").fetchall()
        }

    items = [
        {
            "id": r["id"],
            "name": r["name"],
            "author": r["author"],
            "style": r["style_name"],
            "source_type": r["source_type"],
            "batch_gal": round(ml_to_gal(float(r["batch_size_ml"])), 2),
            "og": r["og"],
            "abv_pct": r["abv_pct"],
            "ibu": r["ibu"],
            "color_srm": r["color_srm"],
            "in_my_recipes": r["id"] in promoted,
        }
        for r in rows
    ]
    return _ok(
        {
            "total": total,
            "returned": len(items),
            "offset": offset,
            "has_more": (offset + len(items)) < total,
            "next_offset": (offset + len(items)) if (offset + len(items)) < total else None,
            "recipes": items,
        }
    )


@mcp.tool(
    title="List My Recipes",
    annotations=types.ToolAnnotations(readOnlyHint=True, destructiveHint=False, idempotentHint=True, openWorldHint=False),
)
def list_my_recipes(
    query: str = "",
    status: str = "all",
    limit: int = 20,
    offset: int = 0,
) -> types.CallToolResult:
    """List curated recipes selected to brew, including live inventory stock readiness for each recipe."""
    init_db()
    limit = max(1, min(100, limit))
    offset = max(0, offset)

    clauses: list[str] = []
    params: list[Any] = []
    if query.strip():
        like = f"%{query.strip().lower()}%"
        clauses.append("(LOWER(name) LIKE ? OR LOWER(style_name) LIKE ?)")
        params.extend([like, like])
    if status != "all":
        clauses.append("status = ?")
        params.append(status)

    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    with get_db() as conn:
        total = conn.execute(f"SELECT COUNT(*) FROM recipes {where}", params).fetchone()[0]
        rows = conn.execute(
            f"SELECT * FROM recipes {where} ORDER BY LOWER(name) ASC, name ASC LIMIT ? OFFSET ?",
            [*params, limit, offset],
        ).fetchall()
        items = []
        for r in rows:
            spec = RecipeSpec(**json.loads(r["recipe_spec_json"]))
            readiness = _compute_stock_readiness(conn, spec)
            items.append(
                {
                    "id": r["id"],
                    "name": r["name"],
                    "style": r["style_name"],
                    "status": r["status"],
                    "batch_gal": round(ml_to_gal(float(r["batch_size_ml"])), 2),
                    "og": r["og"],
                    "fg": r["fg"],
                    "abv_pct": r["abv_pct"],
                    "ibu": r["ibu"],
                    "color_srm": r["color_srm"],
                    "stock_readiness": readiness.model_dump(),
                }
            )

    return _ok(
        {
            "total": total,
            "returned": len(items),
            "offset": offset,
            "has_more": (offset + len(items)) < total,
            "next_offset": (offset + len(items)) if (offset + len(items)) < total else None,
            "recipes": items,
        }
    )


@mcp.tool(
    title="Get Recipe Details & Brew-Day Water Plan",
    annotations=types.ToolAnnotations(readOnlyHint=True, destructiveHint=False, idempotentHint=True, openWorldHint=False),
)
def get_recipe_details(recipe_id: str, source: str = "recipes") -> types.CallToolResult:
    """Get full ingredients, mash/fermentation steps, and calculated BrewZilla water/strike temp plan for a recipe."""
    init_db()
    if source not in ("recipes", "library"):
        return _err("Parameter 'source' must be 'recipes' or 'library'.")

    table = "recipes" if source == "recipes" else "library_recipes"
    with get_db() as conn:
        row = conn.execute(f"SELECT * FROM {table} WHERE id = ?", (recipe_id,)).fetchone()
        if not row:
            return _err(f"Recipe '{recipe_id}' not found in '{source}'.")
        eq = _get_equipment_dict(conn, row["equipment_profile_id"] if source == "recipes" else None)
        water_eq, is_custom = load_water_equations_settings(conn)

    eq = apply_water_equations_to_equipment(eq, water_eq, is_custom)
    spec_dict = json.loads(row["recipe_spec_json"])
    eq["batch_size_ml"] = float(row["batch_size_ml"])
    eq["brewhouse_efficiency_pct"] = float(row["efficiency_pct"])
    summary = calculate_recipe_summary(
        spec_dict,
        batch_size_ml=float(row["batch_size_ml"]),
        efficiency_pct=float(row["efficiency_pct"]),
        boil_off_rate_ml_hr=float(eq["boil_off_rate_ml_hr"]),
        trub_chiller_loss_ml=float(eq["trub_chiller_loss_ml"]),
    )
    water = calculate_water_and_mash(
        spec_dict,
        eq,
        grain_temp_c=water_eq.grain_temp_c,
        strike_temp_constant=water_eq.strike_temp_constant,
    )

    return _ok(
        {
            "id": row["id"],
            "source": source,
            "name": row["name"],
            "style": row["style_name"],
            "batch_gal": round(ml_to_gal(float(row["batch_size_ml"])), 2),
            "boil_time_min": row["boil_time_min"],
            "efficiency_pct": row["efficiency_pct"],
            "specs": {
                "og": summary.og,
                "fg": summary.fg,
                "abv_pct": summary.abv_pct,
                "ibu": summary.ibu,
                "color_srm": summary.color_srm,
                "bu_gu_ratio": summary.bu_gu_ratio,
                "pre_boil_gravity": summary.pre_boil_gravity,
            },
            "water_plan": {
                "equipment": eq.get("name", "Default"),
                "strike_water_gal": round(ml_to_gal(water.strike_water_ml), 2),
                "strike_water_temp_f": round(c_to_f(water.strike_water_temp_c), 1),
                "sparge_water_gal": round(ml_to_gal(water.sparge_water_ml), 2),
                "sparge_water_temp_f": round(c_to_f(water.sparge_water_temp_c), 1),
                "total_water_gal": round(ml_to_gal(water.total_water_ml), 2),
                "pre_boil_vol_gal": round(ml_to_gal(water.pre_boil_volume_ml), 2),
            },
            "ingredients": {
                "fermentables": spec_dict.get("fermentables", []),
                "hops": spec_dict.get("hops", []),
                "yeasts": spec_dict.get("yeasts", []),
                "miscs": spec_dict.get("miscs", []),
            },
            "mash_steps": spec_dict.get("mash_steps", []),
            "fermentation_steps": spec_dict.get("fermentation_steps", []),
            **({"write_up": row["write_up"]} if source == "recipes" else {}),
            "notes": row["notes"],
        }
    )


@mcp.tool(
    title="Preview Library Recipe Ingredient Conversion",
    annotations=types.ToolAnnotations(readOnlyHint=True, destructiveHint=False, idempotentHint=True, openWorldHint=True),
)
async def check_recipe_inventory_conversion(
    library_recipe_id: str,
    skip_vendor_search: bool = False,
) -> types.CallToolResult:
    """Match a Library recipe's text ingredients against Inventory, recommending close substitutes and approved vendor links for missing items."""
    init_db()
    with get_db() as conn:
        lib = conn.execute("SELECT * FROM library_recipes WHERE id = ?", (library_recipe_id,)).fetchone()
        if not lib:
            return _err(f"Library recipe '{library_recipe_id}' not found. Call search_recipe_library first.")
        inv_rows = conn.execute("SELECT * FROM inventory_items ORDER BY category ASC, name ASC").fetchall()
        vendor_rows = conn.execute("SELECT * FROM vendors ORDER BY priority_rank ASC, name ASC").fetchall()

    inventory_dicts: list[dict[str, Any]] = []
    for r in inv_rows:
        d = dict(r)
        d["similar_varieties"] = json.loads(d.get("similar_varieties_json") or "[]")
        inventory_dicts.append(d)

    preview = await convert_library_recipe_ingredients(
        library_recipe_id=library_recipe_id,
        recipe_name=lib["name"],
        recipe_spec=json.loads(lib["recipe_spec_json"]),
        inventory_items=inventory_dicts,
        approved_vendors=[dict(r) for r in vendor_rows],
        skip_vendor_search=skip_vendor_search,
    )
    return _ok(preview.model_dump())


# ---------------------------------------------------------------------------
# WRITE WORKFLOW TOOLS (SERVER-SIDE GATED BY --allow-writes / ENV VAR)
# ---------------------------------------------------------------------------

@mcp.tool(
    title="Add Inventory Item From Approved Vendor URL",
    annotations=types.ToolAnnotations(readOnlyHint=False, destructiveHint=False, idempotentHint=True, openWorldHint=True),
)
async def add_inventory_from_vendor_url(
    url: str,
    quantity: float = 0.0,
    unit: str = "canonical",
    location_text: str = "",
) -> types.CallToolResult:
    """Add an ingredient to Inventory from an Approved Vendor product URL (supports link-only Qty 0 and blank location). Unit may be 'lb', 'oz', 'kg', 'g', 'pkg', or 'canonical'."""
    init_db()
    denied = _require_writes("add_inventory_from_vendor_url")
    if denied:
        return denied

    approved = _load_approved_vendors()
    try:
        canonical_url, _vendor = validate_allowed_vendor_url(url, approved_vendors=approved)
    except ValueError as exc:
        return _err(str(exc))

    with get_db() as conn:
        existing = conn.execute("SELECT * FROM inventory_items WHERE supplier_url = ?", (canonical_url,)).fetchone()
        if existing:
            return _ok(
                {
                    "status": "already_exists",
                    "id": existing["id"],
                    "name": existing["name"],
                    "category": existing["category"],
                    "quantity": _format_qty_human(float(existing["quantity"]), existing["unit_kind"], existing["category"]),
                    "location": existing["location_text"],
                    "supplier_url": existing["supplier_url"],
                }
            )

    try:
        preview = await fetch_supplier_product(canonical_url, approved_vendors=approved, enforce_allowed_vendors=True)
    except Exception as exc:
        return _err(f"Could not fetch product specs from '{canonical_url}': {exc}")

    qty_canonical = max(0.0, _convert_input_qty(quantity, unit, preview.unit_kind, preview.category))
    payload = _preview_to_inventory_in(preview, quantity=qty_canonical, location_text=location_text)
    with get_db() as conn:
        iid = _insert_inventory_record(conn, payload, canonical_url)
        row = conn.execute("SELECT * FROM inventory_items WHERE id = ?", (iid,)).fetchone()

    return _ok(
        {
            "status": "created",
            "id": row["id"],
            "name": row["name"],
            "category": row["category"],
            "color_lovibond": row["color_lovibond"],
            "alpha_acid_pct": row["alpha_acid_pct"],
            "attenuation_pct": row["attenuation_pct"],
            "quantity": _format_qty_human(float(row["quantity"]), row["unit_kind"], row["category"]),
            "location": row["location_text"],
            "supplier_name": row["supplier_name"],
            "supplier_url": row["supplier_url"],
        }
    )


@mcp.tool(
    title="Update Inventory Stock & Storage Location",
    annotations=types.ToolAnnotations(readOnlyHint=False, destructiveHint=False, idempotentHint=False, openWorldHint=False),
)
def update_inventory_stock_and_location(
    item_id: str,
    quantity_mode: str = "unchanged",
    quantity_value: float = 0.0,
    unit: str = "canonical",
    update_location: bool = False,
    location_text: str = "",
    notes: str = "",
) -> types.CallToolResult:
    """Update ONLY user-editable inventory fields: quantity_mode ('unchanged', 'set', or 'delta') with quantity_value + unit ('lb','oz','kg','g','pkg','canonical'), and/or freeform location_text (set update_location=true)."""
    init_db()
    denied = _require_writes("update_inventory_stock_and_location")
    if denied:
        return denied

    mode = quantity_mode.strip().lower()
    if mode not in ("unchanged", "set", "delta"):
        return _err("quantity_mode must be 'unchanged', 'set', or 'delta'.")
    if mode == "unchanged" and not update_location:
        return _err("Nothing to update. Set quantity_mode to 'set' or 'delta', or set update_location=true with location_text.")

    now = utc_now()
    with get_db() as conn:
        row = conn.execute("SELECT * FROM inventory_items WHERE id = ?", (item_id,)).fetchone()
        if not row:
            return _err(f"Inventory item '{item_id}' not found. Call search_inventory to find valid item IDs.")

        old_qty = float(row["quantity"])
        new_qty = old_qty
        if mode == "set":
            new_qty = max(0.0, _convert_input_qty(quantity_value, unit, row["unit_kind"], row["category"]))
        elif mode == "delta":
            delta_c = _convert_input_qty(quantity_value, unit, row["unit_kind"], row["category"])
            new_qty = max(0.0, old_qty + delta_c)

        delta = round(new_qty - old_qty, 4)
        new_loc = location_text.strip() if update_location else row["location_text"]
        loc_id = None

        conn.execute(
            "UPDATE inventory_items SET quantity = ?, location_id = ?, location_text = ?, updated_at = ? WHERE id = ?",
            (round(new_qty, 4), loc_id, new_loc, now, item_id),
        )
        if abs(delta) > 1e-6:
            conn.execute(
                """
                INSERT INTO inventory_transactions (
                    id, inventory_item_id, transaction_type, delta_quantity, balance_after, notes, created_at
                ) VALUES (?, ?, 'manual_adjust', ?, ?, ?, ?)
                """,
                (new_id(), item_id, delta, round(new_qty, 4), notes or "Updated via Carson MCP", now),
            )
        from carson.engine.batch_service import sync_batch_readiness_for_schedule

        sync_batch_readiness_for_schedule(conn)
        updated = conn.execute("SELECT * FROM inventory_items WHERE id = ?", (item_id,)).fetchone()

    return _ok(
        {
            "id": updated["id"],
            "name": updated["name"],
            "quantity": _format_qty_human(float(updated["quantity"]), updated["unit_kind"], updated["category"]),
            "quantity_canonical": float(updated["quantity"]),
            "location": updated["location_text"],
            "delta_canonical": delta,
        }
    )


@mcp.tool(
    title="Manage Approved Vendors",
    annotations=types.ToolAnnotations(readOnlyHint=False, destructiveHint=True, idempotentHint=False, openWorldHint=False),
)
def manage_approved_vendors(
    action: str,
    name: str = "",
    website_url: str = "",
    platform_type: str = "shopify",
    search_url_template: str = "",
    vendor_id: str = "",
    priority_rank: int = 0,
) -> types.CallToolResult:
    """List, add, delete, or reprioritize Approved Vendors ('list', 'add', 'delete', 'set_priority'). 'list' works in read-only mode."""
    init_db()
    act = action.strip().lower()
    if act == "list":
        return _ok({"vendors": _load_approved_vendors()})

    denied = _require_writes(f"manage_approved_vendors({act})")
    if denied:
        return denied

    if act == "add":
        if not name.strip() or not website_url.strip():
            return _err("Both 'name' and 'website_url' are required when action='add'.")
        if platform_type not in ("shopify", "odoo", "custom"):
            return _err("platform_type must be 'shopify', 'odoo', or 'custom'.")
        website = website_url.strip().rstrip("/")
        if not website.startswith(("http://", "https://")):
            website = f"https://{website}"
        tmpl = search_url_template.strip()
        if not tmpl:
            if platform_type == "shopify":
                tmpl = f"{website}/search?q={{query}}"
            elif platform_type == "odoo":
                tmpl = f"{website}/shop?search={{query}}"
        vid = new_id()
        try:
            with get_db() as conn:
                rank = priority_rank
                if rank <= 0:
                    max_r = conn.execute("SELECT COALESCE(MAX(priority_rank), 0) FROM vendors").fetchone()[0]
                    rank = int(max_r) + 1
                conn.execute(
                    "INSERT INTO vendors (id, name, priority_rank, website_url, search_url_template, platform_type, notes) VALUES (?, ?, ?, ?, ?, ?, '')",
                    (vid, name.strip(), rank, website, tmpl, platform_type),
                )
        except Exception as exc:
            return _err(f"Could not add vendor '{name}': {exc}")
        return _ok({"status": "added", "vendor_id": vid, "vendors": _load_approved_vendors()})

    if act == "delete":
        if not vendor_id.strip():
            return _err("'vendor_id' is required when action='delete'. Call manage_approved_vendors(action='list') first.")
        with get_db() as conn:
            cur = conn.execute("DELETE FROM vendors WHERE id = ?", (vendor_id.strip(),))
            if cur.rowcount == 0:
                return _err(f"Vendor '{vendor_id}' not found.")
        return _ok({"status": "deleted", "vendors": _load_approved_vendors()})

    if act == "set_priority":
        if not vendor_id.strip() or priority_rank < 1:
            return _err("Both 'vendor_id' and 'priority_rank' (>= 1) are required when action='set_priority'.")
        with get_db() as conn:
            rows = conn.execute("SELECT id FROM vendors ORDER BY priority_rank ASC, name ASC").fetchall()
            ids = [r["id"] for r in rows]
            if vendor_id.strip() not in ids:
                return _err(f"Vendor '{vendor_id}' not found.")
            ids.remove(vendor_id.strip())
            insert_at = min(len(ids), max(0, priority_rank - 1))
            ids.insert(insert_at, vendor_id.strip())
            for idx, vid in enumerate(ids, start=1):
                conn.execute("UPDATE vendors SET priority_rank = ? WHERE id = ?", (idx, vid))
        return _ok({"status": "reordered", "vendors": _load_approved_vendors()})

    return _err(f"Unknown action '{action}'. Supported actions: 'list', 'add', 'delete', 'set_priority'.")


def main() -> None:
    global _ALLOW_WRITES
    parser = argparse.ArgumentParser(description="Carson MCP Server (Big Trees Brewing)")
    parser.add_argument(
        "--allow-writes",
        action="store_true",
        help="Enable write tools (default: least-privilege read-only mode).",
    )
    parser.add_argument(
        "--transport",
        choices=["stdio", "streamable-http"],
        default="stdio",
        help="MCP transport protocol (default: stdio).",
    )
    args = parser.parse_args()
    if args.allow_writes:
        _ALLOW_WRITES = True

    init_db()
    mcp.run(transport=args.transport)


if __name__ == "__main__":
    main()
