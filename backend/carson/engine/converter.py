from __future__ import annotations

import asyncio
import json
import os
import re
import shutil
from typing import Any, Literal, Sequence

from pydantic import BaseModel, Field

from carson.engine.units import normalize_ingredient_name
from carson.importers.malt_lookup import extract_lovibond_from_text
from carson.importers.suppliers import (
    DEFAULT_APPROVED_VENDORS,
    detect_supplier_name,
    is_allowed_vendor_url,
)
from carson.importers.vendor_search import VendorSearchHit, search_preferred_vendors


class IngredientConversionItem(BaseModel):
    index: int
    category: Literal["fermentable", "hop", "yeast", "misc"]
    recipe_name: str
    recipe_color_lovibond: float | None = None
    amount_display: str = ""
    match_status: Literal["exact_inventory", "close_inventory_match", "no_inventory_match"]
    matched_inventory_id: str | None = None
    matched_inventory_name: str | None = None
    matched_inventory_color_lovibond: float | None = None
    recommended_inventory_id: str | None = None
    recommended_inventory_name: str | None = None
    recommended_inventory_color_lovibond: float | None = None
    recommended_vendor_url: str | None = None
    recommended_vendor_name: str | None = None
    recommended_vendor_title: str | None = None
    recommended_vendor_color_lovibond: float | None = None
    vendor_candidates: list[VendorSearchHit] = Field(default_factory=list)
    reasoning: str = ""


class RecipeConversionPreview(BaseModel):
    library_recipe_id: str
    recipe_name: str
    conversion_engine: Literal["antigravity", "heuristic_fallback"]
    engine_note: str = ""
    items: list[IngredientConversionItem] = Field(default_factory=list)


AGY_OUTPUT_SCHEMA = {
    "type": "object",
    "properties": {
        "conversions": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "key": {"type": "string"},
                    "match_status": {
                        "type": "string",
                        "enum": ["exact_inventory", "close_inventory_match", "no_inventory_match"],
                    },
                    "matched_inventory_id": {"type": ["string", "null"]},
                    "recommended_inventory_id": {"type": ["string", "null"]},
                    "recommended_vendor_url": {"type": ["string", "null"]},
                    "reasoning": {"type": "string"},
                },
                "required": ["key", "match_status", "reasoning"],
            },
        }
    },
    "required": ["conversions"],
}


def _tokens(text: str) -> set[str]:
    stop = {"malt", "malting", "pellet", "pellets", "hops", "hop", "yeast", "dry", "liquid", "beer", "the", "and", "with", "for"}
    return {t for t in normalize_ingredient_name(text).split() if len(t) > 1 and t not in stop}


def _score_inventory_candidate(
    recipe_ing: dict[str, Any],
    inv: dict[str, Any],
) -> tuple[float, str]:
    r_name = recipe_ing["name"]
    cat = recipe_ing["category"]
    r_norm = normalize_ingredient_name(r_name)
    i_norm = inv["normalized_name"]

    if r_norm == i_norm or r_norm in i_norm or i_norm in r_norm:
        if cat == "fermentable":
            r_lov = recipe_ing.get("color_lovibond")
            i_lov = inv.get("color_lovibond")
            if r_lov is not None and i_lov is not None:
                return (1.0, f"Exact match with inventory item '{inv['name']}' ({i_lov}°L vs {r_lov}°L target).")
            if i_lov is not None:
                return (1.0, f"Exact match with inventory item '{inv['name']}' ({i_lov}°L).")
        return (1.0, f"Exact match with inventory item '{inv['name']}'.")

    r_tok = _tokens(r_name)
    i_tok = _tokens(inv["name"])
    overlap = len(r_tok & i_tok) / max(1, len(r_tok | i_tok)) if r_tok else 0.0

    if cat == "hop":
        sims = [normalize_ingredient_name(s) for s in inv.get("similar_varieties", [])]
        if any(r_norm == s or (s and s in r_norm) or (r_norm and r_norm in s) for s in sims):
            return (0.85, f"'{inv['name']}' lists '{r_name}' as a similar hop variety.")

    if cat == "fermentable":
        r_lov = recipe_ing.get("color_lovibond")
        i_lov = inv.get("color_lovibond")
        if r_lov is not None and i_lov is not None:
            diff = abs(float(r_lov) - float(i_lov))
            if diff <= 3.0:
                score = min(0.82, overlap + 0.45)
                return (score, f"Close malt substitute ({i_lov}°L vs {r_lov}°L target).")
            if diff <= 15.0 and overlap > 0:
                return (min(0.75, overlap + 0.3), f"Similar color malt ({i_lov}°L vs {r_lov}°L target).")

    if overlap >= 0.4:
        return (round(overlap, 2), f"Close name/style match to '{inv['name']}'.")
    return (round(overlap * 0.5, 2), "")


