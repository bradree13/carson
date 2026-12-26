from __future__ import annotations

import io
import re
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urljoin, urlparse, urlunparse

import httpx
from bs4 import BeautifulSoup
from pypdf import PdfReader

from carson.engine.units import f_to_c, gal_to_ml, kg_to_g, lb_to_g, oz_to_g
from carson.importers.malt_lookup import guess_malt_specs
from carson.schemas import (
    FermentationStep,
    LibraryRecipeIn,
    MashStep,
    PublishedRecipeSpecs,
    RecipeFermentable,
    RecipeHop,
    RecipeMisc,
    RecipeSpec,
    RecipeYeast,
)

ALLOWED_MOREBEER_HOSTS = {
    "morebeer.com",
    "www.morebeer.com",
    "cdn.morebeer.com",
    "cdn.shopify.com",
    "moreflavor.com",
    "www.moreflavor.com",
}

MAX_PDF_BYTES = 25 * 1024 * 1024  # 25 MB safety cap
MAX_REDIRECTS = 5

FETCH_HEADERS = {
    "User-Agent": "CarsonBreweryManager/0.1 (+https://github.com/bradree13/carson)",
    "Accept": "application/pdf,text/html;q=0.9,*/*;q=0.8",
}

# Typical hop alpha acid (%) reference table for MoreBeer kits (which omit lot AA%)
_HOP_AA_REFERENCE: list[tuple[str, float]] = [
    (r"admiral", 14.5),
    (r"amarillo", 9.0),
    (r"apollo", 17.0),
    (r"azacca", 15.0),
    (r"bravo", 15.5),
    (r"bullion", 8.0),
    (r"cascade", 5.5),
    (r"cashmere", 8.5),
    (r"centennial", 10.0),
    (r"challenger", 7.5),
    (r"chinook", 13.0),
    (r"citra", 12.0),
    (r"cluster", 7.0),
    (r"columbus|ctz|tomahawk|zeus", 14.5),
    (r"comet", 9.5),
    (r"crystal", 4.0),
    (r"east kent golding|kent golding|ekg|golding", 5.0),
    (r"el dorado", 15.0),
    (r"fuggle", 4.5),
    (r"galaxy", 14.0),
    (r"galena", 12.5),
    (r"hallertau blanc", 10.0),
    (r"hallertau|hallertauer|mittelfruh|mittelfrüh", 4.0),
    (r"hersbrucker", 3.5),
    (r"horizon", 12.0),
    (r"huell melon", 7.0),
    (r"idaho\s*7", 13.0),
    (r"liberty", 4.3),
    (r"loral", 11.5),
    (r"magnum", 13.0),
    (r"mandarina bavaria", 8.5),
    (r"mosaic", 12.0),
    (r"motueka", 7.0),
    (r"mt\.?\s*hood|mount hood", 5.5),
    (r"nelson sauvin", 12.5),
    (r"northern brewer", 8.5),
    (r"nugget", 13.0),
    (r"pacific gem", 15.0),
    (r"perle", 7.5),
    (r"polaris", 20.0),
    (r"saaz", 3.5),
    (r"sabro", 14.0),
    (r"santiam", 6.0),
    (r"simcoe", 13.0),
    (r"sorachi ace", 13.0),
    (r"spalt", 4.5),
    (r"sterling", 7.5),
    (r"strata", 12.5),
    (r"styrian golding|celeia|bobek", 5.0),
    (r"summit", 17.0),
    (r"target", 11.0),
    (r"tettnang|tettnanger", 4.5),
    (r"tradition", 5.5),
    (r"vanguard", 5.5),
    (r"vic secret", 15.5),
    (r"warrior", 15.5),
    (r"willamette", 5.0),
]

# Typical dry yeast attenuation (%) and fermentation temperature (°C) ranges
_DRY_YEAST_REFERENCE: list[tuple[str, float, float, float]] = [
    (r"\b(?:us-?05|cali|bry-?97|m44)\b", 81.0, 15.0, 22.0),
    (r"\b(?:s-?04|english|london\s*esb|windsor|m36|m15)\b", 74.0, 15.0, 22.0),
    (r"\b(?:w-?34/70|34/70|berlin|diamond|m84|m76)\b", 83.0, 9.0, 15.0),
    (r"\b(?:s-?23|german|m54)\b", 81.0, 10.0, 15.0),
    (r"\b(?:nectar|new\s*england|verdant|m66|s-?33)\b", 76.0, 18.0, 22.0),
    (r"\b(?:monk|abbey|be-?256|t-?58|m47|m31|m41)\b", 82.0, 18.0, 25.0),
    (r"\b(?:be-?134|belle\s*saison|saison|m29)\b", 88.0, 18.0, 28.0),
    (r"\b(?:wb-?06|munich\s*classic|wheat|m20)\b", 77.0, 18.0, 24.0),
    (r"\b(?:k-?97|kolsch|kölsch|m97)\b", 79.0, 15.0, 20.0),
    (r"\b(?:nottingham|notty|m42)\b", 80.0, 14.0, 21.0),
    (r"\b(?:voss|kveik|lutra|m12)\b", 80.0, 25.0, 38.0),
]

_LIQUID_YEAST_LABS = (
    "white labs",
    "wyeast",
    "imperial",
    "omega",
    "giga",
    "gigayeast",
    "bootleg",
    "escarpment",
    "east coast yeast",
    "inland island",
)

_DRY_YEAST_BRANDS = (
    "fermentis",
    "cellarscience",
    "lallemand",
    "lalbrew",
    "mangrove jack",
    "danstar",
    "muntons",
    "safale",
    "saflager",
    "safbrew",
)

_SUGAR_ADDITION_RE = re.compile(
    r"\b(?:corn\s*sugar|dextrose|candi\s*(?:sugar|syrup)|brown\s*sugar|turbinado|demerara|"
    r"table\s*sugar|cane\s*sugar|sucrose|lactose|milk\s*sugar|honey|molasses|maple\s*syrup|"
    r"maltodextrin|belgian\s*candi|invert\s*sugar)\b",
    re.I,
)

