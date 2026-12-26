from __future__ import annotations

import asyncio
import html
import json
import os
import re
import shutil
import sqlite3
import time
from dataclasses import dataclass
from typing import Any, AsyncIterator

from carson.engine.units import (
    c_to_f,
    g_to_kg,
    g_to_oz,
    has_sufficient_stock,
    ml_to_gal,
    ml_to_l,
    normalize_ingredient_name,
)

DEFAULT_ASK_TIMEOUT_SEC = 120.0
COMPACT_LIBRARY_THRESHOLD = 60


class AskCarsonUnavailableError(RuntimeError):
    """Raised when Antigravity (agy) is disabled or cannot be located."""


class AskCarsonExecutionError(RuntimeError):
    """Raised when Antigravity (agy) fails or times out."""


@dataclass
class BreweryContextResult:
    text: str
    counts: dict[str, int]
    focus_label: str | None = None


def resolve_agy_binary() -> tuple[str | None, str | None]:
    """Return (binary_path, error_message) for the local Antigravity CLI."""
    if os.environ.get("CARSON_DISABLE_AGY") == "1":
        return None, "Antigravity (agy) is disabled by CARSON_DISABLE_AGY=1."

    configured = (os.environ.get("CARSON_AGY_BIN") or "").strip()
    if configured:
        if os.path.isfile(configured) and os.access(configured, os.X_OK):
            return configured, None
        return None, f"Configured CARSON_AGY_BIN not executable: {configured}"

    found = shutil.which("agy")
    if found:
        return found, None

    # Fallback check in common user install paths when launched via launchd
    home_bin = os.path.expanduser("~/.local/bin/agy")
    if os.path.isfile(home_bin) and os.access(home_bin, os.X_OK):
        return home_bin, None

    return None, "Antigravity CLI ('agy') was not found on PATH. Install or set CARSON_AGY_BIN."


def get_context_counts(conn: sqlite3.Connection) -> dict[str, int]:
    recipes = int(conn.execute("SELECT COUNT(*) FROM recipes").fetchone()[0])
    inventory = int(conn.execute("SELECT COUNT(*) FROM inventory_items").fetchone()[0])
    library = int(conn.execute("SELECT COUNT(*) FROM library_recipes").fetchone()[0])
    active_batches = int(
        conn.execute(
            "SELECT COUNT(*) FROM batches WHERE status IN ('scheduled', 'prepped', 'brewing', 'fermenting', 'serving')"
        ).fetchone()[0]
    )
    return {
        "recipes": recipes,
        "inventory": inventory,
        "library": library,
        "active_batches": active_batches,
    }


import html

def _clean_snippet(raw: Any, max_len: int = 120) -> str:
    text = html.unescape(str(raw or ""))
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) > max_len:
        text = text[: max_len - 1].rstrip() + "…"
    return text

def _load_json(raw: str | None, default: Any) -> Any:
    if not raw:
        return default
    try:
        return json.loads(raw)
    except Exception:
        return default


def _load_unit_prefs(conn: sqlite3.Connection) -> dict[str, str]:
    row = conn.execute("SELECT value_json FROM app_settings WHERE key = 'units'").fetchone()
    raw = _load_json(row["value_json"], {}) if row else {}
    return {
        "unit_system": str(raw.get("unit_system") or "imperial"),
        "hop_unit": str(raw.get("hop_unit") or "oz"),
        "color_unit": str(raw.get("color_unit") or "lovibond"),
    }