def _heuristic_convert(
    flat_ingredients: list[dict[str, Any]],
    inventory: list[dict[str, Any]],
    vendor_hits_by_key: dict[str, list[VendorSearchHit]],
    vendor_names_label: str,
) -> list[IngredientConversionItem]:
    inv_by_cat: dict[str, list[dict[str, Any]]] = {"fermentable": [], "hop": [], "yeast": [], "misc": []}
    for inv in inventory:
        if inv["category"] in inv_by_cat:
            inv_by_cat[inv["category"]].append(inv)

    results: list[IngredientConversionItem] = []
    for ing in flat_ingredients:
        cat = ing["category"]
        key = ing["key"]
        hits = vendor_hits_by_key.get(key, [])
        top_hit = hits[0] if hits else None

        best_inv: dict[str, Any] | None = None
        best_score = 0.0
        best_reason = ""
        for cand in inv_by_cat.get(cat, []):
            sc, rsn = _score_inventory_candidate(ing, cand)
            if sc > best_score:
                best_score = sc
                best_inv = cand
                best_reason = rsn

        recipe_lov = ing.get("color_lovibond") if cat == "fermentable" else None
        top_hit_lov = top_hit.color_lovibond if (top_hit and cat == "fermentable") else None
        top_hit_lov_str = f" ({top_hit_lov}°L)" if top_hit_lov is not None else ""

        if best_inv and best_score >= 0.95:
            results.append(
                IngredientConversionItem(
                    index=ing["index"],
                    category=cat,
                    recipe_name=ing["name"],
                    recipe_color_lovibond=recipe_lov,
                    amount_display=ing["amount_display"],
                    match_status="exact_inventory",
                    matched_inventory_id=best_inv["id"],
                    matched_inventory_name=best_inv["name"],
                    matched_inventory_color_lovibond=best_inv.get("color_lovibond") if cat == "fermentable" else None,
                    vendor_candidates=hits,
                    reasoning=best_reason,
                )
            )
        elif best_inv and best_score >= 0.35:
            results.append(
                IngredientConversionItem(
                    index=ing["index"],
                    category=cat,
                    recipe_name=ing["name"],
                    recipe_color_lovibond=recipe_lov,
                    amount_display=ing["amount_display"],
                    match_status="close_inventory_match",
                    recommended_inventory_id=best_inv["id"],
                    recommended_inventory_name=best_inv["name"],
                    recommended_inventory_color_lovibond=best_inv.get("color_lovibond") if cat == "fermentable" else None,
                    recommended_vendor_url=top_hit.url if top_hit else None,
                    recommended_vendor_name=top_hit.vendor_name if top_hit else None,
                    recommended_vendor_title=top_hit.title if top_hit else None,
                    recommended_vendor_color_lovibond=top_hit_lov,
                    vendor_candidates=hits,
                    reasoning=(
                        f"{best_reason} Or add '{top_hit.title}'{top_hit_lov_str} from {top_hit.vendor_name}."
                        if top_hit
                        else best_reason
                    ),
                )
            )
        else:
            results.append(
                IngredientConversionItem(
                    index=ing["index"],
                    category=cat,
                    recipe_name=ing["name"],
                    recipe_color_lovibond=recipe_lov,
                    amount_display=ing["amount_display"],
                    match_status="no_inventory_match",
                    recommended_vendor_url=top_hit.url if top_hit else None,
                    recommended_vendor_name=top_hit.vendor_name if top_hit else None,
                    recommended_vendor_title=top_hit.title if top_hit else None,
                    recommended_vendor_color_lovibond=top_hit_lov,
                    vendor_candidates=hits,
                    reasoning=(
                        f"Not found in inventory. Recommended vendor item: {top_hit.title}{top_hit_lov_str} ({top_hit.vendor_name})."
                        if top_hit
                        else f"Not found in inventory. Search approved vendors ({vendor_names_label}) to add."
                    ),
                )
            )
    return results