_ACRONYM_TOKENS = {
    "IPA": "IPA",
    "DIPA": "DIPA",
    "IIPA": "IIPA",
    "APA": "APA",
    "NE": "NE",
    "NEIPA": "NEIPA",
    "ESB": "ESB",
    "SMASH": "SMaSH",
    "RIS": "RIS",
    "CDA": "CDA",
    "IPL": "IPL",
    "ABV": "ABV",
    "USA": "USA",
    "UK": "UK",
    "US": "US",
}


@dataclass
class _TextRun:
    x: float
    y: float
    text: str
    raw_text: str = ""



@dataclass
class MoreBeerParseResult:
    recipe: LibraryRecipeIn
    warnings: list[str] = field(default_factory=list)
    published_specs: PublishedRecipeSpecs | None = None
    yeast_alternatives: list[RecipeYeast] = field(default_factory=list)
    fermentation_alternatives: dict[str, list[FermentationStep]] = field(default_factory=dict)


# ---------------------------------------------------------------------------
# URL Validation & Canonicalization (SSRF Guard)
# ---------------------------------------------------------------------------

def validate_morebeer_pdf_url(url: str) -> str:
    """Validate that a URL points to an allowlisted MoreBeer / Shopify CDN host over http(s)."""
    cleaned = (url or "").strip()
    if not cleaned:
        raise ValueError("MoreBeer PDF URL is required.")
    if cleaned.startswith("//"):
        cleaned = "https:" + cleaned
    elif not re.match(r"^https?://", cleaned, re.I):
        if any(cleaned.lower().startswith(h) for h in ALLOWED_MOREBEER_HOSTS):
            cleaned = "https://" + cleaned
        else:
            raise ValueError(
                "URL must begin with https://morebeer.com/... or https://cdn.shopify.com/..."
            )

    parsed = urlparse(cleaned)
    if parsed.scheme not in ("http", "https"):
        raise ValueError("Only http(s) URLs are supported for MoreBeer PDF import.")

    host = (parsed.hostname or "").lower()
    if host not in ALLOWED_MOREBEER_HOSTS:
        raise ValueError(
            "Only MoreBeer recipe PDF URLs (morebeer.com / cdn.shopify.com) are supported."
        )

    if parsed.scheme == "http":
        cleaned = "https://" + cleaned[len("http://"):]
    return cleaned


def canonicalize_morebeer_pdf_url(url: str) -> str:
    """Strip cache-busting query strings (e.g., ?v=123456) for stable deduplication."""
    if not url:
        return ""
    parsed = urlparse(url.strip())
    return urlunparse((parsed.scheme or "https", parsed.netloc.lower(), parsed.path, "", "", ""))


def extract_pdf_url_from_morebeer_html(html: str, base_url: str) -> str | None:
    """Locate the kit recipe sheet PDF URL on a MoreBeer product page HTML."""
    soup = BeautifulSoup(html, "html.parser")
    candidates: list[tuple[int, str]] = []
    for a in soup.find_all("a", href=True):
        href = str(a["href"]).strip()
        if ".pdf" not in href.lower():
            continue
        abs_url = urljoin(base_url, href)
        low_href = abs_url.lower()
        low_txt = a.get_text(" ", strip=True).lower()

        # Skip generic brewing instruction guides
        if any(
            skip in low_href
            for skip in (
                "all-grain-brewing",
                "all_grain_brewing",
                "extract-brewing",
                "extract_brewing",
                "mini-mash-brewing",
            )
        ):
            continue

        score = 1
        if "kit" in low_href or "kit" in low_txt:
            score += 10
        if any(tag in low_href for tag in ("_qr", "_web", "recipe", "2024", "2025", "2026")):
            score += 3
        candidates.append((score, abs_url))

    if not candidates:
        return None
    candidates.sort(key=lambda pair: pair[0], reverse=True)
    for _score, cand in candidates:
        try:
            return validate_morebeer_pdf_url(cand)
        except ValueError:
            continue
    return None


async def _get_with_safe_redirects(
    client: httpx.AsyncClient,
    start_url: str,
) -> tuple[httpx.Response, str]:
    """Fetch a URL while validating every redirect hop against the MoreBeer SSRF allowlist."""
    current = validate_morebeer_pdf_url(start_url)
    for _ in range(MAX_REDIRECTS + 1):
        resp = await client.get(current, follow_redirects=False)
        if resp.status_code in (301, 302, 303, 307, 308):
            location = resp.headers.get("location")
            if not location:
                break
            current = validate_morebeer_pdf_url(urljoin(current, location))
            continue
        resp.raise_for_status()
        if len(resp.content) > MAX_PDF_BYTES:
            raise ValueError(f"Downloaded file exceeds {MAX_PDF_BYTES // (1024 * 1024)} MB safety limit.")
        return resp, current
    raise ValueError("Too many redirects while fetching MoreBeer PDF URL.")


async def fetch_morebeer_pdf_url(
    url: str,
    transport: httpx.AsyncBaseTransport | None = None,
) -> MoreBeerParseResult:
    """Fetch a MoreBeer recipe kit PDF (or resolve one from a MoreBeer product page) and parse it."""
    safe_url = validate_morebeer_pdf_url(url)
    client_kwargs: dict[str, Any] = {
        "timeout": 25.0,
        "headers": FETCH_HEADERS,
    }
    if transport is not None:
        client_kwargs["transport"] = transport

    async with httpx.AsyncClient(**client_kwargs) as client:
        resp, final_url = await _get_with_safe_redirects(client, safe_url)
        raw = resp.content
        content_type = (resp.headers.get("content-type") or "").lower()

        if not raw.startswith(b"%PDF"):
            # If the user pasted a MoreBeer product page URL, auto-resolve the linked kit PDF
            if "html" in content_type or b"<html" in raw[:2048].lower() or b"<!doctype" in raw[:2048].lower():
                pdf_url = extract_pdf_url_from_morebeer_html(
                    raw.decode("utf-8", errors="replace"),
                    base_url=final_url,
                )
                if not pdf_url:
                    raise ValueError(
                        "No MoreBeer recipe kit PDF link was found on that product page. "
                        "Paste the direct .pdf link to the kit instruction sheet instead."
                    )
                resp, final_url = await _get_with_safe_redirects(client, pdf_url)
                raw = resp.content

        if not raw.startswith(b"%PDF"):
            raise ValueError("The provided URL did not return a valid PDF document.")

        return parse_morebeer_pdf_bytes(raw, source_url=final_url)


