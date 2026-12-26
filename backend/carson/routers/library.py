from __future__ import annotations

import json
import sqlite3
from typing import Any

from fastapi import APIRouter, Body, File, HTTPException, Query, UploadFile

from carson.db import get_db, new_id, utc_now
from carson.routers.settings import load_aha_credentials
from carson.engine.brewing import calculate_recipe_summary
from carson.engine.converter import (
    RecipeConversionPreview,
    convert_library_recipe_ingredients,
)
from carson.importers.aha import (
    fetch_aha_recipe_url_detailed,
    parse_aha_html_detailed,
    parse_aha_text_detailed,
    reconcile_published_specs,
)
from carson.importers.brewfather import (
    fetch_brewfather_recipes_api,
    parse_uploaded_recipe_file,
)
from carson.importers.morebeer_pdf import (
    fetch_morebeer_pdf_url,
    parse_morebeer_pdf_bytes,
)
from carson.schemas import (
    AhaImportRequest,
    BrewfatherSyncRequest,
    ImportPreviewItem,
    LibraryRecipeIn,
    LibraryRecipeOut,
    MoreBeerPdfImportRequest,
    PromoteRecipeRequest,
    RecipeCalculationResult,
    RecipeOut,
    RecipeSpec,
)

router = APIRouter(prefix="/api/v1/library", tags=["library"])


def _calc_summary(rec: LibraryRecipeIn) -> RecipeCalculationResult:
    s = calculate_recipe_summary(
        rec.recipe_spec.model_dump(),
        batch_size_ml=rec.batch_size_ml,
        efficiency_pct=rec.efficiency_pct,
    )
    return RecipeCalculationResult(
        og=s.og,
        fg=s.fg,
        abv_pct=s.abv_pct,
        ibu=s.ibu,
        color_srm=s.color_srm,
        bu_gu_ratio=s.bu_gu_ratio,
        pre_boil_gravity=s.pre_boil_gravity,
        total_fermentables_g=s.total_fermentables_g,
        total_hops_g=s.total_hops_g,
    )


def _row_to_library_out(row: sqlite3.Row, promoted_ids: set[str]) -> LibraryRecipeOut:
    d = dict(row)
    spec = RecipeSpec(**json.loads(d.pop("recipe_spec_json")))
    tags = json.loads(d.pop("tags_json", "[]") or "[]")
    return LibraryRecipeOut(
        **d,
        recipe_spec=spec,
        tags=tags,
        in_my_recipes=d["id"] in promoted_ids,
    )


def _find_duplicate(conn: sqlite3.Connection, rec: LibraryRecipeIn) -> str | None:
    if rec.source_external_id:
        row = conn.execute(
            "SELECT id FROM library_recipes WHERE source_type = ? AND source_external_id = ?",
            (rec.source_type, rec.source_external_id),
        ).fetchone()
        if row:
            return str(row["id"])
    return None