def _extract_json_object(raw_stdout: str) -> dict[str, Any] | None:
    text = raw_stdout.strip()
    if not text:
        return None
    try:
        parsed = json.loads(text)
        if isinstance(parsed, dict):
            if "conversions" in parsed:
                return parsed
            for k in ("response", "result", "text", "content"):
                inner = parsed.get(k)
                if isinstance(inner, dict) and "conversions" in inner:
                    return inner
                if isinstance(inner, str):
                    sub = _extract_json_object(inner)
                    if sub:
                        return sub
    except json.JSONDecodeError:
        pass

    m = re.search(r"\{[\s\S]*\"conversions\"[\s\S]*\}", text)
    if m:
        try:
            obj = json.loads(m.group(0))
            if isinstance(obj, dict) and "conversions" in obj:
                return obj
        except json.JSONDecodeError:
            pass
    return None


async def _run_antigravity_cli(prompt: str, timeout_sec: float = 60.0) -> dict[str, Any] | None:
    if os.environ.get("CARSON_DISABLE_AGY") == "1":
        return None

    agy_bin = os.environ.get("CARSON_AGY_BIN") or shutil.which("agy")
    if not agy_bin:
        return None

    cmd = [
        agy_bin,
        "--print",
        prompt,
        "--output-format",
        "json",
        "--disable-slash-commands",
        "--json-schema",
        json.dumps(AGY_OUTPUT_SCHEMA),
    ]
    model = os.environ.get("CARSON_AGY_MODEL")
    if model:
        cmd.extend(["--model", model])

    try:
        proc = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout_bytes, _stderr_bytes = await asyncio.wait_for(proc.communicate(), timeout=timeout_sec)
        if proc.returncode != 0:
            return None
        return _extract_json_object(stdout_bytes.decode("utf-8", errors="replace"))
    except Exception:
        return None