# ---------------------------------------------------------------------------
# Coordinate-Aware PDF Text Extraction & Formatting Helpers
# ---------------------------------------------------------------------------

def _extract_page_runs(page: Any) -> list[_TextRun]:
    """Extract upright text runs with exact user-space (x, y) coordinates via pypdf visitor_text."""
    runs: list[_TextRun] = []

    def visitor(text: str, cm: list[float], tm: list[float], _font_dict: Any, _font_size: float) -> None:
        cleaned = re.sub(r"\s+", " ", text or "").strip()
        if not cleaned:
            return
        # Combined affine transform (cm * tm)
        # Matrix layout: [a, b, c, d, e, f]
        b = cm[1] * tm[0] + cm[3] * tm[1]
        c = cm[0] * tm[2] + cm[2] * tm[3]
        # Skip rotated text (e.g. vertical tap-handle cutout label on right edge)
        if abs(b) > 0.1 or abs(c) > 0.1:
            return
        x = cm[0] * tm[4] + cm[2] * tm[5] + cm[4]
        y = cm[1] * tm[4] + cm[3] * tm[5] + cm[5]
        runs.append(_TextRun(x=float(x), y=float(y), text=cleaned, raw_text=text or ""))

    page.extract_text(visitor_text=visitor)
    return runs


def _group_runs_into_rows(
    runs: list[_TextRun],
    y_tol: float = 3.5,
    preserve_kerning: bool = False,
) -> list[tuple[float, float, str]]:
    """Group runs on the same baseline into (min_x, avg_y, text) rows sorted top-to-bottom."""
    if not runs:
        return []
    ordered = sorted(runs, key=lambda r: (-r.y, r.x))
    groups: list[list[_TextRun]] = []
    for run in ordered:
        if not groups or abs(groups[-1][0].y - run.y) > y_tol:
            groups.append([run])
        else:
            groups[-1].append(run)

    rows: list[tuple[float, float, str]] = []
    for grp in groups:
        grp.sort(key=lambda r: r.x)
        if preserve_kerning:
            buf = ""
            for r in grp:
                raw = r.raw_text if r.raw_text else r.text
                if not buf:
                    buf = raw
                else:
                    # Insert space only if PDF text had whitespace or previous run ended with punctuation
                    if buf[-1].isspace() or raw[0].isspace() or buf.rstrip()[-1:] in (":", "•", "-", "–"):
                        buf = buf.rstrip() + " " + raw.lstrip()
                    else:
                        buf = buf + raw
            joined = re.sub(r"\s+", " ", buf).strip()
        else:
            parts = [r.text for r in grp if r.text]
            joined = re.sub(r"\s+", " ", " ".join(parts)).strip()
        if joined:
            min_x = grp[0].x
            avg_y = sum(r.y for r in grp) / len(grp)
            rows.append((min_x, avg_y, joined))
    return rows


def _smart_title_case(raw: str) -> str:
    """Normalize ALL-CAPS or mixed-case MoreBeer PDF titles while preserving brewing acronyms."""
    s = re.sub(r"\s+", " ", raw.replace("’", "'")).strip()
    if not s:
        return "MoreBeer All-Grain Kit"

    # Normalize mixed-case titles (e.g. 'Oatmeal stout', 'Cali Mountain PALE ALE')
    alpha = [ch for ch in s if ch.isalpha()]
    if alpha:
        upper_ratio = sum(1 for ch in alpha if ch.isupper()) / len(alpha)
        lower_ratio = sum(1 for ch in alpha if ch.islower()) / len(alpha)
        if 0.15 < upper_ratio < 0.85 and lower_ratio > 0.15:
            words = s.split(" ")
            out_words = []
            for idx, w in enumerate(words):
                key = re.sub(r"[^A-Za-z]", "", w).upper()
                if key in _ACRONYM_TOKENS and w.upper() == w:
                    out_words.append(w.replace(key, _ACRONYM_TOKENS[key]))
                elif w.isupper() and len(key) >= 2:
                    out_words.append(w.capitalize())
                elif w.islower() and (idx == 0 or w not in {"the", "of", "and", "in", "a", "an", "for", "with"}):
                    out_words.append(w.capitalize())
                else:
                    out_words.append(w)
            return " ".join(out_words)

    minor = {"the", "of", "and", "in", "a", "an", "for", "with", "to", "on"}
    words = s.split(" ")
    out: list[str] = []
    for idx, word in enumerate(words):
        m = re.match(r"^([^A-Za-z0-9]*)([A-Za-z0-9'’\-]+)([^A-Za-z0-9]*)$", word)
        if not m:
            out.append(word)
            continue
        pre, core, post = m.groups()
        core_upper = core.upper()
        if core_upper in _ACRONYM_TOKENS:
            out.append(f"{pre}{_ACRONYM_TOKENS[core_upper]}{post}")
            continue
        low = core.lower()
        if idx > 0 and low in minor:
            out.append(f"{pre}{low}{post}")
            continue
        # Handle apostrophes like RIVER'S -> River's and hyphens like ALL-GRAIN -> All-Grain
        def _cap_seg(seg: str) -> str:
            if seg.upper() in _ACRONYM_TOKENS:
                return _ACRONYM_TOKENS[seg.upper()]
            return seg[:1].upper() + seg[1:].lower() if seg else seg

        if "-" in core:
            titled = "-".join(_cap_seg(seg) for seg in core.split("-"))
        elif "'" in core or "’" in core:
            sep = "’" if "’" in core else "'"
            parts = core.split(sep, 1)
            titled = _cap_seg(parts[0]) + sep + parts[1].lower()
        else:
            titled = _cap_seg(core)
        out.append(f"{pre}{titled}{post}")
    return " ".join(out)


def _parse_amount(num_str: str) -> float:
    s = num_str.strip()
    if " " in s and "/" in s:
        whole, frac = s.split(" ", 1)
        n, d = frac.split("/", 1)
        return float(whole) + float(n) / float(d)
    if "/" in s:
        n, d = s.split("/", 1)
        return float(n) / float(d)
    return float(s)


