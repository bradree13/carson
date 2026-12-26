from __future__ import annotations

import sqlite3
from pathlib import Path
from unittest.mock import AsyncMock, patch

import httpx
import pytest
from fastapi.testclient import TestClient

from carson.db import get_db, init_db
from carson.engine.units import c_to_f, g_to_lb, g_to_oz
from carson.importers.morebeer_pdf import (
    canonicalize_morebeer_pdf_url,
    extract_pdf_url_from_morebeer_html,
    fetch_morebeer_pdf_url,
    parse_morebeer_pdf_bytes,
    validate_morebeer_pdf_url,
)


def _pdf_escape(text: str) -> str:
    return (
        text.replace("\\", "\\\\")
        .replace("(", "\\(")
        .replace(")", "\\)")
        .replace("•", "*")
        .replace("–", "-")
        .replace("—", "-")
        .replace("°", "")
        .replace("’", "'")
        .replace("®", "")
    )


def _build_pdf_bytes(pages: list[list[tuple[float, float, str]]]) -> bytes:
    """Build a minimal, valid multi-page PDF with exact (x, y) text positioning for deterministic tests."""
    objects: list[bytes] = []

    # 1: Catalog, 2: Pages, 3: Font
    page_obj_ids: list[int] = []
    content_obj_ids: list[int] = []
    next_id = 4
    for _ in pages:
        page_obj_ids.append(next_id)
        content_obj_ids.append(next_id + 1)
        next_id += 2

    objects.append(b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n")
    kids = " ".join(f"{pid} 0 R" for pid in page_obj_ids)
    objects.append(f"2 0 obj\n<< /Type /Pages /Kids [{kids}] /Count {len(pages)} >>\nendobj\n".encode("ascii"))
    objects.append(b"3 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n")

    for pid, cid, items in zip(page_obj_ids, content_obj_ids, pages):
        lines = []
        for x, y, txt in items:
            safe = _pdf_escape(txt)
            lines.append(f"BT /F1 10 Tf 1 0 0 1 {x:.1f} {y:.1f} Tm ({safe}) Tj ET")
        stream = ("\n".join(lines) + "\n").encode("latin-1", errors="replace")
        objects.append(
            f"{pid} 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            f"/Resources << /Font << /F1 3 0 R >> >> /Contents {cid} 0 R >>\nendobj\n".encode("ascii")
        )
        objects.append(
            f"{cid} 0 obj\n<< /Length {len(stream)} >>\nstream\n".encode("ascii")
            + stream
            + b"endstream\nendobj\n"
        )

    out = bytearray(b"%PDF-1.4\n")
    offsets: list[int] = [0]
    for obj in objects:
        offsets.append(len(out))
        out.extend(obj)
    xref_pos = len(out)
    out.extend(f"xref\n0 {len(objects) + 1}\n".encode("ascii"))
    out.extend(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        out.extend(f"{off:010d} 00000 n \n".encode("ascii"))
    out.extend(
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("ascii")
    )
    return bytes(out)


def _irish_red_pdf_bytes() -> bytes:
    p1 = [
        (442.3, 450.0, "CUT THIS OUT FOR"),
        (441.4, 434.0, "YOUR TAP HANDLE"),
        (36.0, 377.0, "IRISH RED ALE"),
        (345.7, 406.2, "SUGGESTED YEAST"),
        (350.1, 397.8, "White Labs: WLP004 Irish"),
        (367.5, 389.4, "Wyeast: 1084 Irish"),
        (356.0, 381.0, "Imperial: A10 Darkness"),
        (361.4, 372.6, "Omega: OYL005 Irish"),
        (344.7, 364.2, "CellarScience Dry: ENGLISH"),
        (344.2, 355.8, "Fermentis Dry: S-04 English"),
        (59.1, 319.9, "LME KIT"),
        (198.3, 320.0, "DME KIT"),
        (335.2, 319.9, "ALL-GRAIN KIT"),
        (44.6, 305.0, "7 lbs Ultralight Liquid Extract"),
        (185.0, 305.0, "6 lbs Light Dry Extract"),
        (321.9, 305.0, "10 lbs 2-Row"),
        (35.6, 288.0, "SPECIALTY MALTS:"),
        (176.0, 288.0, "SPECIALTY MALTS:"),
        (312.9, 288.0, "SPECIALTY MALTS:"),
        (44.6, 275.0, "1 lb Crystal 120L"),
        (185.0, 275.0, "1 lb Crystal 120L"),
        (321.9, 275.0, "1 lb Crystal 120L"),
        (44.6, 262.0, "8 oz Abbey"),
        (185.0, 262.0, "8 oz Abbey"),
        (321.9, 262.0, "8 oz Abbey"),
        (44.6, 249.0, "8 oz Caramunich"),
        (185.0, 249.0, "8 oz Caramunich"),
        (321.9, 249.0, "8 oz Caramunich"),
        (44.6, 236.0, "2 oz Roasted Barley"),
        (185.0, 236.0, "2 oz Roasted Barley"),
        (321.9, 236.0, "2 oz Roasted Barley"),
        (44.6, 223.0, "2 oz Special B"),
        (185.0, 223.0, "2 oz Special B"),
        (321.9, 223.0, "2 oz Special B"),
        (57.9, 171.0, "HOPS"),
        (68.0, 156.4, "1.5 oz Northern Brewer - Boil 60 min"),
        (68.0, 142.4, "2 oz Willamette - Boil last 1 min"),
        (57.9, 105.1, "Other Additions"),
        (68.0, 89.5, "Clarifier - Boil last 5 min"),
        (386.0, 31.8, "XKIT145"),
    ]
    p2 = [
        (36.0, 726.7, "IRISH RED ALE"),
        (36.1, 684.5, "RECIPE TIPS"),
        (36.0, 667.1, "If you are brewing the all-grain version we suggest mashing at 153F."),
        (36.0, 652.1, "We suggest a fermentation temperature close to 68F."),
        (36.0, 538.0, "Brewing ALL-GRAIN?"),
        (320.0, 667.1, "APPEARANCE"),
        (59.4, 331.3, "BEER STATS"),
        (56.9, 313.0, "EST. Original Gravity"),
        (56.9, 297.0, "1.046-53"),
        (56.9, 243.0, "SRM: 20-22"),
        (57.9, 219.0, "IBU's: 39-46"),
        (57.9, 193.0, "EST. ABV %: 4.5-5"),
    ]
    return _build_pdf_bytes([p1, p2])


def _pliny_two_col_hops_pdf_bytes() -> bytes:
    p1 = [
        (38.6, 390.1, "RUSSIAN RIVER'S"),
        (38.6, 365.1, "PLINY THE ELDER DOUBLE IPA"),
        (345.7, 406.2, "SUGGESTED YEAST"),
        (337.4, 397.8, "White Labs: WLP001 California"),
        (355.8, 364.2, "CellarScience Dry: CALI"),
        (335.6, 355.8, "Fermentis Dry: US-05 American"),
        (59.1, 319.9, "LME KIT"),
        (197.3, 320.0, "DME KIT"),
        (330.2, 319.9, "ALL-GRAIN KIT"),
        (44.6, 305.0, "9 lbs Ultralight Liquid Extract"),
        (184.0, 305.0, "7.5 lbs Light Dry Extract"),
        (316.9, 305.0, "13 lbs 2-Row"),
        (316.9, 292.0, "1 lb Carapils"),
        (307.9, 275.0, "SPECIALTY MALTS:"),
        (316.9, 262.0, "6 oz Crystal 40L"),
        (57.9, 214.0, "HOPS"),
        (68.0, 199.4, "2 oz Whole Cascade - (see recipe tips pg. 2)"),
        (253.1, 199.4, "3 oz Columbus - Dry hops, added post"),
        (68.0, 185.4, "2 oz Magnum - Boil 90 min"),
        (253.1, 185.4, "fermentation 3-7 days before packaging"),
        (68.0, 171.4, "1 oz Simcoe - Boil last 45 min"),
        (253.1, 171.4, "1 oz Centennial - Dry hops, added post"),
        (68.0, 157.4, "1 oz Columbus - Boil last 30 min"),
        (253.1, 157.4, "fermentation 3-7 days before packaging"),
        (68.0, 143.4, "2 oz Centennial - Add at flameout/0 minutes"),
        (57.9, 91.1, "Other Additions"),
        (68.0, 75.5, "8 oz Maltodextrin (Extract Only) - Boil for 60 min"),
        (68.0, 61.5, "1 lb Corn Sugar - added in last 10 min of boil"),
        (68.0, 47.5, "Clarifier - Boil last 5 min"),
        (384.5, 31.8, "XKIT774"),
    ]
    p2 = [
        (36.1, 696.5, "RECIPE TIPS"),
        (36.0, 679.6, "For the all-grain version, add the whole hops directly to your mash tun."),
        (36.0, 664.6, "Begin your 90-minute boil. The suggested mash temp is 151F."),
        (36.0, 649.6, "We recommend a fermentation temperature in the 66-68F range."),
        (36.0, 509.0, "Brewing ALL-GRAIN?"),
        (59.4, 331.3, "BEER STATS"),
        (56.9, 313.0, "EST. Original Gravity"),
        (56.9, 297.0, "1.070-74"),
        (56.9, 243.0, "SRM: 10"),
        (57.9, 219.0, "IBU's: 100"),
        (57.9, 193.0, "EST. ABV %: 8"),
    ]
    return _build_pdf_bytes([p1, p2])


def _two_col_stout_pdf_bytes() -> bytes:
    p1 = [
        (47.4, 377.0, "Oatmeal stout"),
        (330.0, 405.0, "SUGGESTED YEAST"),
        (320.0, 395.0, "White labs: WLP002 English"),
        (320.0, 385.0, "Lallemand Dry: London ESB"),
        (73.0, 331.3, "Mini Mash (KIT320)"),
        (261.4, 331.3, "ALL-GRAIN (KIT477)"),
        (73.0, 314.3, "6 lbs Ultralight Malt Extract"),
        (261.4, 316.3, "10 lbs 2-Row Pale"),
        (73.3, 281.5, "SPECIALTY MALTS"),
        (261.8, 281.5, "SPECIALTY MALTS"),
        (73.3, 265.6, "2 lbs 2-Row Pale"),
        (261.8, 265.6, "1 lb Flaked Oats"),
        (261.8, 248.6, "8 oz Chocolate"),
        (76.5, 115.4, "HOPS"),
        (76.5, 97.2, "1.5 oz Northern Brewer - Boil 60 min"),
        (76.5, 54.4, "OTHER ADDITIONS"),
        (76.5, 36.7, "Clarifier - Boil last 5 min"),
    ]
    p2 = [
        (36.0, 684.0, "RECIPE TIPS"),
        (36.0, 668.0, "For the all-grain version, the suggested mash temperature is 153F. Ferment at 68-70F."),
        (59.0, 330.0, "BEER STATS"),
        (57.0, 312.0, "EST. Original Gravity"),
        (57.0, 296.0, "1.058-62"),
        (57.0, 242.0, "SRM: 34-38"),
        (57.0, 218.0, "IBU's: 38-42"),
        (57.0, 192.0, "EST. ABV %: 5.7"),
    ]
    return _build_pdf_bytes([p1, p2])


# ---------------------------------------------------------------------------
# URL Validation & HTML Auto-Resolution Tests
# ---------------------------------------------------------------------------

def test_validate_morebeer_pdf_url_allows_expected_hosts():
    assert validate_morebeer_pdf_url(
        "//morebeer.com/cdn/shop/files/KIT145.pdf?v=123"
    ) == "https://morebeer.com/cdn/shop/files/KIT145.pdf?v=123"
    assert validate_morebeer_pdf_url(
        "http://www.morebeer.com/cdn/shop/files/KIT145.pdf"
    ) == "https://www.morebeer.com/cdn/shop/files/KIT145.pdf"
    assert validate_morebeer_pdf_url(
        "https://cdn.shopify.com/s/files/1/0000/KIT145.pdf"
    ) == "https://cdn.shopify.com/s/files/1/0000/KIT145.pdf"
    assert canonicalize_morebeer_pdf_url(
        "https://morebeer.com/cdn/shop/files/KIT145.pdf?v=9999"
    ) == "https://morebeer.com/cdn/shop/files/KIT145.pdf"


@pytest.mark.parametrize(
    "bad_url",
    [
        "",
        "http://127.0.0.1/secret.pdf",
        "http://localhost:8085/api/v1/settings",
        "https://evil.example.com/kit.pdf",
        "file:///etc/passwd",
        "ftp://morebeer.com/kit.pdf",
    ],
)
def test_validate_morebeer_pdf_url_blocks_ssrf(bad_url: str):
    with pytest.raises(ValueError):
        validate_morebeer_pdf_url(bad_url)


def test_extract_pdf_url_from_morebeer_product_html():
    html = """
    <html><body>
      <a href="//morebeer.com/cdn/shop/files/All-Grain-Brewing_abc.pdf?v=1">All Grain Brewing</a>
      <a href="//morebeer.com/cdn/shop/files/KIT145-KIT445-Irish-Red-Ale_QR.pdf?v=2">KIT145-KIT445-Irish Red Ale(QR)</a>
    </body></html>
    """
    found = extract_pdf_url_from_morebeer_html(html, "https://morebeer.com/products/irish-red-ale")
    assert found == "https://morebeer.com/cdn/shop/files/KIT145-KIT445-Irish-Red-Ale_QR.pdf?v=2"


# ---------------------------------------------------------------------------
# Deterministic Coordinate-Aware PDF Parser Tests
# ---------------------------------------------------------------------------

def test_parse_morebeer_3col_pdf_extracts_only_all_grain_and_dry_yeast():
    res = parse_morebeer_pdf_bytes(
        _irish_red_pdf_bytes(),
        source_url="https://morebeer.com/cdn/shop/files/KIT145-KIT445-Irish-Red-Ale_QR.pdf?v=42",
    )
    rec = res.recipe
    assert rec.name == "Irish Red Ale"
    assert rec.source_type == "morebeer"
    assert rec.recipe_type == "All Grain"
    assert rec.boil_time_min == 60
    assert rec.source_external_id == "https://morebeer.com/cdn/shop/files/KIT145-KIT445-Irish-Red-Ale_QR.pdf"

    # Strictly All-Grain fermentables — ZERO Liquid/Dry Extract!
    ferm_names = [f.name for f in rec.recipe_spec.fermentables]
    assert ferm_names == [
        "2-Row",
        "Crystal 120L",
        "Abbey",
        "Caramunich",
        "Roasted Barley",
        "Special B",
    ]
    assert not any("extract" in n.lower() for n in ferm_names)
    assert round(g_to_lb(rec.recipe_spec.fermentables[0].amount_g), 2) == 10.0

    # Strictly Dry Yeast ONLY — ZERO White Labs / Wyeast / Imperial / Omega!
    assert len(rec.recipe_spec.yeasts) == 1
    assert rec.recipe_spec.yeasts[0].form == "dry"
    assert rec.recipe_spec.yeasts[0].name == "CellarScience ENGLISH"
    assert len(res.yeast_alternatives) == 1
    assert res.yeast_alternatives[0].form == "dry"
    assert res.yeast_alternatives[0].name == "Fermentis S-04 English"

    # Hops & Miscs
    assert [(h.name, h.use, h.time_min) for h in rec.recipe_spec.hops] == [
        ("Northern Brewer", "boil", 60.0),
        ("Willamette", "boil", 1.0),
    ]
    assert len(rec.recipe_spec.miscs) == 1
    assert rec.recipe_spec.miscs[0].name == "Clarifier"
    assert rec.recipe_spec.miscs[0].time_min == 5.0

    # Page 2 Mash, Ferm & Published Beer Stats
    assert round(c_to_f(rec.recipe_spec.mash_steps[0].target_temp_c), 0) == 153.0
    assert round(c_to_f(rec.recipe_spec.fermentation_steps[0].target_temp_c), 0) == 68.0
    assert res.published_specs is not None
    assert res.published_specs.og == pytest.approx(1.050, abs=0.001)
    assert res.published_specs.srm == pytest.approx(21.0, abs=0.1)
    assert res.published_specs.ibu == pytest.approx(42.5, abs=0.1)
    assert res.published_specs.abv_pct == pytest.approx(4.75, abs=0.05)


def test_parse_morebeer_2col_hops_skips_extract_only_and_detects_mash_hop():
    res = parse_morebeer_pdf_bytes(_pliny_two_col_hops_pdf_bytes())
    rec = res.recipe
    assert rec.name == "Russian River's Pliny the Elder Double IPA"
    assert rec.boil_time_min == 90

    # Extract-only Maltodextrin skipped; Corn Sugar promoted into fermentables
    ferm_names = [f.name for f in rec.recipe_spec.fermentables]
    assert ferm_names == ["2-Row", "Carapils", "Crystal 40L", "Corn Sugar"]
    assert not any("maltodextrin" in n.lower() for n in ferm_names)

    # Only Dry Yeasts extracted
    assert rec.recipe_spec.yeasts[0].name == "CellarScience CALI"
    assert [y.name for y in res.yeast_alternatives] == ["Fermentis US-05 American"]

    # Both hop columns parsed, wrapped dry-hop continuation joined, whole hop mapped to mash
    hops = rec.recipe_spec.hops
    assert len(hops) == 7
    assert hops[0].name == "Cascade"
    assert hops[0].form == "leaf"
    assert hops[0].use == "mash"
    assert hops[1].name == "Magnum"
    assert hops[1].time_min == 90.0
    assert hops[4].name == "Centennial"
    assert hops[4].use == "flameout"
    assert hops[5].name == "Columbus"
    assert hops[5].use == "dry_hop"
    assert hops[5].dry_hop_day == 5
    assert round(g_to_oz(hops[5].amount_g), 1) == 3.0


def test_parse_morebeer_2col_mini_mash_all_grain_template():
    res = parse_morebeer_pdf_bytes(_two_col_stout_pdf_bytes())
    rec = res.recipe
    assert rec.name == "Oatmeal Stout"
    assert "KIT477" in rec.tags
    assert [f.name for f in rec.recipe_spec.fermentables] == ["2-Row Pale", "Flaked Oats", "Chocolate"]
    assert len(rec.recipe_spec.yeasts) == 1
    assert rec.recipe_spec.yeasts[0].name == "Lallemand London ESB"
    assert rec.recipe_spec.yeasts[0].form == "dry"
    assert res.yeast_alternatives == []


def test_parse_morebeer_rejects_pdf_without_all_grain_section():
    extract_only_pdf = _build_pdf_bytes(
        [
            [
                (36.0, 380.0, "EXTRACT ONLY KIT"),
                (59.0, 320.0, "LME KIT"),
                (44.0, 305.0, "7 lbs Ultralight Liquid Extract"),
            ]
        ]
    )
    with pytest.raises(ValueError, match="ALL-GRAIN"):
        parse_morebeer_pdf_bytes(extract_only_pdf)


@pytest.mark.asyncio
async def test_fetch_morebeer_resolves_product_page_html_to_pdf():
    pdf_bytes = _irish_red_pdf_bytes()
    product_html = (
        '<html><body><a href="//morebeer.com/cdn/shop/files/KIT145-KIT445-Irish-Red-Ale_QR.pdf?v=1">'
        "Recipe Sheet</a></body></html>"
    )

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith(".pdf"):
            return httpx.Response(200, content=pdf_bytes, headers={"content-type": "application/pdf"})
        return httpx.Response(200, text=product_html, headers={"content-type": "text/html"})

    res = await fetch_morebeer_pdf_url(
        "https://morebeer.com/products/irish-red-ale-5-gallon-beer-recipe-kit-allgrain",
        transport=httpx.MockTransport(handler),
    )
    assert res.recipe.name == "Irish Red Ale"
    assert res.recipe.source_url.endswith(".pdf?v=1")


@pytest.mark.asyncio
async def test_fetch_morebeer_blocks_redirect_to_disallowed_host():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(302, headers={"location": "http://127.0.0.1:8085/internal"})

    with pytest.raises(ValueError, match="MoreBeer"):
        await fetch_morebeer_pdf_url(
            "https://morebeer.com/cdn/shop/files/KIT145.pdf",
            transport=httpx.MockTransport(handler),
        )


# ---------------------------------------------------------------------------
# FastAPI Endpoint & Legacy SQLite Migration Tests
# ---------------------------------------------------------------------------

def test_morebeer_pdf_api_preview_commit_filter_and_file_upload(client: TestClient):
    pdf_bytes = _irish_red_pdf_bytes()
    parsed_result = parse_morebeer_pdf_bytes(
        pdf_bytes,
        source_url="https://morebeer.com/cdn/shop/files/KIT145-KIT445-Irish-Red-Ale_QR.pdf?v=9",
    )

    with patch(
        "carson.routers.library.fetch_morebeer_pdf_url",
        new=AsyncMock(return_value=parsed_result),
    ):
        resp = client.post(
            "/api/v1/library/import/morebeer-pdf",
            json={"url": "https://morebeer.com/cdn/shop/files/KIT145-KIT445-Irish-Red-Ale_QR.pdf?v=9"},
        )
    assert resp.status_code == 200, resp.text
    preview = resp.json()
    assert preview["recipe"]["source_type"] == "morebeer"
    assert preview["recipe"]["name"] == "Irish Red Ale"
    assert preview["recipe"]["recipe_spec"]["yeasts"][0]["form"] == "dry"
    assert len(preview["yeast_alternatives"]) == 1
    assert preview["duplicate_library_id"] is None

    # Commit to Recipe Library
    save_resp = client.post("/api/v1/library", json=preview["recipe"])
    assert save_resp.status_code == 201, save_resp.text
    saved = save_resp.json()
    assert saved["source_type"] == "morebeer"

    # Filter Library by source_type=morebeer
    list_resp = client.get("/api/v1/library", params={"source_type": "morebeer"})
    assert list_resp.status_code == 200
    items = list_resp.json()
    assert len(items) == 1
    assert items[0]["id"] == saved["id"]

    # Re-preview detects duplicate_library_id
    with patch(
        "carson.routers.library.fetch_morebeer_pdf_url",
        new=AsyncMock(return_value=parsed_result),
    ):
        dup_resp = client.post(
            "/api/v1/library/import/morebeer-pdf",
            json={"url": "https://morebeer.com/cdn/shop/files/KIT145-KIT445-Irish-Red-Ale_QR.pdf?v=999"},
        )
    assert dup_resp.status_code == 200
    assert dup_resp.json()["duplicate_library_id"] == saved["id"]

    # File upload .pdf also works
    up_resp = client.post(
        "/api/v1/library/import/file?commit=true",
        files={"file": ("KIT477-Oatmeal-Stout.pdf", _two_col_stout_pdf_bytes(), "application/pdf")},
    )
    assert up_resp.status_code == 200, up_resp.text
    assert up_resp.json()["imported_count"] == 1


def test_sqlite_migration_upgrades_legacy_library_recipes_check_constraint(tmp_path: Path):
    legacy_db = tmp_path / "legacy_v19.db"
    conn = sqlite3.connect(str(legacy_db))
    conn.executescript(
        """
        CREATE TABLE library_recipes (
            id                 TEXT PRIMARY KEY,
            name               TEXT NOT NULL,
            author             TEXT DEFAULT '',
            style_name         TEXT DEFAULT '',
            style_category     TEXT DEFAULT '',
            recipe_type        TEXT NOT NULL DEFAULT 'All Grain',
            source_type        TEXT NOT NULL CHECK (source_type IN ('brewfather', 'aha', 'beerxml', 'beerjson', 'manual')),
            source_external_id TEXT,
            source_url         TEXT DEFAULT '',
            batch_size_ml      REAL NOT NULL,
            boil_time_min      INTEGER NOT NULL DEFAULT 60,
            efficiency_pct     REAL NOT NULL DEFAULT 75.0,
            og                 REAL,
            fg                 REAL,
            abv_pct            REAL,
            ibu                REAL,
            color_srm          REAL,
            recipe_spec_json   TEXT NOT NULL,
            raw_import_payload TEXT,
            tags_json          TEXT NOT NULL DEFAULT '[]',
            notes              TEXT DEFAULT '',
            imported_at        TEXT NOT NULL,
            updated_at         TEXT NOT NULL,
            UNIQUE(source_type, source_external_id)
        );
        INSERT INTO library_recipes (
            id, name, source_type, batch_size_ml, recipe_spec_json, imported_at, updated_at
        ) VALUES (
            'lib-1', 'Legacy IPA', 'aha', 18927.06, '{}', '2026-01-01T00:00:00Z', '2026-01-01T00:00:00Z'
        );
        """
    )
    conn.commit()
    conn.close()

    # Running init_db must upgrade library_recipes CHECK constraint and keep existing rows
    init_db(legacy_db)

    with get_db(legacy_db) as migrated:
        legacy_row = migrated.execute("SELECT name, source_type FROM library_recipes WHERE id = 'lib-1'").fetchone()
        assert legacy_row["name"] == "Legacy IPA"
        migrated.execute(
            """
            INSERT INTO library_recipes (
                id, name, source_type, batch_size_ml, recipe_spec_json, imported_at, updated_at
            ) VALUES (
                'lib-2', 'Irish Red Ale', 'morebeer', 18927.06, '{}', '2026-12-24T00:00:00Z', '2026-12-24T00:00:00Z'
            )
            """
        )
        mb_row = migrated.execute("SELECT source_type FROM library_recipes WHERE id = 'lib-2'").fetchone()
        assert mb_row["source_type"] == "morebeer"