async def convert_library_recipe_ingredients(
    library_recipe_id: str,
    recipe_name: str,
    recipe_spec: dict[str, Any],
    inventory_items: list[dict[str, Any]],
    approved_vendors: Sequence[dict[str, Any]] | None = None,
    skip_vendor_search: bool = True,
) -> RecipeConversionPreview:
    """
    Convert a Library recipe's free-text ingredients into Inventory items using Antigravity (agy).
    Uses the user's dynamic approved vendor list in priority order.
    """
    vendors = sorted(
        list(approved_vendors) if approved_vendors is not None else list(DEFAULT_APPROVED_VENDORS),
        key=lambda v: (int(v.get("priority_rank") or 99), str(v.get("name") or "")),
    )
    vendor_priority_str = " > ".join(f"{v['name']} (priority {v.get('priority_rank', '?')})" for v in vendors) or "No approved vendors"
    vendor_names_label = ", ".join(str(v["name"]) for v in vendors) or "approved vendors"

    flat: list[dict[str, Any]] = []
    for idx, f in enumerate(recipe_spec.get("fermentables") or []):
        raw_lov = f.get("color_lovibond")
        f_name = f.get("name", "")
        color_lov = float(raw_lov) if raw_lov is not None else extract_lovibond_from_text(f_name)
        flat.append({
            "key": f"fermentable:{idx}",
            "index": idx,
            "category": "fermentable",
            "name": f_name,
            "color_lovibond": color_lov,
            "amount_display": f"{round(float(f.get('amount_g') or 0) / 453.59237, 2)} lb",
        })
    for idx, h in enumerate(recipe_spec.get("hops") or []):
        flat.append({
            "key": f"hop:{idx}",
            "index": idx,
            "category": "hop",
            "name": h.get("name", ""),
            "alpha_acid_pct": h.get("alpha_acid_pct"),
            "amount_display": f"{round(float(h.get('amount_g') or 0) / 28.349523, 2)} oz",
        })
    for idx, y in enumerate(recipe_spec.get("yeasts") or []):
        flat.append({
            "key": f"yeast:{idx}",
            "index": idx,
            "category": "yeast",
            "name": y.get("name", ""),
            "attenuation_pct": y.get("attenuation_pct"),
            "amount_display": f"{y.get('amount_count', 1)} pkg",
        })
    for idx, m in enumerate(recipe_spec.get("miscs") or []):
        flat.append({
            "key": f"misc:{idx}",
            "index": idx,
            "category": "misc",
            "name": m.get("name", ""),
            "amount_display": f"{m.get('amount', '')} {m.get('unit')}".strip() if m.get("unit") else str(m.get("amount", "")),
        })

    inv_exact_keys = {(i["category"], i["normalized_name"]) for i in inventory_items}
    vendor_hits_by_key: dict[str, list[VendorSearchHit]] = {}

    if not skip_vendor_search and vendors:
        async def _search_one(ing: dict[str, Any]) -> tuple[str, list[VendorSearchHit]]:
            hits = await search_preferred_vendors(
                ing["name"],
                category=ing["category"],
                limit_per_vendor=2,
                approved_vendors=vendors,
            )
            return ing["key"], hits

        to_search = [
            ing for ing in flat
            if (ing["category"], normalize_ingredient_name(ing["name"])) not in inv_exact_keys
        ]
        if to_search:
            pairs = await asyncio.gather(*[_search_one(ing) for ing in to_search])
            for k, hits in pairs:
                vendor_hits_by_key[k] = hits

    compact_inventory = [
        {
            "id": i["id"],
            "name": i["name"],
            "category": i["category"],
            "quantity": i["quantity"],
            "color_lovibond": i.get("color_lovibond"),
            "alpha_acid_pct": i.get("alpha_acid_pct"),
            "similar_varieties": i.get("similar_varieties", []),
            "yeast_code": i.get("yeast_code"),
            "attenuation_pct": i.get("attenuation_pct"),
            "supplier_name": i.get("supplier_name"),
        }
        for i in inventory_items
    ]
    compact_vendor_hits = {
        k: [
            {
                "vendor": h.vendor_name,
                "priority": h.priority_rank,
                "title": h.title,
                "url": h.url,
                "price": h.price_usd,
                **({"color_lovibond": h.color_lovibond} if h.color_lovibond is not None else {}),
            }
            for h in v
        ]
        for k, v in vendor_hits_by_key.items()
    }

    if skip_vendor_search:
        prompt = (
            "You are Carson's brewing ingredient conversion assistant for Big Trees Brewing.\n"
            "For EACH ingredient in the Library Recipe, convert it to an item from the user's current Inventory.\n"
            "Rules:\n"
            "1. If an exact or equivalent brand/cultivar exists in Inventory, set match_status='exact_inventory' and matched_inventory_id.\n"
            "2. If NOT in Inventory, recommend the closest brewing substitute from Inventory in recommended_inventory_id (setting match_status='close_inventory_match'; otherwise 'no_inventory_match') and set recommended_vendor_url=null.\n"
            "3. ONLY use inventory IDs present in current_inventory. Do NOT invent vendor URLs.\n"
            "4. For fermentables/grains, match Lovibond color ratings closely and mention the Lovibond (°L) rating for both the recipe grain and the suggested grain in reasoning.\n"
            "5. Return JSON strictly matching the schema.\n\n"
            f"Recipe: {recipe_name}\n"
            f"recipe_ingredients: {json.dumps(flat)}\n"
            f"current_inventory: {json.dumps(compact_inventory)}\n"
        )
    else:
        prompt = (
            "You are Carson's brewing ingredient conversion assistant for Big Trees Brewing.\n"
            "For EACH ingredient in the Library Recipe, convert it to an item from the user's current Inventory.\n"
            "Rules:\n"
            "1. If an exact or equivalent brand/cultivar exists in Inventory, set match_status='exact_inventory' and matched_inventory_id.\n"
            f"2. If NOT in Inventory, recommend the closest brewing substitute from Inventory in recommended_inventory_id (setting match_status='close_inventory_match'; otherwise 'no_inventory_match') AND select the best product URL from vendor_search_results for recommended_vendor_url, strictly preferring approved vendor priority: {vendor_priority_str}.\n"
            "3. ONLY use inventory IDs present in current_inventory and ONLY use URLs present in vendor_search_results.\n"
            "4. For fermentables/grains, match Lovibond color ratings closely and mention the Lovibond (°L) rating for both the recipe grain and the suggested grain in reasoning.\n"
            "5. Return JSON strictly matching the schema.\n\n"
            f"Recipe: {recipe_name}\n"
            f"recipe_ingredients: {json.dumps(flat)}\n"
            f"current_inventory: {json.dumps(compact_inventory)}\n"
            f"vendor_search_results: {json.dumps(compact_vendor_hits)}\n"
        )

    agy_result = await _run_antigravity_cli(prompt)
    inv_by_id = {i["id"]: i for i in inventory_items}
    hit_by_url = {
        h.url: h
        for hits in vendor_hits_by_key.values()
        for h in hits
    }

    if agy_result and isinstance(agy_result.get("conversions"), list):
        conv_map = {str(c.get("key")): c for c in agy_result["conversions"] if isinstance(c, dict)}
        merged: list[IngredientConversionItem] = []
        fallback_items = {
            f"{it.category}:{it.index}": it
            for it in _heuristic_convert(flat, inventory_items, vendor_hits_by_key, vendor_names_label)
        }
        for ing in flat:
            k = ing["key"]
            c = conv_map.get(k)
            fb = fallback_items[k]
            if not c:
                merged.append(fb)
                continue

            matched_id = c.get("matched_inventory_id") if c.get("matched_inventory_id") in inv_by_id else None
            rec_inv_id = c.get("recommended_inventory_id") if c.get("recommended_inventory_id") in inv_by_id else None
            raw_v_url = c.get("recommended_vendor_url")
            valid_v_url = (
                raw_v_url
                if (isinstance(raw_v_url, str) and is_allowed_vendor_url(raw_v_url, vendors))
                else None
            )
            if not valid_v_url and fb.recommended_vendor_url:
                valid_v_url = fb.recommended_vendor_url

            hit_meta = hit_by_url.get(valid_v_url) if valid_v_url else None
            status = c.get("match_status")
            if status == "exact_inventory" and not matched_id:
                status = "close_inventory_match" if rec_inv_id else "no_inventory_match"

            is_ferm = ing["category"] == "fermentable"
            merged.append(
                IngredientConversionItem(
                    index=ing["index"],
                    category=ing["category"],
                    recipe_name=ing["name"],
                    recipe_color_lovibond=ing.get("color_lovibond") if is_ferm else None,
                    amount_display=ing["amount_display"],
                    match_status=status,
                    matched_inventory_id=matched_id,
                    matched_inventory_name=inv_by_id[matched_id]["name"] if matched_id else None,
                    matched_inventory_color_lovibond=inv_by_id[matched_id].get("color_lovibond") if (matched_id and is_ferm) else None,
                    recommended_inventory_id=rec_inv_id,
                    recommended_inventory_name=inv_by_id[rec_inv_id]["name"] if rec_inv_id else None,
                    recommended_inventory_color_lovibond=inv_by_id[rec_inv_id].get("color_lovibond") if (rec_inv_id and is_ferm) else None,
                    recommended_vendor_url=valid_v_url,
                    recommended_vendor_name=hit_meta.vendor_name if hit_meta else (detect_supplier_name(valid_v_url, vendors) if valid_v_url else None),
                    recommended_vendor_title=hit_meta.title if hit_meta else fb.recommended_vendor_title,
                    recommended_vendor_color_lovibond=(
                        hit_meta.color_lovibond if hit_meta else fb.recommended_vendor_color_lovibond
                    ) if is_ferm else None,
                    vendor_candidates=vendor_hits_by_key.get(k, []),
                    reasoning=str(c.get("reasoning") or fb.reasoning),
                )
            )

        return RecipeConversionPreview(
            library_recipe_id=library_recipe_id,
            recipe_name=recipe_name,
            conversion_engine="antigravity",
            engine_note=(
                "Matched against your Inventory using Antigravity (agy). Use 'Search Vendors' on any item to look up vendor links on demand."
                if skip_vendor_search
                else f"Matched and recommended using Antigravity (agy) + live search across: {vendor_names_label}."
            ),
            items=merged,
        )

    fallback = _heuristic_convert(flat, inventory_items, vendor_hits_by_key, vendor_names_label)
    return RecipeConversionPreview(
        library_recipe_id=library_recipe_id,
        recipe_name=recipe_name,
        conversion_engine="heuristic_fallback",
        engine_note=(
            "Matched against your Inventory using built-in matcher. Use 'Search Vendors' on any item to look up vendor links on demand."
            if skip_vendor_search
            else f"Used built-in brewing matcher + live search across: {vendor_names_label}."
        ),
        items=fallback,
    )