def _weight_to_grams(amount: float, unit: str) -> float:
    u = unit.lower().strip().rstrip(".")
    if u in ("lb", "lbs", "pound", "pounds"):
        return round(lb_to_g(amount), 6)
    if u in ("oz", "ozs", "ounce", "ounces"):
        return round(oz_to_g(amount), 6)
    if u in ("kg", "kgs", "kilogram", "kilograms"):
        return round(kg_to_g(amount), 6)
    return round(amount, 6)


def _lookup_hop_aa(name: str) -> float:
    low = name.lower()
    for pat, aa in _HOP_AA_REFERENCE:
        if re.search(pat, low):
            return aa
    return 7.0


def _lookup_dry_yeast_specs(label: str) -> tuple[float, float, float]:
    """Return (attenuation_pct, min_temp_c, max_temp_c) for a dry yeast name/code."""
    low = label.lower()
    for pat, att, min_c, max_c in _DRY_YEAST_REFERENCE:
        if re.search(pat, low):
            return att, min_c, max_c
    return 77.0, 16.0, 22.0


def _is_dry_yeast_line(line: str) -> bool:
    low = line.lower()
    if re.search(r"\bdry\b", low):
        return True
    # Explicitly reject liquid yeast labs when not labeled Dry
    if any(lab in low for lab in _LIQUID_YEAST_LABS):
        return False
    return any(brand in low for brand in _DRY_YEAST_BRANDS)


def _parse_dry_yeast(line: str) -> RecipeYeast:
    cleaned = re.sub(r"^[•\-\*]\s*", "", line).strip()
    lab = ""
    strain_part = cleaned
    if ":" in cleaned:
        left, right = cleaned.split(":", 1)
        lab = re.sub(r"\bdry\b", "", left, flags=re.I).strip(" -:")
        strain_part = right.strip()

    # Extract code if present (e.g. 'US-05', 'S-04', 'W-34/70', 'S-33', 'CALI', 'ENGLISH', 'MONK', 'NECTAR')
    code = ""
    m_code = re.search(r"\b([A-Z]{1,2}-?\d{2}(?:/\d{2})?|W-?34/70)\b", strain_part)
    if m_code:
        code = m_code.group(1)
    elif strain_part and len(strain_part.split()) == 1 and strain_part.isupper():
        code = strain_part

    # Clean display name while preserving brand + strain
    if lab and lab.lower() not in strain_part.lower():
        display_name = f"{lab} {strain_part}".strip()
    else:
        display_name = strain_part or cleaned

    att, min_c, max_c = _lookup_dry_yeast_specs(f"{lab} {strain_part} {code}")
    return RecipeYeast(
        name=display_name,
        lab=lab,
        code=code,
        amount_count=1.0,
        form="dry",
        attenuation_pct=att,
        min_temp_c=min_c,
        max_temp_c=max_c,
    )


def _parse_fermentable_line(line: str) -> RecipeFermentable | None:
    cleaned = re.sub(r"^[•\-\*]\s*", "", line).strip()
    if not cleaned:
        return None
    if re.match(r"^specialty\s+malts?:?$", cleaned, re.I):
        return None
    m = re.match(
        r"^(\d+\s+\d+/\d+|\d+/\d+|\d*\.?\d+)\s*(lbs?|pounds?|ozs?|ounces?|kgs?|g|grams?)\b\s+(.+)$",
        cleaned,
        re.I,
    )
    if not m:
        return None
    amount = _parse_amount(m.group(1))
    unit = m.group(2)
    name = m.group(3).strip(" –-:,.")
    if not name:
        return None

    lov, ppg, ftype = guess_malt_specs(name)
    return RecipeFermentable(
        name=name,
        amount_g=_weight_to_grams(amount, unit),
        color_lovibond=lov,
        potential_sg=ppg,
        type=ftype,
        add_after_boil=False,
    )


def _parse_hop_entry(text: str, recipe_tips: str = "") -> RecipeHop | None:
    cleaned = re.sub(r"^[•\-\*]\s*", "", text).strip()
    cleaned = re.sub(r"\s+", " ", cleaned)
    if not cleaned:
        return None

    m = re.match(
        r"^(\d+\s+\d+/\d+|\d+/\d+|\d*\.?\d+)\s*(ozs?|ounces?|g|grams?|lbs?|pounds?)\b\s+(.+)$",
        cleaned,
        re.I,
    )
    if not m:
        return None
    amount = _parse_amount(m.group(1))
    unit = m.group(2)
    rest = m.group(3).strip()

    # Split hop variety name from timing instruction via en-dash / em-dash / hyphen
    parts = re.split(r"\s*[–—]\s*|\s+-\s+", rest, maxsplit=1)
    raw_name = parts[0].strip()
    timing = parts[1].strip() if len(parts) > 1 else ""

    form = "pellet"
    if re.search(r"\b(?:whole|leaf|cone)s?\b", raw_name, re.I):
        form = "leaf"
        raw_name = re.sub(r"\b(?:whole|leaf|cone)s?\b", "", raw_name, flags=re.I)

    hop_name = re.sub(r"[®™]", "", raw_name)
    hop_name = re.sub(r"\s+", " ", hop_name).strip(" ,.-")
    if not hop_name:
        return None

    aa_pct = _lookup_hop_aa(hop_name)
    low_timing = timing.lower()

    use = "boil"
    time_min: float | None = 60.0
    temp_c: float | None = None
    dry_hop_day: int | None = None

    if "dry hop" in low_timing or "dry-hop" in low_timing:
        use = "dry_hop"
        time_min = None
        m_days = re.search(r"(\d+)\s*(?:[–\-]|to)\s*(\d+)\s*days?", low_timing)
        if m_days:
            d_lo, d_hi = int(m_days.group(1)), int(m_days.group(2))
            dry_hop_day = round((d_lo + d_hi) / 2)
        else:
            m_day = re.search(r"(\d+)\s*days?", low_timing)
            dry_hop_day = int(m_day.group(1)) if m_day else 5
    elif "whirlpool" in low_timing or "hopstand" in low_timing or "hop stand" in low_timing:
        use = "hopstand"
        m_min = re.search(r"(\d+)\s*min", low_timing)
        time_min = float(m_min.group(1)) if m_min else 20.0
        temp_c = 80.0
    elif "flameout" in low_timing or "flame out" in low_timing or "end of boil" in low_timing or re.search(r"\b0\s*min", low_timing):
        use = "flameout"
        time_min = 0.0
        temp_c = 95.0
    elif "first wort" in low_timing or "fwh" in low_timing:
        use = "first_wort"
        time_min = 60.0
    elif "mash" in low_timing:
        use = "mash"
        time_min = 60.0
    elif "see recipe tips" in low_timing or "recipe tips" in low_timing:
        low_tips = recipe_tips.lower()
        if re.search(r"all[-\s]grain.{0,80}(?:mash\s*tun|mash)", low_tips):
            use = "mash"
            time_min = 60.0
        elif re.search(r"all[-\s]grain.{0,80}first\s*wort", low_tips):
            use = "first_wort"
            time_min = 60.0
        else:
            use = "boil"
            time_min = 60.0
    else:
        m_min = re.search(r"(\d+(?:\.\d+)?)\s*min", low_timing)
        if m_min:
            mins = float(m_min.group(1))
            if mins <= 0:
                use = "flameout"
                time_min = 0.0
                temp_c = 95.0
            else:
                use = "boil"
                time_min = mins

    return RecipeHop(
        name=hop_name,
        amount_g=_weight_to_grams(amount, unit),
        alpha_acid_pct=aa_pct,
        form=form,
        use=use,
        time_min=time_min,
        temp_c=temp_c,
        dry_hop_day=dry_hop_day,
    )