def _format_weight(grams: float, category: str, prefs: dict[str, str]) -> str:
    g = float(grams or 0.0)
    unit_system = prefs.get("unit_system", "imperial")
    hop_unit = prefs.get("hop_unit", "oz")

    if category == "hop":
        if unit_system == "metric" or hop_unit == "g":
            return f"{g:.0f} g" if abs(g - round(g)) < 0.05 else f"{g:.1f} g"
        oz = round(g_to_oz(g), 2)
        return f"{oz:g} oz"

    if unit_system == "metric":
        if g >= 1000.0:
            return f"{g_to_kg(g):.2f} kg"
        return f"{g:.0f} g"

    # US Imperial with exact 16 oz -> 1 lb rollover
    total_oz = g_to_oz(g)
    if total_oz < 0.005:
        return "0 oz"
    whole_lb = int(total_oz // 16.0)
    rem_oz = round(total_oz - (whole_lb * 16.0), 1)
    if rem_oz >= 16.0:
        whole_lb += 1
        rem_oz = 0.0
    if whole_lb > 0 and rem_oz > 0:
        return f"{whole_lb} lb {rem_oz:g} oz"
    if whole_lb > 0:
        return f"{whole_lb} lb"
    return f"{rem_oz:g} oz"


def _format_volume(ml: float | None, prefs: dict[str, str]) -> str:
    if ml is None:
        return "?"
    if prefs.get("unit_system") == "metric":
        return f"{ml_to_l(float(ml)):.1f} L"
    return f"{ml_to_gal(float(ml)):.2f} gal"


def _format_temp(temp_c: float | None, prefs: dict[str, str]) -> str:
    if temp_c is None:
        return "?"
    if prefs.get("unit_system") == "metric":
        return f"{float(temp_c):.1f}°C"
    return f"{c_to_f(float(temp_c)):.0f}°F"


def _format_inv_qty(qty: float, unit_kind: str, category: str, prefs: dict[str, str]) -> str:
    q = float(qty or 0.0)
    if unit_kind == "mass_g":
        return _format_weight(q, category, prefs)
    if unit_kind == "volume_ml":
        return _format_volume(q, prefs)
    unit_label = "pkg" if category == "yeast" else "ea"
    if abs(q - round(q)) < 0.01:
        return f"{int(round(q))} {unit_label}"
    return f"{q:.2f} {unit_label}"


def _format_hop_oz_or_g(grams: float, prefs: dict[str, str]) -> str:
    g = float(grams or 0.0)
    if prefs.get("unit_system") == "metric" or prefs.get("hop_unit") == "g":
        return f"{g:g} g"
    oz = round(g_to_oz(g), 2)
    return f"{oz:g} oz"


def _format_recipe_ingredients_lines(
    spec: dict[str, Any],
    prefs: dict[str, str],
    *,
    inventory_by_id: dict[str, dict[str, Any]] | None = None,
    inventory_by_norm: dict[str, dict[str, Any]] | None = None,
    include_stock_status: bool = False,
) -> list[str]:
    lines: list[str] = []

    def _stock_tag(inv_id: str | None, name: str, needed_qty: float, unit_kind: str, cat: str) -> str:
        if not include_stock_status:
            return ""
        item = None
        if inv_id and inventory_by_id:
            item = inventory_by_id.get(inv_id)
        if item is None and inventory_by_norm:
            item = inventory_by_norm.get(normalize_ingredient_name(name))
        if not item:
            return " [NOT IN INVENTORY]"
        have = float(item.get("quantity") or 0.0)
        have_str = _format_inv_qty(have, str(item.get("unit_kind") or unit_kind), cat, prefs)
        loc = (item.get("location_text") or "").strip()
        loc_str = f" @ {loc}" if loc else ""
        if have <= 0:
            return f" [OUT OF STOCK: {have_str}{loc_str}]"
        if not has_sufficient_stock(have, needed_qty, str(item.get("unit_kind") or unit_kind)):
            return f" [SHORT: have {have_str}{loc_str}]"
        return f" [IN STOCK: {have_str}{loc_str}]"

    ferms = spec.get("fermentables") or []
    if ferms:
        parts = []
        for f in ferms:
            amt = _format_weight(float(f.get("amount_g") or 0.0), "fermentable", prefs)
            lov = f.get("color_lovibond")
            lov_s = f" ({float(lov):g}°L)" if lov is not None else ""
            tag = _stock_tag(f.get("inventory_item_id"), str(f.get("name") or ""), float(f.get("amount_g") or 0.0), "mass_g", "fermentable")
            parts.append(f"{f.get('name', '?')} {amt}{lov_s}{tag}")
        lines.append("  Fermentables: " + "; ".join(parts))

    hops = spec.get("hops") or []
    if hops:
        parts = []
        for h in hops:
            amt = _format_hop_oz_or_g(float(h.get("amount_g") or 0.0), prefs)
            aa = h.get("alpha_acid_pct")
            aa_s = f" {float(aa):g}% AA" if aa is not None else ""
            use = h.get("use") or "boil"
            t = h.get("time_min")
            t_s = f" @ {int(t)} min" if t is not None and use != "dry_hop" else (f" ({int(h['time_days'])}d)" if h.get("time_days") else "")
            tag = _stock_tag(h.get("inventory_item_id"), str(h.get("name") or ""), float(h.get("amount_g") or 0.0), "mass_g", "hop")
            parts.append(f"{h.get('name', '?')} {amt}{aa_s} [{use}{t_s}]{tag}")
        lines.append("  Hops: " + "; ".join(parts))

    yeasts = spec.get("yeasts") or []
    if yeasts:
        parts = []
        for y in yeasts:
            amt = float(y.get("amount") or 1.0)
            unit = y.get("unit") or "pkg"
            lab = f" ({y.get('lab')})" if y.get("lab") else ""
            tag = _stock_tag(y.get("inventory_item_id"), str(y.get("name") or ""), amt, "count", "yeast")
            parts.append(f"{y.get('name', '?')}{lab} x{amt:g} {unit}{tag}")
        lines.append("  Yeast: " + "; ".join(parts))

    miscs = spec.get("miscs") or []
    if miscs:
        parts = []
        for m in miscs:
            amt = float(m.get("amount") or 0.0)
            unit = m.get("unit") or ""
            use = m.get("use") or ""
            use_s = f" [{use}]" if use else ""
            parts.append(f"{m.get('name', '?')} {amt:g} {unit}{use_s}".strip())
        lines.append("  Misc: " + "; ".join(parts))

    mash_steps = spec.get("mash_steps") or []
    if mash_steps:
        m_parts = [
            f"{s.get('name', 'Mash')} {_format_temp(s.get('temp_c'), prefs)}/{int(s.get('duration_min') or 60)}m"
            for s in mash_steps[:4]
        ]
        lines.append("  Mash: " + " -> ".join(m_parts))

    ferm_steps = spec.get("fermentation_steps") or []
    if ferm_steps:
        f_parts = [
            f"{s.get('name', 'Primary')} {_format_temp(s.get('temp_c'), prefs)}/{int(s.get('duration_days') or 14)}d"
            for s in ferm_steps[:4]
        ]
        lines.append("  Fermentation: " + " -> ".join(f_parts))

    return lines


def _format_specs_header(row: sqlite3.Row, prefs: dict[str, str]) -> str:
    vol = _format_volume(row["batch_size_ml"], prefs)
    og = f"OG {float(row['og']):.3f}" if row["og"] else "OG ?"
    fg = f"FG {float(row['fg']):.3f}" if row["fg"] else "FG ?"
    abv = f"ABV {float(row['abv_pct']):.1f}%" if row["abv_pct"] is not None else "ABV ?"
    ibu = f"IBU {float(row['ibu']):.0f}" if row["ibu"] is not None else "IBU ?"
    srm = f"SRM {float(row['color_srm']):.1f}" if row["color_srm"] is not None else "SRM ?"
    style = (row["style_name"] or "").strip() or "Unspecified Style"
    return f"{style} | {vol} | {og} | {fg} | {abv} | {ibu} | {srm}"


def _extract_keywords(text: str) -> set[str]:
    stop = {
        "what", "which", "with", "from", "have", "that", "this", "into", "about", "could",
        "would", "should", "there", "their", "beer", "brew", "brewing", "recipe", "recipes",
        "ingredient", "ingredients", "inventory", "library", "carson", "please", "need", "want",
        "make", "some", "good", "best", "using", "used", "instead", "substitute", "alternate",
    }
    words = {w for w in re.findall(r"[a-z0-9]{3,}", text.lower()) if w not in stop}
    return words


def build_brewery_context_snapshot(
    conn: sqlite3.Connection,
    *,
    user_question: str = "",
    focus_source: str | None = None,
    focus_recipe_id: str | None = None,
) -> BreweryContextResult:
    """Build a fresh, read-only brewery snapshot covering My Recipes, Inventory, and Recipe Library."""
    prefs = _load_unit_prefs(conn)
    counts = get_context_counts(conn)

    brewery_row = conn.execute("SELECT value_json FROM app_settings WHERE key = 'brewery'").fetchone()
    brewery_cfg = _load_json(brewery_row["value_json"], {}) if brewery_row else {}
    brewery_name = str(brewery_cfg.get("name") or "Big Trees Brewing")

    eq_rows = conn.execute(
        "SELECT name, batch_size_ml, brewhouse_efficiency_pct, mash_efficiency_pct, boil_off_rate_ml_hr, is_default FROM equipment_profiles ORDER BY is_default DESC, name ASC"
    ).fetchall()
    vendor_rows = conn.execute(
        "SELECT name, priority_rank, website_url FROM vendors ORDER BY priority_rank ASC, name ASC"
    ).fetchall()

    inv_rows = conn.execute(
        "SELECT * FROM inventory_items ORDER BY category ASC, LOWER(name) ASC"
    ).fetchall()
    recipe_rows = conn.execute(
        "SELECT * FROM recipes ORDER BY LOWER(name) ASC"
    ).fetchall()
    library_rows = conn.execute(
        "SELECT * FROM library_recipes ORDER BY LOWER(name) ASC"
    ).fetchall()
    batch_rows = conn.execute(
        """
        SELECT batch_number, name, status, scheduled_brew_date, brewed_at,
               fermenter_code_snapshot, keg_code_snapshot, target_og, actual_og, actual_fg
        FROM batches
        WHERE status IN ('scheduled', 'prepped', 'brewing', 'fermenting', 'serving')
        ORDER BY COALESCE(scheduled_brew_date, brewed_at, created_at) ASC
        LIMIT 25
        """
    ).fetchall()

    inventory_by_id: dict[str, dict[str, Any]] = {}
    inventory_by_norm: dict[str, dict[str, Any]] = {}
    for r in inv_rows:
        d = dict(r)
        inventory_by_id[d["id"]] = d
        inventory_by_norm[d["normalized_name"]] = d

    sections: list[str] = []

    # 1. Brewhouse header
    eq_summary = ", ".join(
        f"{r['name']} ({_format_volume(r['batch_size_ml'], prefs)}, {float(r['brewhouse_efficiency_pct'] or 75):.0f}% BH / {float(r['mash_efficiency_pct'] or 85):.0f}% mash eff)"
        for r in eq_rows
    ) or "BrewZilla 65L"
    vendor_summary = " > ".join(
        f"#{int(r['priority_rank'])} {r['name']}" for r in vendor_rows
    ) or "MoreBeer > Williams Brewing > Great Fermentations"
    sections.append(
        "\n".join(
            [
                f"=== BREWHOUSE PROFILE ({brewery_name}) ===",
                f"Display Units: system={prefs['unit_system']}, hops={prefs['hop_unit']}, color={prefs['color_unit']}",
                f"Equipment: {eq_summary}",
                f"Approved Vendors (priority order): {vendor_summary}",
                f"Catalog Totals: {counts['recipes']} My Recipes | {counts['inventory']} Inventory Items | {counts['library']} Library Recipes | {counts['active_batches']} Active/Scheduled Batches",
            ]
        )
    )

    # 2. Optional Focused Recipe pinned at top with live inventory check
    focus_label: str | None = None
    if focus_source and focus_recipe_id:
        table = "recipes" if focus_source == "recipe" else "library_recipes"
        frow = conn.execute(f"SELECT * FROM {table} WHERE id = ?", (focus_recipe_id,)).fetchone()
        if frow:
            origin = "My Recipes" if focus_source == "recipe" else "Recipe Library"
            focus_label = f"{frow['name']} ({origin})"
            fspec = _load_json(frow["recipe_spec_json"], {})
            flines = [
                f"=== FOCUSED RECIPE ({origin}): {frow['name']} ===",
                f"Specs: {_format_specs_header(frow, prefs)}",
            ]
            flines.extend(
                _format_recipe_ingredients_lines(
                    fspec,
                    prefs,
                    inventory_by_id=inventory_by_id,
                    inventory_by_norm=inventory_by_norm,
                    include_stock_status=True,
                )
            )
            if (frow["notes"] or "").strip():
                flines.append(f"  Notes: {frow['notes'].strip()[:400]}")
            sections.append("\n".join(flines))

    # 3. Full Inventory grouped by category
    inv_lines = ["=== INVENTORY (ON-HAND & CATALOG) ==="]
    by_cat: dict[str, list[sqlite3.Row]] = {"fermentable": [], "hop": [], "yeast": [], "misc": []}
    for r in inv_rows:
        by_cat.setdefault(str(r["category"]), []).append(r)

    cat_titles = [
        ("fermentable", "Fermentables"),
        ("hop", "Hops"),
        ("yeast", "Yeast"),
        ("misc", "Misc / Finings / Water Salts"),
    ]
    for cat_key, title in cat_titles:
        items = by_cat.get(cat_key) or []
        inv_lines.append(f"\n[{title} ({len(items)})]")
        if not items:
            inv_lines.append("  (none)")
            continue
        for r in items:
            qty = float(r["quantity"] or 0.0)
            qty_s = _format_inv_qty(qty, str(r["unit_kind"]), cat_key, prefs)
            stock_flag = "OUT OF STOCK" if qty <= 0 else f"On hand: {qty_s}"
            extras: list[str] = []
            if cat_key == "fermentable":
                if r["color_lovibond"] is not None:
                    extras.append(f"{float(r['color_lovibond']):g}°L")
                if r["maltster"]:
                    extras.append(str(r["maltster"]))
                if r["fermentable_type"]:
                    extras.append(str(r["fermentable_type"]))
                if r["max_usage_pct"] is not None:
                    extras.append(f"max {float(r['max_usage_pct']):g}%")
            elif cat_key == "hop":
                if r["alpha_acid_pct"] is not None:
                    extras.append(f"{float(r['alpha_acid_pct']):g}% AA")
                if r["hop_form"]:
                    extras.append(str(r["hop_form"]))
                if r["crop_year"]:
                    extras.append(str(r["crop_year"]))
                similar = _load_json(r["similar_varieties_json"], [])
                if isinstance(similar, list) and similar:
                    extras.append("similar: " + ", ".join(str(x) for x in similar[:5]))
            elif cat_key == "yeast":
                lab_code = " ".join(x for x in [r["yeast_lab"], r["yeast_code"]] if x)
                if lab_code:
                    extras.append(lab_code)
                if r["yeast_form"]:
                    extras.append(str(r["yeast_form"]))
                if r["attenuation_pct"] is not None:
                    extras.append(f"{float(r['attenuation_pct']):g}% atten")
                if r["ferm_temp_min_c"] is not None and r["ferm_temp_max_c"] is not None:
                    extras.append(
                        f"{_format_temp(r['ferm_temp_min_c'], prefs)}-{_format_temp(r['ferm_temp_max_c'], prefs)}"
                    )
            if r["location_text"]:
                extras.append(f"Loc: {r['location_text']}")
            if r["supplier_name"]:
                extras.append(f"Vendor: {r['supplier_name']}")
            if r["flavor_notes"]:
                cleaned = _clean_snippet(r["flavor_notes"], 120)
                if cleaned:
                    extras.append(f"Flavor: {cleaned}")
            extra_s = f" | {', '.join(extras)}" if extras else ""
            inv_lines.append(f"- {r['name']} — {stock_flag}{extra_s}")
    sections.append("\n".join(inv_lines))

    # 4. My Recipes (always full detail)
    rec_lines = [f"=== MY RECIPES ({len(recipe_rows)}) ==="]
    if not recipe_rows:
        rec_lines.append("(no recipes in My Recipes yet)")
    for r in recipe_rows:
        spec = _load_json(r["recipe_spec_json"], {})
        rec_lines.append(f"- {r['name']} | {_format_specs_header(r, prefs)}")
        rec_lines.extend(_format_recipe_ingredients_lines(spec, prefs))
        if (r["notes"] or "").strip():
            rec_lines.append(f"  Notes: {r['notes'].strip()[:200]}")
    sections.append("\n".join(rec_lines))

    # 5. Recipe Library (full detail when <= threshold or matched by question keywords)
    lib_lines = [f"=== RECIPE LIBRARY ({len(library_rows)}) ==="]
    if not library_rows:
        lib_lines.append("(no recipes in Recipe Library yet)")
    compact_mode = len(library_rows) > COMPACT_LIBRARY_THRESHOLD
    keywords = _extract_keywords(user_question) if compact_mode else set()

    for r in library_rows:
        spec = _load_json(r["recipe_spec_json"], {})
        src = str(r["source_type"] or "library")
        is_focused = focus_source == "library" and focus_recipe_id == r["id"]
        haystack = f"{r['name']} {r['style_name'] or ''} {r['recipe_spec_json'] or ''}".lower()
        is_relevant = (not compact_mode) or is_focused or any(k in haystack for k in keywords)

        if is_relevant:
            lib_lines.append(f"- {r['name']} [{src}] | {_format_specs_header(r, prefs)}")
            lib_lines.extend(_format_recipe_ingredients_lines(spec, prefs))
        else:
            ferm_names = ", ".join(str(f.get("name", "")) for f in (spec.get("fermentables") or [])[:4])
            hop_names = ", ".join(str(h.get("name", "")) for h in (spec.get("hops") or [])[:4])
            yeast_names = ", ".join(str(y.get("name", "")) for y in (spec.get("yeasts") or [])[:2])
            lib_lines.append(
                f"- {r['name']} [{src}] | {_format_specs_header(r, prefs)} | Grains: {ferm_names or '?'} | Hops: {hop_names or '?'} | Yeast: {yeast_names or '?'}"
            )
    sections.append("\n".join(lib_lines))

    # 6. Active & Scheduled Batches
    if batch_rows:
        b_lines = [f"=== ACTIVE & SCHEDULED BATCHES ({len(batch_rows)}) ==="]
        for b in batch_rows:
            bits = [f"Batch #{b['batch_number']} {b['name']} [{b['status']}]"]
            if b["scheduled_brew_date"]:
                bits.append(f"sched {b['scheduled_brew_date']}")
            if b["brewed_at"]:
                bits.append(f"brewed {str(b['brewed_at'])[:10]}")
            if b["fermenter_code_snapshot"]:
                bits.append(f"FV {b['fermenter_code_snapshot']}")
            if b["keg_code_snapshot"]:
                bits.append(f"KEG {b['keg_code_snapshot']}")
            b_lines.append("- " + " | ".join(bits))
        sections.append("\n".join(b_lines))

    return BreweryContextResult(
        text="\n\n".join(sections),
        counts=counts,
        focus_label=focus_label,
    )


def build_ask_carson_prompt(
    *,
    question: str,
    context_text: str,
    prior_messages: list[dict[str, str]] | None = None,
    resuming_conversation: bool = False,
) -> str:
    """Compose the full read-only prompt sent to Antigravity (agy)."""
    system_block = (
        "You are Carson — Brew Master for Big Trees Brewing, modeled after Kit Carson: "
        "plainspoken, modest, practical, and precise with brewing math.\n"
        "You are answering a brewer's question inside the Carson web app's 'Ask Carson' chat window.\n\n"
        "RULES:\n"
        "1. Answer directly using ONLY the live Big Trees Brewing data provided below (My Recipes, Inventory, Recipe Library, Batches, Equipment, and Approved Vendors) plus sound brewing science.\n"
        "2. READ-ONLY ADVISORY MODE: Do NOT run shell commands, do NOT read or write files, do NOT invoke external tools, and do NOT modify any database. Answer strictly in text/markdown.\n"
        "3. When suggesting alternate/substitute ingredients, check what is ACTUALLY IN STOCK in Inventory first (cite exact on-hand quantities, storage locations, Lovibond °L for malts, AA% & flavor profile for hops, attenuation/temp range for yeast). If nothing in inventory fits well, clearly state that and suggest a clean option from Big Trees Brewing's Approved Vendors in priority order.\n"
        "4. Show concrete quantities in the brewer's preferred display units, note any OG/IBU/SRM impact of substitutions, and keep answers concise, well-structured, and practical for the brewhouse."
    )

    parts = [system_block, "\n--- LIVE BIG TREES BREWING DATA ---\n" + context_text]

    if prior_messages and not resuming_conversation:
        history_lines = ["--- PRIOR CONVERSATION IN THIS CHAT ---"]
        for m in prior_messages[-12:]:
            speaker = "Brewer" if m.get("role") == "user" else "Carson"
            history_lines.append(f"{speaker}: {m.get('content', '').strip()}")
        parts.append("\n".join(history_lines))

    if resuming_conversation:
        parts.append(
            "--- NOTE ---\n"
            "The live brewery data above has been refreshed for this follow-up question. "
            "Continue the conversation naturally using the updated numbers."
        )

    parts.append(f"--- BREWER QUESTION ---\n{question.strip()}")
    return "\n\n".join(parts)


async def _run_agy_stream_once(
    *,
    agy_bin: str,
    prompt: str,
    conversation_id: str | None = None,
    timeout_sec: float = DEFAULT_ASK_TIMEOUT_SEC,
) -> AsyncIterator[tuple[str, Any]]:
    """
    Execute a single Antigravity (`agy`) turn with `--output-format stream-json`.
    Yields tuples of:
      ("init", conversation_id_str)
      ("delta", text_chunk_str)
      ("result", {"response": str, "conversation_id": str | None, "duration_seconds": float})
    """
    timeout_int = max(15, int(round(timeout_sec)))
    cmd = [
        agy_bin,
        "--print",
        prompt,
        "--output-format",
        "stream-json",
        "--disable-slash-commands",
        "--print-timeout",
        f"{timeout_int}s",
    ]
    if conversation_id:
        cmd.extend(["--conversation", conversation_id])

    model = (os.environ.get("CARSON_AGY_MODEL") or "").strip()
    if model:
        cmd.extend(["--model", model])

    agent = (os.environ.get("CARSON_AGY_AGENT") or "").strip()
    if agent:
        cmd.extend(["--agent", agent])

    started = time.monotonic()
    proc = await asyncio.create_subprocess_exec(
        *cmd,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )

    stderr_chunks: list[bytes] = []

    async def _drain_stderr() -> None:
        assert proc.stderr is not None
        collected = 0
        while True:
            chunk = await proc.stderr.read(4096)
            if not chunk:
                break
            if collected < 32768:
                stderr_chunks.append(chunk[: 32768 - collected])
                collected += len(chunk)

    stderr_task = asyncio.create_task(_drain_stderr())

    captured_cid = conversation_id
    streamed_parts: list[str] = []
    final_response = ""
    result_error: str | None = None

    try:
        assert proc.stdout is not None
        while True:
            remaining = timeout_sec - (time.monotonic() - started)
            if remaining <= 0:
                raise asyncio.TimeoutError()
            raw_line = await asyncio.wait_for(proc.stdout.readline(), timeout=remaining)
            if not raw_line:
                break
            line = raw_line.decode("utf-8", errors="replace").strip()
            if not line:
                continue
            try:
                payload = json.loads(line)
            except json.JSONDecodeError:
                continue

            event = payload.get("event")
            if event == "init":
                cid = payload.get("conversation_id")
                if isinstance(cid, str) and cid:
                    captured_cid = cid
                    yield ("init", cid)
            elif event == "step_update":
                su = payload.get("step_update")
                if isinstance(su, dict) and su.get("step_type") == "agent_response":
                    delta = su.get("text_delta")
                    if isinstance(delta, str) and delta:
                        streamed_parts.append(delta)
                        yield ("delta", delta)
            elif event == "result":
                res = payload.get("result")
                if isinstance(res, dict):
                    cid = res.get("conversation_id")
                    if isinstance(cid, str) and cid:
                        captured_cid = cid
                    resp = res.get("response")
                    if isinstance(resp, str) and resp:
                        final_response = resp
                    status = res.get("status")
                    if status and status != "SUCCESS":
                        result_error = str(res.get("error") or f"Antigravity returned status {status}")

        remaining = max(1.0, timeout_sec - (time.monotonic() - started))
        await asyncio.wait_for(proc.wait(), timeout=remaining)
        await stderr_task
    except asyncio.TimeoutError as exc:
        try:
            proc.kill()
            await proc.wait()
        except Exception:
            pass
        stderr_task.cancel()
        raise AskCarsonExecutionError(
            f"Antigravity timed out after {int(timeout_sec)} seconds."
        ) from exc
    except asyncio.CancelledError:
        try:
            proc.kill()
            await proc.wait()
        except Exception:
            pass
        stderr_task.cancel()
        raise

    stderr_text = b"".join(stderr_chunks).decode("utf-8", errors="replace").strip()
    if result_error:
        raise AskCarsonExecutionError(result_error)
    if proc.returncode != 0:
        detail = stderr_text or f"Antigravity exited with code {proc.returncode}"
        raise AskCarsonExecutionError(detail)

    text = final_response.strip() if final_response.strip() else "".join(streamed_parts).strip()
    if not text:
        raise AskCarsonExecutionError(
            stderr_text or "Antigravity returned an empty response."
        )

    yield (
        "result",
        {
            "response": text,
            "conversation_id": captured_cid,
            "duration_seconds": round(time.monotonic() - started, 2),
        },
    )


async def stream_ask_carson(
    *,
    question: str,
    context_text: str,
    prior_messages: list[dict[str, str]] | None = None,
    agy_conversation_id: str | None = None,
) -> AsyncIterator[tuple[str, Any]]:
    """
    Stream Carson's reply from Antigravity (`agy`).
    If resuming an existing `agy_conversation_id` fails before producing output,
    automatically retries once as a fresh session seeded with SQLite chat history.
    """
    agy_bin, err = resolve_agy_binary()
    if not agy_bin:
        raise AskCarsonUnavailableError(err or "Antigravity CLI ('agy') is unavailable.")

    try:
        timeout_sec = float(os.environ.get("CARSON_ASK_TIMEOUT_SEC", str(DEFAULT_ASK_TIMEOUT_SEC)))
    except ValueError:
        timeout_sec = DEFAULT_ASK_TIMEOUT_SEC

    if agy_conversation_id:
        emitted_delta = False
        prompt = build_ask_carson_prompt(
            question=question,
            context_text=context_text,
            prior_messages=prior_messages,
            resuming_conversation=True,
        )
        try:
            async for ev, data in _run_agy_stream_once(
                agy_bin=agy_bin,
                prompt=prompt,
                conversation_id=agy_conversation_id,
                timeout_sec=timeout_sec,
            ):
                if ev == "delta":
                    emitted_delta = True
                yield (ev, data)
            return
        except AskCarsonExecutionError:
            if emitted_delta:
                raise
            # Fall back cleanly to a fresh Antigravity turn seeded with SQLite transcript

    fresh_prompt = build_ask_carson_prompt(
        question=question,
        context_text=context_text,
        prior_messages=prior_messages,
        resuming_conversation=False,
    )
    async for ev, data in _run_agy_stream_once(
        agy_bin=agy_bin,
        prompt=fresh_prompt,
        conversation_id=None,
        timeout_sec=timeout_sec,
    ):
        yield (ev, data)