def _save_library_recipe(conn: sqlite3.Connection, rec: LibraryRecipeIn, overwrite_id: str | None = None) -> str:
    now = utc_now()
    summary = _calc_summary(rec)
    spec_json = json.dumps(rec.recipe_spec.model_dump())
    tags_json = json.dumps(rec.tags)

    dup_id = overwrite_id or _find_duplicate(conn, rec)
    if dup_id:
        conn.execute(
            """
            UPDATE library_recipes SET
                name=?, author=?, style_name=?, style_category=?, recipe_type=?,
                source_url=?, batch_size_ml=?, boil_time_min=?, efficiency_pct=?,
                og=?, fg=?, abv_pct=?, ibu=?, color_srm=?,
                recipe_spec_json=?, raw_import_payload=COALESCE(?, raw_import_payload),
                tags_json=?, notes=?, updated_at=?
            WHERE id=?
            """,
            (
                rec.name.strip(), rec.author, rec.style_name, rec.style_category, rec.recipe_type,
                rec.source_url, rec.batch_size_ml, rec.boil_time_min, rec.efficiency_pct,
                summary.og, summary.fg, summary.abv_pct, summary.ibu, summary.color_srm,
                spec_json, rec.raw_import_payload, tags_json, rec.notes, now, dup_id,
            ),
        )
        return dup_id

    lid = new_id()
    conn.execute(
        """
        INSERT INTO library_recipes (
            id, name, author, style_name, style_category, recipe_type,
            source_type, source_external_id, source_url, batch_size_ml,
            boil_time_min, efficiency_pct, og, fg, abv_pct, ibu, color_srm,
            recipe_spec_json, raw_import_payload, tags_json, notes, imported_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            lid, rec.name.strip(), rec.author, rec.style_name, rec.style_category, rec.recipe_type,
            rec.source_type, rec.source_external_id, rec.source_url, rec.batch_size_ml,
            rec.boil_time_min, rec.efficiency_pct, summary.og, summary.fg, summary.abv_pct,
            summary.ibu, summary.color_srm, spec_json, rec.raw_import_payload, tags_json,
            rec.notes, now, now,
        ),
    )
    return lid


@router.get("", response_model=list[LibraryRecipeOut])
def list_library_recipes(
    q: str | None = Query(default=None),
    source_type: str | None = Query(default=None),
    style: str | None = Query(default=None),
) -> list[LibraryRecipeOut]:
    clauses: list[str] = []
    params: list[Any] = []
    if q:
        like = f"%{q.lower()}%"
        clauses.append("(LOWER(name) LIKE ? OR LOWER(author) LIKE ? OR LOWER(style_name) LIKE ? OR LOWER(recipe_spec_json) LIKE ?)")
        params.extend([like, like, like, like])
    if source_type and source_type != "all":
        clauses.append("source_type = ?")
        params.append(source_type)
    if style:
        clauses.append("LOWER(style_name) LIKE ?")
        params.append(f"%{style.lower()}%")

    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    with get_db() as conn:
        rows = conn.execute(
            f"SELECT * FROM library_recipes {where} ORDER BY LOWER(name) ASC, name ASC",
            params,
        ).fetchall()
        promoted = {
            r["source_library_id"]
            for r in conn.execute("SELECT DISTINCT source_library_id FROM recipes WHERE source_library_id IS NOT NULL").fetchall()
        }
    return [_row_to_library_out(r, promoted) for r in rows]


@router.get("/{library_id}", response_model=LibraryRecipeOut)
def get_library_recipe(library_id: str) -> LibraryRecipeOut:
    with get_db() as conn:
        row = conn.execute("SELECT * FROM library_recipes WHERE id = ?", (library_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Library recipe not found")
        promoted = {
            r["source_library_id"]
            for r in conn.execute("SELECT DISTINCT source_library_id FROM recipes WHERE source_library_id = ?", (library_id,)).fetchall()
        }
    return _row_to_library_out(row, promoted)


@router.post("", response_model=LibraryRecipeOut, status_code=201)
def commit_library_recipe(payload: LibraryRecipeIn) -> LibraryRecipeOut:
    with get_db() as conn:
        lid = _save_library_recipe(conn, payload)
        row = conn.execute("SELECT * FROM library_recipes WHERE id = ?", (lid,)).fetchone()
        promoted = {
            r["source_library_id"]
            for r in conn.execute("SELECT DISTINCT source_library_id FROM recipes WHERE source_library_id = ?", (lid,)).fetchall()
        }
    return _row_to_library_out(row, promoted)


@router.delete("/{library_id}", status_code=204)
def delete_library_recipe(library_id: str) -> None:
    with get_db() as conn:
        cur = conn.execute("DELETE FROM library_recipes WHERE id = ?", (library_id,))
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="Library recipe not found")


@router.post("/import/brewfather-api")
async def import_brewfather_api(req: BrewfatherSyncRequest) -> dict[str, Any]:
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
        parsed = await fetch_brewfather_recipes_api(user_id, api_key)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Brewfather API error: {exc}") from exc

    if req.commit:
        saved_ids: list[str] = []
        with get_db() as conn:
            for rec in parsed:
                saved_ids.append(_save_library_recipe(conn, rec))
        return {"imported_count": len(saved_ids), "library_ids": saved_ids}

    with get_db() as conn:
        previews = [
            ImportPreviewItem(
                recipe=rec,
                summary=_calc_summary(rec),
                warnings=[],
                duplicate_library_id=_find_duplicate(conn, rec),
            ).model_dump()
            for rec in parsed
        ]
    return {"previews": previews, "count": len(previews)}


@router.post("/import/aha", response_model=ImportPreviewItem)
async def import_aha_recipe(req: AhaImportRequest) -> ImportPreviewItem:
    if not req.url and not req.raw_text:
        raise HTTPException(status_code=400, detail="Provide either an AHA recipe URL or pasted recipe text.")

    try:
        if req.url and not req.raw_text:
            with get_db() as conn:
                aha_user, aha_pass = load_aha_credentials(conn)
            parsed = await fetch_aha_recipe_url_detailed(
                req.url,
                aha_username=aha_user,
                aha_password=aha_pass,
            )
        else:
            raw = req.raw_text or ""
            if "<html" in raw.lower() or "<body" in raw.lower() or "<article" in raw.lower():
                parsed = parse_aha_html_detailed(raw, source_url=req.url or "")
            else:
                parsed = parse_aha_text_detailed(raw, source_url=req.url or "")
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Could not import AHA recipe: {exc}") from exc

    summary = _calc_summary(parsed.recipe)
    warnings = list(parsed.warnings)
    if not parsed.paywall_detected:
        warnings.extend(reconcile_published_specs(summary, parsed.published_specs))

    with get_db() as conn:
        dup_id = _find_duplicate(conn, parsed.recipe)

    return ImportPreviewItem(
        recipe=parsed.recipe,
        summary=summary,
        warnings=warnings,
        duplicate_library_id=dup_id,
        published_specs=parsed.published_specs,
        yeast_alternatives=parsed.yeast_alternatives,
        fermentation_alternatives=parsed.fermentation_alternatives,
        paywall_detected=parsed.paywall_detected,
    )


@router.post("/import/morebeer-pdf", response_model=ImportPreviewItem)
async def import_morebeer_pdf_recipe(req: MoreBeerPdfImportRequest) -> ImportPreviewItem:
    url = (req.url or "").strip()
    if not url:
        raise HTTPException(status_code=400, detail="Provide a MoreBeer recipe PDF URL.")

    try:
        parsed = await fetch_morebeer_pdf_url(url)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Could not import MoreBeer PDF: {exc}") from exc

    summary = _calc_summary(parsed.recipe)
    warnings = list(parsed.warnings)
    warnings.extend(reconcile_published_specs(summary, parsed.published_specs, source_label="MoreBeer"))

    with get_db() as conn:
        dup_id = _find_duplicate(conn, parsed.recipe)

    return ImportPreviewItem(
        recipe=parsed.recipe,
        summary=summary,
        warnings=warnings,
        duplicate_library_id=dup_id,
        published_specs=parsed.published_specs,
        yeast_alternatives=parsed.yeast_alternatives,
        fermentation_alternatives=parsed.fermentation_alternatives,
        paywall_detected=False,
    )


@router.post("/import/file")
async def import_recipe_file(file: UploadFile = File(...), commit: bool = Query(default=False)) -> dict[str, Any]:
    raw = await file.read()
    filename = file.filename or "recipe.json"
    aha_detail = None
    morebeer_detail = None
    try:
        if filename.lower().endswith(".pdf"):
            morebeer_detail = parse_morebeer_pdf_bytes(raw, source_url="", filename=filename)
            parsed = [morebeer_detail.recipe]
            per_warnings = [list(morebeer_detail.warnings)]
        elif filename.lower().endswith((".html", ".htm")):
            aha_detail = parse_aha_html_detailed(raw.decode("utf-8", errors="replace"), source_url="")
            parsed = [aha_detail.recipe]
            per_warnings = [list(aha_detail.warnings)]
        else:
            parsed = parse_uploaded_recipe_file(filename, raw)
            per_warnings = [[] for _ in parsed]
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Failed to parse recipe file '{filename}': {exc}") from exc

    if not parsed:
        raise HTTPException(status_code=400, detail="No recipes found in uploaded file.")

    if commit:
        saved_ids: list[str] = []
        with get_db() as conn:
            for rec in parsed:
                saved_ids.append(_save_library_recipe(conn, rec))
        return {"imported_count": len(saved_ids), "library_ids": saved_ids}

    with get_db() as conn:
        previews = []
        for idx, (rec, w) in enumerate(zip(parsed, per_warnings)):
            summary = _calc_summary(rec)
            item_warnings = list(w)
            detail_obj = morebeer_detail or aha_detail
            pub_specs = detail_obj.published_specs if (detail_obj and idx == 0) else None
            source_lbl = "MoreBeer" if morebeer_detail else "AHA"
            if pub_specs and not (aha_detail and aha_detail.paywall_detected):
                item_warnings.extend(reconcile_published_specs(summary, pub_specs, source_label=source_lbl))
            previews.append(
                ImportPreviewItem(
                    recipe=rec,
                    summary=summary,
                    warnings=item_warnings,
                    duplicate_library_id=_find_duplicate(conn, rec),
                    published_specs=pub_specs,
                    yeast_alternatives=detail_obj.yeast_alternatives if (detail_obj and idx == 0) else [],
                    fermentation_alternatives=detail_obj.fermentation_alternatives if (detail_obj and idx == 0) else {},
                    paywall_detected=aha_detail.paywall_detected if (aha_detail and idx == 0) else False,
                ).model_dump()
            )
    return {"previews": previews, "count": len(previews)}


@router.post("/{library_id}/convert-preview", response_model=RecipeConversionPreview)
async def convert_library_recipe_preview(
    library_id: str,
    skip_vendor_search: bool = Query(default=True),
) -> RecipeConversionPreview:
    """
    Use Antigravity (agy) to convert each Library recipe ingredient into an Inventory item.
    Defaults to inventory-first (skip_vendor_search=True, zero live vendor requests);
    pass skip_vendor_search=false to also run live vendor searches during conversion.
    """
    with get_db() as conn:
        lib = conn.execute("SELECT * FROM library_recipes WHERE id = ?", (library_id,)).fetchone()
        if not lib:
            raise HTTPException(status_code=404, detail="Library recipe not found")
        inv_rows = conn.execute("SELECT * FROM inventory_items ORDER BY category ASC, name ASC").fetchall()
        vendor_rows = conn.execute("SELECT * FROM vendors ORDER BY priority_rank ASC, name ASC").fetchall()

    inventory_dicts: list[dict[str, Any]] = []
    for r in inv_rows:
        d = dict(r)
        d["similar_varieties"] = json.loads(d.get("similar_varieties_json") or "[]")
        inventory_dicts.append(d)
    approved_vendors = [dict(r) for r in vendor_rows]

    spec_dict = json.loads(lib["recipe_spec_json"])
    return await convert_library_recipe_ingredients(
        library_recipe_id=library_id,
        recipe_name=lib["name"],
        recipe_spec=spec_dict,
        inventory_items=inventory_dicts,
        approved_vendors=approved_vendors,
        skip_vendor_search=skip_vendor_search,
    )


@router.post("/{library_id}/promote", response_model=RecipeOut, status_code=201)
def promote_library_to_recipes(
    library_id: str,
    payload: PromoteRecipeRequest | None = Body(default=None),
) -> RecipeOut:
    """
    Promote a Library recipe into My Recipes, applying resolved inventory mappings so each
    ingredient carries its inventory_item_id, authoritative website name, and vendor characteristics.
    """
    now = utc_now()
    req = payload or PromoteRecipeRequest()

    with get_db() as conn:
        lib = conn.execute("SELECT * FROM library_recipes WHERE id = ?", (library_id,)).fetchone()
        if not lib:
            raise HTTPException(status_code=404, detail="Library recipe not found")

        eq_id = req.equipment_profile_id
        if not eq_id:
            eq = conn.execute("SELECT id FROM equipment_profiles ORDER BY is_default DESC LIMIT 1").fetchone()
            eq_id = eq["id"] if eq else None

        spec_dict = json.loads(lib["recipe_spec_json"])

        # Apply user-confirmed Antigravity inventory mappings
        if req.mappings:
            inv_ids = {m.inventory_item_id for m in req.mappings if m.inventory_item_id}
            inv_map: dict[str, sqlite3.Row] = {}
            if inv_ids:
                placeholders = ",".join("?" for _ in inv_ids)
                for r in conn.execute(f"SELECT * FROM inventory_items WHERE id IN ({placeholders})", list(inv_ids)).fetchall():
                    inv_map[r["id"]] = r

            for m in req.mappings:
                if not m.inventory_item_id or m.inventory_item_id not in inv_map:
                    continue
                inv = inv_map[m.inventory_item_id]
                if m.category == "fermentable" and m.index < len(spec_dict.get("fermentables", [])):
                    item = spec_dict["fermentables"][m.index]
                    item["inventory_item_id"] = inv["id"]
                    item["name"] = inv["name"]
                    if inv["color_lovibond"] is not None:
                        item["color_lovibond"] = float(inv["color_lovibond"])
                    if inv["potential_sg"] is not None:
                        item["potential_sg"] = float(inv["potential_sg"])
                    if inv["fermentable_type"]:
                        item["type"] = inv["fermentable_type"]
                elif m.category == "hop" and m.index < len(spec_dict.get("hops", [])):
                    item = spec_dict["hops"][m.index]
                    item["inventory_item_id"] = inv["id"]
                    item["name"] = inv["name"]
                    if inv["alpha_acid_pct"] is not None:
                        item["alpha_acid_pct"] = float(inv["alpha_acid_pct"])
                    if inv["hop_form"]:
                        item["form"] = inv["hop_form"]
                elif m.category == "yeast" and m.index < len(spec_dict.get("yeasts", [])):
                    item = spec_dict["yeasts"][m.index]
                    item["inventory_item_id"] = inv["id"]
                    item["name"] = inv["name"]
                    if inv["yeast_lab"]:
                        item["lab"] = inv["yeast_lab"]
                    if inv["yeast_code"]:
                        item["code"] = inv["yeast_code"]
                    if inv["yeast_form"]:
                        item["form"] = inv["yeast_form"]
                    if inv["attenuation_pct"] is not None:
                        item["attenuation_pct"] = float(inv["attenuation_pct"])
                    if inv["ferm_temp_min_c"] is not None:
                        item["min_temp_c"] = float(inv["ferm_temp_min_c"])
                    if inv["ferm_temp_max_c"] is not None:
                        item["max_temp_c"] = float(inv["ferm_temp_max_c"])
                elif m.category == "misc" and m.index < len(spec_dict.get("miscs", [])):
                    item = spec_dict["miscs"][m.index]
                    item["inventory_item_id"] = inv["id"]
                    item["name"] = inv["name"]

        summary = calculate_recipe_summary(
            spec_dict,
            batch_size_ml=float(lib["batch_size_ml"]),
            efficiency_pct=float(lib["efficiency_pct"]),
        )

        rid = new_id()
        conn.execute(
            """
            INSERT INTO recipes (
                id, source_library_id, equipment_profile_id, name, author, style_name,
                recipe_type, status, batch_size_ml, boil_time_min, efficiency_pct,
                og, fg, abv_pct, ibu, color_srm, recipe_spec_json, tags_json, notes,
                created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, 'active', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                rid, library_id, eq_id, lib["name"], lib["author"] or "Big Trees Brewing",
                lib["style_name"], lib["recipe_type"], lib["batch_size_ml"],
                lib["boil_time_min"], lib["efficiency_pct"],
                summary.og, summary.fg, summary.abv_pct, summary.ibu, summary.color_srm,
                json.dumps(spec_dict), lib["tags_json"], lib["notes"], now, now,
            ),
        )
        row = conn.execute("SELECT * FROM recipes WHERE id = ?", (rid,)).fetchone()

    return RecipeOut(
        **{k: row[k] for k in row.keys() if k not in ("recipe_spec_json", "tags_json")},
        recipe_spec=RecipeSpec(**json.loads(row["recipe_spec_json"])),
        tags=json.loads(row["tags_json"] or "[]"),
    )