def _parse_other_addition(line: str) -> tuple[RecipeFermentable | None, RecipeMisc | None, bool]:
    """Parse an 'Other Additions' line. Returns (fermentable, misc, skipped_extract_only)."""
    cleaned = re.sub(r"^[•\-\*]\s*", "", line).strip()
    if not cleaned:
        return None, None, False
    if re.search(r"extract\s*only", cleaned, re.I):
        return None, None, True

    parts = re.split(r"\s*[–—]\s*|\s+-\s+", cleaned, maxsplit=1)
    left = parts[0].strip()
    timing = parts[1].strip() if len(parts) > 1 else ""
    low_timing = timing.lower()

    # Check if this is a fermentable sugar addition (e.g., '1 lb Corn Sugar – added in last 10 min of boil')
    if _SUGAR_ADDITION_RE.search(left):
        ferm = _parse_fermentable_line(left)
        if ferm is not None:
            ferm.type = "sugar"
            if "post" in low_timing or "secondary" in low_timing or "ferment" in low_timing:
                ferm.add_after_boil = True
            return ferm, None, False

    # Otherwise classify as RecipeMisc
    m_qty = re.match(
        r"^(\d+\s+\d+/\d+|\d+/\d+|\d*\.?\d+)\s*(lbs?|ozs?|g|grams?|ml|tsp|tbsp|pkg|pack|packs|tablet|tablets)?\b\s+(.+)$",
        left,
        re.I,
    )
    if m_qty:
        qty = _parse_amount(m_qty.group(1))
        unit_raw = (m_qty.group(2) or "item").lower()
        name = m_qty.group(3).strip()
        if unit_raw in ("lb", "lbs", "oz", "ozs", "g", "gram", "grams"):
            amount = _weight_to_grams(qty, unit_raw)
            unit_kind = "mass_g"
            unit_label = unit_raw
        elif unit_raw in ("ml",):
            amount = qty
            unit_kind = "volume_ml"
            unit_label = "ml"
        else:
            amount = qty
            unit_kind = "count"
            unit_label = unit_raw
    else:
        name = left
        amount = 1.0
        unit_kind = "count"
        unit_label = "item"

    use = "boil"
    time_min: float | None = None
    time_is_days = False
    if "flameout" in low_timing or "0 min" in low_timing:
        use = "boil"
        time_min = 0.0
    elif "mash" in low_timing:
        use = "mash"
    elif "secondary" in low_timing:
        use = "secondary"
        time_is_days = True
    elif "primary" in low_timing or "ferment" in low_timing:
        use = "primary"
        time_is_days = True
    else:
        m_min = re.search(r"(\d+(?:\.\d+)?)\s*min", low_timing)
        if m_min:
            time_min = float(m_min.group(1))

    low_name = name.lower()
    misc_type = "other"
    if any(k in low_name for k in ("clarifier", "whirlfloc", "irish moss", "gelatin", "biofine", "fining")):
        misc_type = "fining"
    elif any(k in low_name for k in ("nutrient", "energizer", "servomyces")):
        misc_type = "yeast_nutrient"
    elif any(k in low_name for k in ("peel", "coriander", "cinnamon", "vanilla", "cocoa", "coffee", "spice", "ginger", "pepper")):
        misc_type = "spice"
    elif any(k in low_name for k in ("gypsum", "calcium", "epsom", "acid", "campden")):
        misc_type = "water_agent"

    return (
        None,
        RecipeMisc(
            name=name,
            amount=amount,
            unit_kind=unit_kind,  # type: ignore[arg-type]
            unit=unit_label,
            use=use,
            time_min=time_min,
            time_is_days=time_is_days,
            type=misc_type,
        ),
        False,
    )


def _parse_gravity_range(text: str) -> float | None:
    """Parse MoreBeer OG notation like '1.046–53', '1.070-74', '1.050–1.055', or '1.054'."""
    m = re.search(r"(1\.\d{3})(?:\s*[–\-]\s*(\d+(?:\.\d+)?))?", text)
    if not m:
        return None
    lo = float(m.group(1))
    hi_raw = m.group(2)
    if not hi_raw:
        return round(lo, 3)
    if "." in hi_raw:
        hi = float(hi_raw)
    else:
        # Shorthand e.g. '1.046–53' -> 1.053, '1.098–104' -> 1.104
        hi_int = int(hi_raw)
        hi = 1.0 + (hi_int / 1000.0)
    if hi < lo:
        hi = lo
    return round((lo + hi) / 2.0, 3)


def _parse_number_range(text: str) -> float | None:
    m = re.search(r"(\d+(?:\.\d+)?)(?:\s*[–\-]\s*(\d+(?:\.\d+)?))?", text)
    if not m:
        return None
    lo = float(m.group(1))
    hi = float(m.group(2)) if m.group(2) else lo
    return round((lo + hi) / 2.0, 2)


def _extract_page2_tips_and_stats(
    runs: list[_TextRun],
) -> tuple[str, PublishedRecipeSpecs | None]:
    """Extract left-column RECIPE TIPS text and bottom-left BEER STATS from Page 2."""
    if not runs:
        return "", None

    rows_left = _group_runs_into_rows([r for r in runs if r.x < 265.0], y_tol=3.5)

    tips_y: float | None = None
    tips_stop_y: float = 0.0
    for _x, y, text in rows_left:
        if re.match(r"^recipe\s+tips\b", text, re.I):
            tips_y = y
            continue
        if tips_y is not None and y < tips_y - 2:
            if re.search(r"^(?:brewing\s+all|beer\s+stats|need\s+help|scan\s+the\s+qr)", text, re.I):
                tips_stop_y = max(tips_stop_y, y)
                break

    tip_lines: list[str] = []
    if tips_y is not None:
        for x, y, text in rows_left:
            if y < tips_y - 2 and y > tips_stop_y + 2 and x < 245.0:
                tip_lines.append(text)
    recipe_tips = re.sub(r"\s+", " ", " ".join(tip_lines)).strip()

    # BEER STATS box lives in the bottom-left column (x < 175pt, left of 'Need help?' / 'Learn more')
    stats_runs = [r for r in runs if r.x < 175.0]
    stats_rows = _group_runs_into_rows(stats_runs, y_tol=4.0)

    stats_y: float | None = None
    for _x, y, text in stats_rows:
        if re.search(r"\bbeer\s+stats\b", text, re.I):
            stats_y = y
            break

    og: float | None = None
    srm: float | None = None
    ibu: float | None = None
    abv: float | None = None

    if stats_y is not None:
        below_stats = [(x, y, t) for x, y, t in stats_rows if y < stats_y - 2]
        for idx, (_x, _y, text) in enumerate(below_stats):
            low = text.lower()
            if "original gravity" in low or low.startswith("est. og") or low.startswith("o.g"):
                og = _parse_gravity_range(text)
                if og is None and idx + 1 < len(below_stats):
                    og = _parse_gravity_range(below_stats[idx + 1][2])
            elif re.match(r"^srm\s*[:\-]?", low):
                srm = _parse_number_range(re.sub(r"^srm\s*[:\-]?", "", text, flags=re.I))
            elif re.match(r"^ibu[’'s]*\s*[:\-]?", low):
                ibu = _parse_number_range(re.sub(r"^ibu[’'s]*\s*[:\-]?", "", text, flags=re.I))
            elif "est." in low and "abv" in low:
                abv = _parse_number_range(re.sub(r"^.*?abv\s*%?\s*[:\-]?", "", text, flags=re.I))

    published: PublishedRecipeSpecs | None = None
    if any(v is not None for v in (og, srm, ibu, abv)):
        published = PublishedRecipeSpecs(
            og=og,
            srm=srm,
            ibu=ibu,
            abv_pct=abv,
            yield_text="5 gal",
            efficiency_pct=65.0,
        )

    return recipe_tips, published


def _extract_schedule_from_tips(
    recipe_tips: str,
    hops: list[RecipeHop],
) -> tuple[list[MashStep], list[FermentationStep], int]:
    """Derive mash step, fermentation step, and boil time from Page 2 Recipe Tips & hops."""
    mash_steps: list[MashStep] = []
    ferm_steps: list[FermentationStep] = []

    # Boil time: max of 60, longest boil hop, and explicit '<N>-minute boil' in tips
    boil_time = 60
    for h in hops:
        if h.use == "boil" and h.time_min and h.time_min > boil_time:
            boil_time = int(round(h.time_min))
    m_boil = re.search(r"(\d{2,3})[-\s]?minute\s+boil", recipe_tips, re.I)
    if m_boil:
        boil_time = max(boil_time, int(m_boil.group(1)))

    # Mash temp (e.g., 'mashing at 153°F', 'mash temp is 151°F', 'mash at 154°F', 'mash temperature of 153°F')
    m_mash = re.search(
        r"mash(?:ing)?(?:\s+temp(?:erature)?)?(?:\s+(?:is|at|of|around|close\s+to))?\s*(?:in\s+the\s+)?(\d{3}(?:\.\d+)?)(?:\s*[–\-]\s*(\d{3}(?:\.\d+)?))?\s*°?\s*F",
        recipe_tips,
        re.I,
    )
    if m_mash:
        lo = float(m_mash.group(1))
        hi = float(m_mash.group(2)) if m_mash.group(2) else lo
        mid_f = (lo + hi) / 2.0
        mash_steps.append(
            MashStep(
                name="Single Infusion Mash",
                step_type="temperature",
                target_temp_c=round(f_to_c(mid_f), 1),
                duration_min=60,
            )
        )

    # Fermentation temp (e.g., 'fermentation temperature close to 68°F', '66–68°F range', 'fermenting at 68°F', '50°F')
    m_ferm = re.search(
        r"ferment(?:ation|ing)?(?:\s+temp(?:erature)?)?[^\.]{0,45}?(\d{2})(?:\s*[–\-]\s*(\d{2}))?\s*°?\s*F",
        recipe_tips,
        re.I,
    )
    if m_ferm:
        lo = float(m_ferm.group(1))
        hi = float(m_ferm.group(2)) if m_ferm.group(2) else lo
        mid_f = (lo + hi) / 2.0
        duration_days = 21 if mid_f < 58.0 else 14
        ferm_steps.append(
            FermentationStep(
                name="Primary",
                target_temp_c=round(f_to_c(mid_f), 1),
                duration_days=duration_days,
            )
        )

    return mash_steps, ferm_steps, boil_time


def _infer_batch_size_gal(title: str, source_url: str, page2_tips: str) -> float:
    blob = f"{title} {source_url} {page2_tips}"
    m = re.search(r"\b(1|2\.5|3|5|10)[-\s]?gallons?\b", blob, re.I)
    if m:
        return float(m.group(1))
    return 5.0


def _split_and_group_hops(hop_runs: list[_TextRun]) -> list[str]:
    """Handle both single-column and two-column MoreBeer hop sections with wrapped continuation lines."""
    if not hop_runs:
        return []

    # Filter out footer kit codes like XKIT1600 that may sit on the bottom hop line
    cleaned_runs = [r for r in hop_runs if not re.match(r"^X?KIT\d+$", r.text, re.I)]
    if not cleaned_runs:
        return []

    # Detect item-start X coordinates (bullets or quantity-leading text)
    start_xs = [
        r.x
        for r in cleaned_runs
        if r.text == "•" or re.match(r"^(?:[•\-\*]\s*)?(?:\d+\s+\d+/\d+|\d+/\d+|\d*\.?\d+)\s*(?:oz|g|lb)", r.text, re.I)
    ]
    columns: list[list[_TextRun]]
    if start_xs:
        min_sx = min(start_xs)
        right_xs = [x for x in start_xs if x - min_sx >= 100.0]
        if right_xs:
            split_x = (min_sx + min(right_xs)) / 2.0
            left_col = [r for r in cleaned_runs if r.x < split_x]
            right_col = [r for r in cleaned_runs if r.x >= split_x]
            columns = [left_col, right_col]
        else:
            columns = [cleaned_runs]
    else:
        columns = [cleaned_runs]

    entries: list[str] = []
    for col in columns:
        rows = _group_runs_into_rows(col, y_tol=3.5)
        for _x, _y, text in rows:
            starts_new = bool(
                re.match(
                    r"^(?:[•\-\*]\s*)?(?:\d+\s+\d+/\d+|\d+/\d+|\d*\.?\d+)\s*(?:oz|g|lb)",
                    text,
                    re.I,
                )
            )
            if starts_new or not entries:
                entries.append(text)
            else:
                entries[-1] = f"{entries[-1]} {text}"
    return entries


# ---------------------------------------------------------------------------
# Main Public PDF Parser
# ---------------------------------------------------------------------------

def parse_morebeer_pdf_bytes(
    pdf_bytes: bytes,
    source_url: str = "",
    filename: str = "",
) -> MoreBeerParseResult:
    """Deterministically extract the All-Grain Kit and Dry Yeast from a MoreBeer recipe kit PDF."""
    if not pdf_bytes or not pdf_bytes.startswith(b"%PDF"):
        raise ValueError("Input is not a valid PDF file.")

    reader = PdfReader(io.BytesIO(pdf_bytes))
    if not reader.pages:
        raise ValueError("PDF contains no pages.")

    p1_runs = _extract_page_runs(reader.pages[0])
    p2_runs = _extract_page_runs(reader.pages[1]) if len(reader.pages) > 1 else []

    if not p1_runs:
        raise ValueError("Could not extract text from Page 1 of this PDF (scanned/image-only PDF?).")

    warnings: list[str] = []

    # 1. Identify vertical & horizontal anchors on Page 1
    tap_runs = [r for r in p1_runs if re.search(r"CUT\s+THIS\s+OUT|TAP\s+HANDLE", r.text, re.I)]
    tap_x = min((r.x for r in tap_runs), default=435.0)
    content_runs = [r for r in p1_runs if r.x < tap_x - 5.0]

    # Locate ALL-GRAIN header
    ag_candidates = [
        r
        for r in content_runs
        if re.search(r"\bALL[-\s]*GRAIN\b", r.text, re.I) and r.y < 370.0
    ]
    if not ag_candidates:
        raise ValueError(
            "Could not find an ALL-GRAIN kit section in this PDF. "
            "Verify this is a MoreBeer All-Grain (or dual Extract/All-Grain) recipe sheet."
        )
    # Prefer the highest ALL-GRAIN header on Page 1
    ag_header = max(ag_candidates, key=lambda r: r.y)
    ag_x, ag_y = ag_header.x, ag_header.y

    # Sibling kit headers on the same row (e.g. LME KIT, DME KIT, Mini Mash)
    sibling_headers = [
        r
        for r in content_runs
        if r is not ag_header
        and abs(r.y - ag_y) <= 10.0
        and re.search(r"\b(?:LME|DME|EXTRACT|MINI\s*MASH|PARTIAL\s*MASH)\b", r.text, re.I)
    ]

    # Horizontal boundaries for the ALL-GRAIN column
    left_siblings = [r.x for r in sibling_headers if r.x < ag_x]
    right_siblings = [r.x for r in sibling_headers if r.x > ag_x]
    ag_x_min = (max(left_siblings) + ag_x) / 2.0 if left_siblings else 0.0
    ag_x_max = (ag_x + min(right_siblings)) / 2.0 if right_siblings else (tap_x - 5.0)

    # Locate HOPS and OTHER ADDITIONS headers below ALL-GRAIN
    hops_candidates = [
        r for r in content_runs if re.fullmatch(r"HOPS:?", r.text, re.I) and r.y < ag_y - 10.0
    ]
    hops_y = max((r.y for r in hops_candidates), default=None)

    other_candidates = [
        r for r in content_runs if re.fullmatch(r"OTHER\s+ADDITIONS:?", r.text, re.I) and r.y < ag_y - 10.0
    ]
    other_y = max((r.y for r in other_candidates), default=None)

    # Locate SUGGESTED YEAST header
    yeast_hdr_candidates = [
        r for r in content_runs if re.search(r"SUGGESTED\s+YEAST", r.text, re.I)
    ]
    yeast_hdr = max(yeast_hdr_candidates, key=lambda r: r.y) if yeast_hdr_candidates else None

    # Kit code (ALL-GRAIN header '(KIT###)', footer 'XKIT###', or filename 'KIT###')
    kit_code = ""
    m_ag_kit = re.search(r"(KIT\d+)", ag_header.text, re.I)
    if m_ag_kit:
        kit_code = m_ag_kit.group(1).upper()
    if not kit_code:
        for r in p1_runs:
            m_kit = re.match(r"^(X?KIT\d+)$", r.text, re.I)
            if m_kit:
                kit_code = m_kit.group(1).upper()
                break
    if not kit_code:
        m_url_kit = re.search(r"(KIT\d+)", f"{source_url} {filename}", re.I)
        if m_url_kit:
            kit_code = m_url_kit.group(1).upper()

    # 2. Extract Title (top-left of Page 1, left of SUGGESTED YEAST)
    yeast_x_cutoff = min(yeast_hdr.x - 55.0, 290.0) if yeast_hdr else 290.0
    title_runs = [
        r
        for r in content_runs
        if r.x < yeast_x_cutoff and r.y > ag_y + 15.0 and r.y < 460.0
    ]
    title_rows = _group_runs_into_rows(title_runs, y_tol=4.0, preserve_kerning=True)
    raw_title = " ".join(t for _x, _y, t in title_rows).strip()
    if not raw_title and filename:
        raw_title = re.sub(r"\.pdf$", "", filename, flags=re.I).replace("-", " ").replace("_", " ")
    recipe_name = _smart_title_case(raw_title)

    # 3. Extract Page 2 Recipe Tips & Beer Stats early (needed for '(see recipe tips pg. 2)' hop hints)
    recipe_tips, published_specs = _extract_page2_tips_and_stats(p2_runs)

    # 4. Extract Dry Yeast ONLY from SUGGESTED YEAST block
    dry_yeasts: list[RecipeYeast] = []
    all_yeast_lines: list[str] = []
    if yeast_hdr is not None:
        yeast_runs = [
            r
            for r in content_runs
            if r.x >= max(yeast_x_cutoff - 10.0, 240.0)
            and r.y < yeast_hdr.y - 2.0
            and r.y > ag_y + 10.0
        ]
        for _x, _y, line in _group_runs_into_rows(yeast_runs, y_tol=3.0):
            all_yeast_lines.append(line)
            if _is_dry_yeast_line(line):
                dry_yeasts.append(_parse_dry_yeast(line))

    if not dry_yeasts:
        warnings.append(
            "No dry yeast strain was explicitly listed in the PDF's Suggested Yeast block — verify yeast selection before brewing."
        )

    # 5. Extract ALL-GRAIN Fermentables strictly inside the ALL-GRAIN column
    ferm_lower_y = hops_y if hops_y is not None else (other_y if other_y is not None else 0.0)
    ag_runs = [
        r
        for r in content_runs
        if ag_x_min <= r.x <= ag_x_max and (ferm_lower_y + 2.0) < r.y < (ag_y - 2.0)
    ]
    fermentables: list[RecipeFermentable] = []
    for _x, _y, row_text in _group_runs_into_rows(ag_runs, y_tol=3.5):
        ferm = _parse_fermentable_line(row_text)
        if ferm is not None:
            fermentables.append(ferm)

    if not fermentables:
        warnings.append("No All-Grain fermentables were parsed from the ALL-GRAIN column — verify PDF layout.")

    # 6. Extract Hops (supports single- and two-column layouts)
    hops: list[RecipeHop] = []
    if hops_y is not None:
        hop_lower_y = (other_y + 2.0) if other_y is not None else 0.0
        hop_runs = [
            r for r in content_runs if hop_lower_y < r.y < (hops_y - 2.0)
        ]
        for entry in _split_and_group_hops(hop_runs):
            hop = _parse_hop_entry(entry, recipe_tips=recipe_tips)
            if hop is not None:
                hops.append(hop)

    # 7. Extract Other Additions (skip Extract Only; promote sugars to fermentables without duplicating)
    miscs: list[RecipeMisc] = []
    skipped_extract_only = 0
    if other_y is not None:
        other_runs = [
            r
            for r in content_runs
            if r.y < (other_y - 2.0) and not re.match(r"^X?KIT\d+$", r.text, re.I)
        ]
        existing_ferm_keys = {
            (re.sub(r"\s+", " ", f.name.lower()).strip(), round(f.amount_g))
            for f in fermentables
        }
        for _x, _y, row_text in _group_runs_into_rows(other_runs, y_tol=3.5):
            ferm_add, misc_add, was_extract_only = _parse_other_addition(row_text)
            if was_extract_only:
                skipped_extract_only += 1
                continue
            if ferm_add is not None:
                key = (re.sub(r"\s+", " ", ferm_add.name.lower()).strip(), round(ferm_add.amount_g))
                if key not in existing_ferm_keys:
                    fermentables.append(ferm_add)
                    existing_ferm_keys.add(key)
            elif misc_add is not None:
                miscs.append(misc_add)

    # 8. Schedule & Boil Time from Page 2 Recipe Tips
    mash_steps, ferm_steps, boil_time_min = _extract_schedule_from_tips(recipe_tips, hops)

    batch_gal = _infer_batch_size_gal(recipe_name, source_url, recipe_tips)
    batch_size_ml = round(gal_to_ml(batch_gal), 2)
    if published_specs is not None:
        published_specs.yield_text = f"{batch_gal:g} gal"

    # Build clean notes
    note_parts: list[str] = []
    if kit_code:
        note_parts.append(f"MoreBeer Kit: {kit_code} (All-Grain + Dry Yeast)")
    if recipe_tips:
        note_parts.append(f"Recipe Tips: {recipe_tips}")
    if skipped_extract_only:
        note_parts.append(f"Skipped {skipped_extract_only} extract-only addition(s) during All-Grain import.")
    notes = "\n\n".join(note_parts)

    tags = ["MoreBeer", "All-Grain"]
    if kit_code:
        tags.append(kit_code)

    canonical_ext_id = canonicalize_morebeer_pdf_url(source_url) if source_url else (kit_code or None)

    spec = RecipeSpec(
        fermentables=fermentables,
        hops=hops,
        yeasts=[dry_yeasts[0]] if dry_yeasts else [],
        miscs=miscs,
        mash_profile_name="Single Infusion" if mash_steps else "",
        mash_steps=mash_steps,
        fermentation_profile_name="Primary" if ferm_steps else "",
        fermentation_steps=ferm_steps,
        boil_time_min=boil_time_min,
        carbonation_vol_co2=2.4,
    )

    recipe = LibraryRecipeIn(
        name=recipe_name,
        author="MoreBeer!",
        style_name="",
        style_category="",
        recipe_type="All Grain",
        source_type="morebeer",
        source_external_id=canonical_ext_id,
        source_url=source_url,
        batch_size_ml=batch_size_ml,
        boil_time_min=boil_time_min,
        efficiency_pct=65.0,
        recipe_spec=spec,
        tags=tags,
        notes=notes,
        raw_import_payload=f"MoreBeer PDF ({kit_code or 'kit'})\nTitle: {recipe_name}\nTips: {recipe_tips}"[:8000],
    )

    return MoreBeerParseResult(
        recipe=recipe,
        warnings=warnings,
        published_specs=published_specs,
        yeast_alternatives=dry_yeasts[1:],
        fermentation_alternatives={},
    )
