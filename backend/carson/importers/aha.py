from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import parse_qsl, quote, urljoin, urlparse

import httpx
from bs4 import BeautifulSoup, Tag

from carson.engine.units import f_to_c, gal_to_ml, kg_to_g, l_to_ml, lb_to_g, oz_to_g
from carson.importers.brewfather import parse_beerxml_recipes
from carson.importers.malt_lookup import guess_malt_specs
from carson.schemas import (
    BjcpStyle,
    FermentationStep,
    LibraryRecipeIn,
    MashStep,
    PublishedRecipeSpecs,
    RecipeCalculationResult,
    RecipeFermentable,
    RecipeHop,
    RecipeMisc,
    RecipeSpec,
    RecipeYeast,
    WaterProfile,
)

BROWSER_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
}

ALLOWED_AHA_HOSTS = {"homebrewersassociation.org", "www.homebrewersassociation.org"}
MEMBERCLICKS_HOST = "homebrewer.memberclicks.net"
DEFAULT_MEMBERCLICKS_CLIENT_ID = "M2Je4zcB5TemDrzhWH0b"

# Typical attenuation (%) for common AHA yeast strains so FG/ABV math stays realistic
_STRAIN_ATTENUATION: list[tuple[str, float, str]] = [
    (r"wlp\s*810|2112|san francisco|california lager", 69.0, "hybrid_lager"),
    (r"s-?23", 82.0, "lager"),
    (r"w-?34/70|34/70|wlp\s*830|2124", 83.0, "lager"),
    (r"us-?05|wlp\s*001|1056|california ale|american ale", 81.0, "ale"),
    (r"s-?04|wlp\s*002|1968|english", 74.0, "ale"),
    (r"wb-?06|wlp\s*300|3068|hefeweizen|weizen", 76.0, "ale"),
    (r"k-?97|wlp\s*029|2565|kolsch", 78.0, "ale"),
    (r"t-?58|be-?256|s-?33|belgian|abbey|saison|3711|3724", 82.0, "ale"),
    (r"nottingham|bry-?97|verdant|lallemand", 78.0, "ale"),
]

_WATER_SALT_NAMES: dict[str, str] = {
    "gypsum": "Gypsum (CaSO4)",
    "calcium sulfate": "Gypsum (CaSO4)",
    "calcium chloride": "Calcium Chloride (CaCl2)",
    "epsom salt": "Epsom Salt (MgSO4)",
    "epsom salts": "Epsom Salt (MgSO4)",
    "magnesium sulfate": "Epsom Salt (MgSO4)",
    "baking soda": "Baking Soda (NaHCO3)",
    "sodium bicarbonate": "Baking Soda (NaHCO3)",
    "chalk": "Chalk (CaCO3)",
    "calcium carbonate": "Chalk (CaCO3)",
    "canning salt": "Canning Salt (NaCl)",
    "table salt": "Canning Salt (NaCl)",
    "lactic acid": "Lactic Acid",
    "phosphoric acid": "Phosphoric Acid",
    "citric acid": "Citric Acid",
    "campden": "Campden Tablet",
}


@dataclass
class AhaParseResult:
    recipe: LibraryRecipeIn
    warnings: list[str] = field(default_factory=list)
    published_specs: PublishedRecipeSpecs | None = None
    yeast_alternatives: list[RecipeYeast] = field(default_factory=list)
    fermentation_alternatives: dict[str, list[FermentationStep]] = field(default_factory=dict)
    paywall_detected: bool = False


def validate_aha_url(url: str) -> str:
    """Validate that a URL targets homebrewersassociation.org over http(s) (SSRF guard)."""
    cleaned = (url or "").strip()
    if not cleaned:
        raise ValueError("AHA recipe URL is required.")
    parsed = urlparse(cleaned)
    if parsed.scheme not in ("http", "https"):
        raise ValueError("URL must begin with https://homebrewersassociation.org/...")
    host = (parsed.hostname or "").lower()
    if host not in ALLOWED_AHA_HOSTS:
        raise ValueError(
            "Only homebrewersassociation.org recipe URLs are supported for AHA import."
        )
    if parsed.scheme == "http":
        cleaned = "https://" + cleaned[len("http://"):]
    return cleaned


def _parse_fraction(num_str: str) -> float:
    s = num_str.strip()
    if " " in s and "/" in s:
        whole, frac = s.split(" ", 1)
        n, d = frac.split("/", 1)
        return float(whole) + float(n) / float(d)
    if "/" in s:
        n, d = s.split("/", 1)
        return float(n) / float(d)
    return float(s)


def _to_temp_c(val: float, unit: str) -> float:
    return round(f_to_c(val), 1) if unit.upper() == "F" else round(val, 1)


def _strip_metric_parens(text: str) -> str:
    """Strip both closed and malformed unclosed metric conversion parentheticals.

    Handles real-world AHA typos like `8 oz. (227 g melanoidin malt` where `)` is missing.
    """
    # Closed parentheticals containing weight/volume conversions like "(4.08 kg)", "(283 g)", "(18.93 L)"
    cleaned = re.sub(
        r"^\s*\(\s*\d+(?:\.\d+)?\s*(?:kg|kilograms?|g|grams?|lb|lbs|oz|ml|l|liters?)\.?\s*\)\s*",
        "",
        text,
        flags=re.I,
    )
    # Unclosed leading parenthetical like "(227 g melanoidin malt"
    cleaned = re.sub(
        r"^\s*\(\s*\d+(?:\.\d+)?\s*(?:kg|kilograms?|g|grams?|lb|lbs|oz|ml|l)\.?\s+",
        "",
        cleaned,
        flags=re.I,
    )
    return cleaned.strip(" ,;-")


def _clean_display_name(name: str) -> str:
    cleaned = re.sub(r"\s+", " ", name).strip(" ,;:-•*")
    if cleaned and cleaned[0].islower():
        cleaned = cleaned[0].upper() + cleaned[1:]
    return cleaned


def _unit_to_mass_g(qty: float, unit: str) -> float | None:
    u = unit.lower().rstrip(".")
    if u in ("lb", "lbs", "pound", "pounds"):
        return round(lb_to_g(qty), 6)
    if u in ("oz", "ounce", "ounces"):
        return round(oz_to_g(qty), 6)
    if u in ("kg", "kilogram", "kilograms"):
        return round(kg_to_g(qty), 6)
    if u in ("g", "gram", "grams"):
        return round(qty, 6)
    return None


def _guess_yeast_attenuation_and_family(text: str) -> tuple[float, str]:
    low = text.lower()
    for pat, atten, fam in _STRAIN_ATTENUATION:
        if re.search(pat, low):
            return atten, fam
    if "lager" in low:
        return 76.0, "lager"
    return 75.0, "ale"


# ---------------------------------------------------------------------------
# Section-Specific Deterministic Parsers
# ---------------------------------------------------------------------------

def _parse_fermentable_line(line: str) -> RecipeFermentable | None:
    clean = re.sub(r"\s+", " ", line).strip("•*- \t")
    if not clean or len(clean) < 3:
        return None

    m_qty = re.match(
        r"^(\d+\s+\d+/\d+|\d+/\d+|\d+(?:\.\d+)?)\s*"
        r"(lb|lbs|pound|pounds|oz|ounce|ounces|kg|kilograms?|g|grams?)(?:\.|\b)\s*(.*)$",
        clean,
        re.I,
    )
    if not m_qty:
        return None

    qty_val = _parse_fraction(m_qty.group(1))
    unit = m_qty.group(2)
    mass_g = _unit_to_mass_g(qty_val, unit)
    if mass_g is None:
        return None

    name = _strip_metric_parens(m_qty.group(3))
    name = _clean_display_name(name)
    if not name:
        return None

    lov, ppg, ftype = guess_malt_specs(name)
    low = name.lower()
    add_after = any(w in low for w in ["flameout", "late", "knockout", "secondary", "backsweeten"])
    return RecipeFermentable(
        name=name,
        amount_g=mass_g,
        color_lovibond=lov,
        potential_sg=ppg,
        type=ftype,
        add_after_boil=add_after,
    )


def _parse_hop_line(line: str) -> RecipeHop | None:
    clean = re.sub(r"\s+", " ", line).strip("•*- \t")
    if not clean or len(clean) < 3:
        return None

    m_qty = re.match(
        r"^(\d+\s+\d+/\d+|\d+/\d+|\d+(?:\.\d+)?)\s*"
        r"(oz|ounce|ounces|g|grams?|lb|lbs|pound|pounds|kg|kilograms?)(?:\.|\b)\s*(.*)$",
        clean,
        re.I,
    )
    if not m_qty:
        return None

    qty_val = _parse_fraction(m_qty.group(1))
    mass_g = _unit_to_mass_g(qty_val, m_qty.group(2))
    if mass_g is None:
        return None

    rest = _strip_metric_parens(m_qty.group(3))
    low = rest.lower()

    aa = 5.5
    m_aa = re.search(r"(\d+(?:\.\d+)?)\s*%?\s*(?:a\.?\s*a\.?|alpha)", rest, re.I)
    if m_aa:
        aa = float(m_aa.group(1))

    form = "pellet"
    if re.search(r"\b(whole|leaf|cone|cones|fresh|wet)\b", low):
        form = "whole"
    elif "cryo" in low:
        form = "cryo"

    use = "boil"
    time_min: float | None = 60.0
    dry_hop_day: int | None = None

    if re.search(r"\bdry[\s-]*hop\b", low):
        use = "dry_hop"
        time_min = None
        m_day = re.search(r"(\d+)\s*days?", low)
        dry_hop_day = int(m_day.group(1)) if m_day else None
    elif re.search(r"\b(?:whirlpool|hop\s*stand|steep)\b", low):
        use = "hopstand"
        m_t = re.search(r"(?:@\s*)?(\d+(?:\.\d+)?)\s*(?:min|minutes?)\b", low)
        time_min = float(m_t.group(1)) if m_t else None
    elif re.search(r"(?:\b0\s*(?:min|minutes?)\b|\bflameout\b|\bknockout\b|\bf/o\b)", low):
        use = "flameout"
        time_min = 0.0
    elif re.search(r"\bfirst\s*wort\b|\bfwh\b", low):
        use = "first_wort"
        time_min = 60.0
    else:
        m_t = re.search(r"(?:@\s*)?(\d+(?:\.\d+)?)\s*(?:min|minutes?)\b", low)
        time_min = float(m_t.group(1)) if m_t else 60.0

    # Clean hop name: remove AA%, timing, addition markers, and form words
    hop_name = re.sub(r",?\s*\d+(?:\.\d+)?\s*%?\s*(?:a\.?\s*a\.?|alpha).*$", "", rest, flags=re.I)
    hop_name = re.sub(r",?\s*@.*$", "", hop_name, flags=re.I)
    hop_name = re.sub(
        r",?\s*\b(?:whirlpool|hop\s*stand|dry[\s-]*hop|flameout|knockout|first\s*wort|fwh)\b.*$",
        "",
        hop_name,
        flags=re.I,
    )
    hop_name = re.sub(r"\([^)]*\)", "", hop_name)
    hop_name = re.sub(r"\b(pellet|pellets|whole|leaf|cones?|hops?)\b", "", hop_name, flags=re.I)
    hop_name = _clean_display_name(hop_name)
    if not hop_name:
        hop_name = "Hops"

    return RecipeHop(
        name=hop_name,
        amount_g=mass_g,
        alpha_acid_pct=aa,
        form=form,
        use=use,
        time_min=time_min,
        dry_hop_day=dry_hop_day,
    )


def _parse_water_section(lines: list[str], recipe_title: str) -> tuple[WaterProfile | None, list[RecipeMisc]]:
    """Parse AHA Water subsection into a target WaterProfile + water salt RecipeMisc items."""
    text = " ".join(re.sub(r"\s+", " ", ln).strip() for ln in lines if ln.strip())
    if not text:
        return None, []

    # 1. Source description (e.g., "10 gal. (37.9 L) RO water")
    source_name = ""
    m_src = re.search(
        r"((?:\d+(?:\.\d+)?\s*(?:U\.S\.\s*)?(?:gal(?:lons?)?\.?|L)\s*(?:\([^)]*\)\s*)?)?"
        r"(?:RO|reverse osmosis|distilled|spring|filtered|tap|municipal|soft)\s+water)",
        text,
        re.I,
    )
    if m_src:
        source_name = re.sub(r"\s+", " ", m_src.group(1)).strip()

    # 2. Target ion profile (normalize common AHA typo S04 -> SO4)
    norm_ions = re.sub(r"\bS04\b", "SO4", text, flags=re.I)

    def _ion(pat: str) -> float | None:
        m = re.search(pat, norm_ions, re.I)
        return float(m.group(1)) if m else None

    ca = _ion(r"\bCa(?:\+2|2\+)?\s*[:=]?\s*(\d+(?:\.\d+)?)\s*(?:ppm|mg/l)?\b")
    mg = _ion(r"\bMg(?:\+2|2\+)?\s*[:=]?\s*(\d+(?:\.\d+)?)\s*(?:ppm|mg/l)?\b")
    na = _ion(r"\bNa(?:\+)?\s*[:=]?\s*(\d+(?:\.\d+)?)\s*(?:ppm|mg/l)?\b")
    so4 = _ion(r"\b(?:SO4|sulfate)(?:2-|-2)?\s*[:=]?\s*(\d+(?:\.\d+)?)\s*(?:ppm|mg/l)?\b")
    cl = _ion(r"\b(?:Cl|chloride)(?:-)?\s*[:=]?\s*(\d+(?:\.\d+)?)\s*(?:ppm|mg/l)?\b")
    hco3 = _ion(r"\b(?:HCO3|bicarbonate|alkalinity)(?:-)?\s*[:=]?\s*(\d+(?:\.\d+)?)\s*(?:ppm|mg/l)?\b")
    ph = _ion(r"\b(?:water\s+)?pH\s*[:=]?\s*(\d+(?:\.\d+)?)\b")
    mash_ph = _ion(r"\bmash\s+pH\s*[:=]?\s*(\d+(?:\.\d+)?)\b")

    ion_count = sum(1 for v in (ca, mg, na, so4, cl, hco3) if v is not None)
    water_profile: WaterProfile | None = None
    if ion_count >= 2 or source_name:
        so4_cl = round(so4 / cl, 2) if (so4 is not None and cl is not None and cl > 0) else None
        water_profile = WaterProfile(
            name=f"{recipe_title} Target" if recipe_title else "AHA Target Water",
            source_name=source_name,
            calcium_ppm=ca,
            magnesium_ppm=mg,
            sodium_ppm=na,
            sulfate_ppm=so4,
            chloride_ppm=cl,
            bicarbonate_ppm=hco3,
            ph=ph,
            mash_ph=mash_ph,
            so4_cl_ratio=so4_cl,
        )

    # 3. Inline water salts -> RecipeMisc (type="water_agent", use="mash")
    salt_pattern = "|".join(sorted(_WATER_SALT_NAMES.keys(), key=len, reverse=True))
    salts: list[RecipeMisc] = []
    seen_salts: set[str] = set()
    for m in re.finditer(
        rf"(\d+(?:\.\d+)?)\s*(g|grams?|oz|ounces?|tsp|tbsp|ml|tablets?)\.?\s+({salt_pattern})\b",
        text,
        re.I,
    ):
        qty = float(m.group(1))
        raw_unit = m.group(2).lower().rstrip(".")
        raw_salt = re.sub(r"\s+", " ", m.group(3).lower()).strip()
        canonical = _WATER_SALT_NAMES.get(raw_salt, _clean_display_name(raw_salt))
        if canonical.lower() in seen_salts:
            continue
        seen_salts.add(canonical.lower())

        if raw_unit in ("g", "gram", "grams"):
            unit_kind = "mass_g"
            unit = "g"
            amount = round(qty, 2)
        elif raw_unit in ("oz", "ounce", "ounces"):
            unit_kind = "mass_g"
            unit = "g"
            amount = round(oz_to_g(qty), 2)
        elif raw_unit == "ml":
            unit_kind = "volume_ml"
            unit = "ml"
            amount = round(qty, 2)
        elif raw_unit in ("tsp", "tbsp"):
            unit_kind = "volume_ml"
            unit = raw_unit
            amount = round(qty, 2)
        else:
            unit_kind = "count"
            unit = raw_unit
            amount = qty

        salts.append(
            RecipeMisc(
                name=canonical,
                amount=amount,
                unit_kind=unit_kind,
                unit=unit,
                use="mash",
                time_min=None,
                time_is_days=False,
                type="water_agent",
            )
        )

    return water_profile, salts


def _parse_yeast_section(lines: list[str]) -> tuple[list[RecipeYeast], list[RecipeYeast]]:
    """Extract primary yeast + selectable alternatives from AHA Yeast prose/bullets."""
    filtered = [
        re.sub(r"\s+", " ", ln).strip("•*- \t")
        for ln in lines
        if ln.strip() and ln.strip().lower().rstrip(":") not in ("yeast", "yeasts", "yeast and bacteria", "culture")
    ]
    if not filtered:
        return [], []

    blob = "\n".join(filtered)
    found: list[RecipeYeast] = []
    seen_keys: set[str] = set()

    def _add_strain(lab: str, code: str, full_name: str, form: str, pos: int, bucket: list[tuple[int, RecipeYeast]]) -> None:
        key = f"{lab.lower()}::{code.lower()}" if code else full_name.lower()
        if key in seen_keys:
            return
        seen_keys.add(key)
        atten, _ = _guess_yeast_attenuation_and_family(f"{lab} {code} {full_name}")
        bucket.append(
            (
                pos,
                RecipeYeast(
                    name=_clean_display_name(full_name),
                    lab=lab,
                    code=code,
                    amount_count=1.0,
                    form=form,
                    attenuation_pct=atten,
                ),
            )
        )

    matches: list[tuple[int, RecipeYeast]] = []

    # White Labs (e.g. "White Labs WLP810 San Francisco Lager Yeast")
    for m in re.finditer(
        r"White\s+Labs\s+(WLP\d+[A-Z]?)(?:\s+([A-Z][A-Za-z0-9'\-]*(?:\s+[A-Z][A-Za-z0-9'\-]*){0,4}))?",
        blob,
    ):
        code = m.group(1).upper()
        desc = (m.group(2) or "").strip()
        desc = re.sub(r"\s+(?:or|and)$", "", desc, flags=re.I)
        name = f"White Labs {code}" + (f" {desc}" if desc else "")
        _add_strain("White Labs", code, name, "liquid", m.start(), matches)

    # Wyeast (e.g. "Wyeast 2112 California Lager")
    for m in re.finditer(
        r"Wyeast\s+(\d{4}[A-Z]?)(?:\s+([A-Z][A-Za-z0-9'\-]*(?:\s+[A-Z][A-Za-z0-9'\-]*){0,4}))?",
        blob,
    ):
        code = m.group(1).upper()
        desc = (m.group(2) or "").strip()
        desc = re.sub(r"\s+(?:or|and)$", "", desc, flags=re.I)
        name = f"Wyeast {code}" + (f" {desc}" if desc else "")
        _add_strain("Wyeast", code, name, "liquid", m.start(), matches)

    # Fermentis SafAle / SafLager / SafBrew (e.g. "SafAle S-23 Lager", "SafAle English ale yeast S-04")
    for m in re.finditer(
        r"(?:Fermentis\s+)?(SafAle|SafLager|SafBrew)\s+(?:[A-Za-z]+\s+){0,3}?([A-Z]{1,2}-\d+(?:/\d+)?)(?:\s+(Ale|Lager|Wheat|Abbey|Yeast))?",
        blob,
        re.I,
    ):
        line_brand = m.group(1)
        code = m.group(2).upper()
        suffix = (m.group(3) or "").strip()
        name = f"{line_brand} {code}" + (f" {suffix}" if suffix else "")
        _add_strain("Fermentis", code, name, "dry", m.start(), matches)

    # Imperial Yeast (e.g. "Imperial A07 Flagship")
    for m in re.finditer(
        r"Imperial(?:\s+Yeast)?\s+([A-Z]\d{2})(?:\s+([A-Z][A-Za-z0-9'\-]*(?:\s+[A-Z][A-Za-z0-9'\-]*){0,3}))?",
        blob,
    ):
        code = m.group(1).upper()
        desc = (m.group(2) or "").strip()
        name = f"Imperial {code}" + (f" {desc}" if desc else "")
        _add_strain("Imperial Yeast", code, name, "liquid", m.start(), matches)

    # Omega Yeast (e.g. "Omega OYL-004 West Coast Ale I")
    for m in re.finditer(
        r"Omega(?:\s+Yeast)?\s+(OYL-?\d+)(?:\s+([A-Z][A-Za-z0-9'\-]*(?:\s+[A-Z][A-Za-z0-9'\-]*){0,3}))?",
        blob,
    ):
        code = m.group(1).upper()
        desc = (m.group(2) or "").strip()
        name = f"Omega {code}" + (f" {desc}" if desc else "")
        _add_strain("Omega Yeast", code, name, "liquid", m.start(), matches)

    # Lallemand / Danstar (e.g. "Lallemand Nottingham", "Lallemand Verdant IPA")
    for m in re.finditer(
        r"(?:Lallemand|Danstar)\s+([A-Z][A-Za-z0-9'\-]+(?:\s+[A-Z][A-Za-z0-9'\-]+){0,2})",
        blob,
    ):
        strain = m.group(1).strip()
        name = f"Lallemand {strain}"
        _add_strain("Lallemand", strain, name, "dry", m.start(), matches)

    # Mangrove Jack's (e.g. "Mangrove Jack's M54 Californian Lager")
    for m in re.finditer(
        r"Mangrove\s+Jack(?:'s)?\s+(M\d{2})(?:\s+([A-Z][A-Za-z0-9'\-]*(?:\s+[A-Z][A-Za-z0-9'\-]*){0,3}))?",
        blob,
    ):
        code = m.group(1).upper()
        desc = (m.group(2) or "").strip()
        name = f"Mangrove Jack's {code}" + (f" {desc}" if desc else "")
        _add_strain("Mangrove Jack's", code, name, "dry", m.start(), matches)

    # Wine / Mead dry yeasts (e.g. "K1-V1116", "EC-1118", "71B-1122", "D47")
    for m in re.finditer(
        r"(?:Lalvin\s+)?(K1-?V1116|EC-?1118|71B(?:-1122)?|D-?47|RC-?212)\b",
        blob,
        re.I,
    ):
        code = m.group(1).upper()
        _add_strain("Lalvin", code, f"Lalvin {code}", "dry", m.start(), matches)

    matches.sort(key=lambda pair: pair[0])
    found = [y for _, y in matches]

    if found:
        # Check for leading packet count on the first line (e.g. "2 pkg SafAle US-05")
        m_cnt = re.match(
            r"^(\d+(?:\.\d+)?)\s*(?:pkg|pkgs|pack|packs|packet|packets|vial|vials|sachet|sachets)\b",
            filtered[0],
            re.I,
        )
        if m_cnt:
            found[0].amount_count = float(m_cnt.group(1))
        return [found[0]], found[1:]

    # Generic fallback when no named lab/code appears
    first = filtered[0]
    amt = 1.0
    m_cnt = re.match(
        r"^(\d+(?:\.\d+)?)\s*(?:pkg|pkgs|pack|packs|packet|packets|vial|vials|sachet|sachets)\b\s*(.*)$",
        first,
        re.I,
    )
    if m_cnt:
        amt = float(m_cnt.group(1))
        first = m_cnt.group(2).strip() or first
    low = first.lower()
    form = "liquid" if any(w in low for w in ("liquid", "wyeast", "white labs", "wlp", "vial", "smack")) else "dry"
    atten, _ = _guess_yeast_attenuation_and_family(first)
    return [RecipeYeast(name=_clean_display_name(first), amount_count=amt, form=form, attenuation_pct=atten)], []


def _classify_misc_type(low: str) -> str:
    if any(k in low for k in ("irish moss", "whirlfloc", "gelatin", "biofine", "isinglass", "clarity ferm", "protafloc")):
        return "fining"
    if any(k in low for k in ("gypsum", "calcium chloride", "epsom", "baking soda", "chalk", "lactic", "phosphoric", "campden")):
        return "water_agent"
    if any(k in low for k in ("fermaid", "nutrient", "servomyces", "dap", "energizer", "go-ferm")):
        return "nutrient"
    if any(k in low for k in ("coriander", "orange peel", "cinnamon", "vanilla", "cacao", "coffee", "oak", "ginger", "lime", "spice", "pepper", "peel")):
        return "spice"
    return "other"


def _parse_misc_line(line: str, warnings: list[str]) -> RecipeMisc | None:
    """Parse an Additional Items / Misc line, including quantity-less lines like 'Irish moss at 15 min'."""
    clean = re.sub(r"\s+", " ", line).strip("•*- \t")
    if not clean or len(clean) < 3:
        return None
    low = clean.lower()

    # Determine timing and use
    use = "boil"
    time_min: float | None = None
    time_is_days = False

    if any(w in low for w in ("secondary", "fermenter", "post-fermentation", "aging", "dry")):
        use = "secondary"
    elif "primary" in low or "pitch" in low or "ferment" in low:
        use = "primary"
    elif "mash" in low:
        use = "mash"
    elif "bottle" in low or "bottling" in low or "keg" in low:
        use = "bottling"

    m_min = re.search(r"(?:at|@|for)?\s*(\d+(?:\.\d+)?)\s*(?:min|minutes?)\b", low)
    m_day = re.search(r"(?:for|at)?\s*(\d+(?:\.\d+)?)\s*days?\b", low)
    if m_min:
        time_min = float(m_min.group(1))
    elif m_day:
        time_min = float(m_day.group(1))
        time_is_days = True

    m_qty = re.match(
        r"^(\d+\s+\d+/\d+|\d+/\d+|\d+(?:\.\d+)?)\s*"
        r"(lb|lbs|oz|ounce|ounces|kg|g|grams?|ml|l|tsp|tbsp|tablet|tablets|pkg|pack|packet|staves?|sticks?|beans?|unit|units|whirlfloc)(?:\.|\b)\s*(.*)$",
        clean,
        re.I,
    )

    if m_qty:
        qty_val = _parse_fraction(m_qty.group(1))
        raw_unit = m_qty.group(2).lower().rstrip(".")
        rest = _strip_metric_parens(m_qty.group(3))
        if raw_unit == "whirlfloc":
            rest = f"Whirlfloc {rest}".strip()
            raw_unit = "tablet"
        mass_g = _unit_to_mass_g(qty_val, raw_unit)
        if mass_g is not None:
            amount = mass_g
            unit_kind = "mass_g"
            unit = "g"
        elif raw_unit in ("ml", "l"):
            amount = round(l_to_ml(qty_val), 2) if raw_unit == "l" else round(qty_val, 2)
            unit_kind = "volume_ml"
            unit = "ml"
        elif raw_unit in ("tsp", "tbsp"):
            amount = round(qty_val, 2)
            unit_kind = "volume_ml"
            unit = raw_unit
        else:
            amount = round(qty_val, 2)
            unit_kind = "count"
            unit = raw_unit
        raw_name = rest or clean
    elif (m_cnt_item := re.match(
        r"^(\d+(?:\.\d+)?)\s+([a-zA-Z][a-zA-Z\s-]{1,40}?(?:beans?|sticks?|staves?|tablets?|pods?|cones?))\b(.*)$",
        clean,
        re.I,
    )):
        amount = round(float(m_cnt_item.group(1)), 2)
        unit_kind = "count"
        unit = "items"
        raw_name = (m_cnt_item.group(2) + m_cnt_item.group(3)).strip()
    else:
        # Quantity-less misc line (e.g., "Irish moss at 15 min")
        raw_name = clean
        if "irish moss" in low:
            amount = 1.0
            unit_kind = "volume_ml"
            unit = "tsp"
        elif "whirlfloc" in low or "tablet" in low:
            amount = 1.0
            unit_kind = "count"
            unit = "tablet"
        else:
            amount = 1.0
            unit_kind = "count"
            unit = "unit"
        clean_label = re.sub(r"\s*(?:at|@)\s*\d+\s*(?:min|minutes?)\b.*$", "", raw_name, flags=re.I).strip()
        warnings.append(
            f"'{_clean_display_name(clean_label or raw_name)}' had no quantity listed on AHA — defaulted to {amount:g} {unit}; verify before brewing."
        )

    # Strip trailing timing clauses from display name
    misc_name = re.sub(r"\s*(?:at|@)\s*\d+(?:\.\d+)?\s*(?:min|minutes?|days?)\b.*$", "", raw_name, flags=re.I)
    misc_name = re.sub(r"\s*\(\s*\d+(?:\.\d+)?\s*(?:min|minutes?)\s*\)\s*", "", misc_name, flags=re.I)
    misc_name = _clean_display_name(misc_name)
    if not misc_name:
        return None

    return RecipeMisc(
        name=misc_name,
        amount=amount,
        unit_kind=unit_kind,
        unit=unit,
        use=use,
        time_min=time_min,
        time_is_days=time_is_days,
        type=_classify_misc_type(low),
    )


def _duration_to_days(val: int, unit: str) -> int:
    return val * 7 if unit.lower().startswith("week") else val


def _parse_fermentation_clause(clause: str) -> list[FermentationStep]:
    steps: list[FermentationStep] = []

    m_prim = re.search(
        r"ferment\s+at\s+(\d+(?:\.\d+)?)\s*°?\s*([FC])"
        r"(?:\s*\([^)]*\))?"
        r"(?:\s+for\s+(\d+)\s*(days?|weeks?))?",
        clause,
        re.I,
    )
    if m_prim:
        t_c = _to_temp_c(float(m_prim.group(1)), m_prim.group(2))
        days = _duration_to_days(int(m_prim.group(3)), m_prim.group(4)) if m_prim.group(3) else 14
        steps.append(FermentationStep(name="Primary", target_temp_c=t_c, duration_days=days))

    m_ramp = re.search(
        r"(?:then\s+)?(?:raise|ramp|increase)\s+(?:temp(?:erature)?\s+)?to\s+(\d+(?:\.\d+)?)\s*°?\s*([FC])"
        r"(?:\s*\([^)]*\))?"
        r"(?:\s+for\s+(\d+)\s*(days?|weeks?)|\s+until\s+(?:final\s+gravity|fg|complete|fermentation\s+is\s+complete))?",
        clause,
        re.I,
    )
    if m_ramp:
        t_c = _to_temp_c(float(m_ramp.group(1)), m_ramp.group(2))
        days = _duration_to_days(int(m_ramp.group(3)), m_ramp.group(4)) if m_ramp.group(3) else 7
        steps.append(FermentationStep(name="Diacetyl Rest / Finish", target_temp_c=t_c, duration_days=days))

    return steps


def _parse_brewing_notes(
    notes_text: str,
    primary_yeast: RecipeYeast | None = None,
) -> dict[str, Any]:
    """Deterministically extract mash steps, boil time, whirlpool/dry-hop timings, and fermentation schedules."""
    result: dict[str, Any] = {
        "mash_steps": [],
        "mash_profile_name": "",
        "boil_time_min": None,
        "whirlpool_min": None,
        "dry_hop_days": None,
        "fermentation_steps": [],
        "fermentation_profile_name": "",
        "fermentation_alternatives": {},
    }
    if not notes_text:
        return result

    # 1. Mash steps
    mash_steps: list[MashStep] = []
    m_in = re.search(
        r"mash(?:\s+in)?\s+at\s+(\d+(?:\.\d+)?)\s*°?\s*([FC])[^.]{0,120}?"
        r"(?:rest|hold|for)\s+(?:for\s+)?(\d+)\s*(?:min|minutes?)",
        notes_text,
        re.I,
    )
    if m_in:
        mash_steps.append(
            MashStep(
                name="Saccharification",
                step_type="infusion",
                target_temp_c=_to_temp_c(float(m_in.group(1)), m_in.group(2)),
                duration_min=int(m_in.group(3)),
            )
        )
    else:
        # Handle split sentence: "Mash in at 151°F (66°C) with 4.6 gals... Rest 60 min."
        m_in_temp = re.search(r"mash(?:\s+in)?\s+at\s+(\d+(?:\.\d+)?)\s*°?\s*([FC])", notes_text, re.I)
        if m_in_temp:
            after = notes_text[m_in_temp.end(): m_in_temp.end() + 140]
            m_rest = re.search(r"(?:rest|hold|for)\s+(?:for\s+)?(\d+)\s*(?:min|minutes?)", after, re.I)
            mash_steps.append(
                MashStep(
                    name="Saccharification",
                    step_type="infusion",
                    target_temp_c=_to_temp_c(float(m_in_temp.group(1)), m_in_temp.group(2)),
                    duration_min=int(m_rest.group(1)) if m_rest else 60,
                )
            )

    for m_step in re.finditer(
        r"(?:ramp|raise|step|heat)\s+(?:up\s+)?to\s+(\d+(?:\.\d+)?)\s*°?\s*([FC])[^.]{0,80}?"
        r"(?:hold|rest|for)\s+(?:for\s+)?(\d+)\s*(?:min|minutes?)",
        notes_text,
        re.I,
    ):
        temp_c = _to_temp_c(float(m_step.group(1)), m_step.group(2))
        if temp_c >= 45.0:  # guard against matching fermentation ramp temps
            mash_steps.append(
                MashStep(
                    name="Step Rest",
                    step_type="temperature",
                    target_temp_c=temp_c,
                    duration_min=int(m_step.group(3)),
                )
            )

    m_out = re.search(
        r"mash[\s-]*out\s+at\s+(\d+(?:\.\d+)?)\s*°?\s*([FC])(?:[^.]{0,50}?(?:hold|rest|for)\s+(\d+)\s*(?:min|minutes?))?",
        notes_text,
        re.I,
    )
    if m_out:
        mash_steps.append(
            MashStep(
                name="Mash Out",
                step_type="temperature",
                target_temp_c=_to_temp_c(float(m_out.group(1)), m_out.group(2)),
                duration_min=int(m_out.group(3)) if m_out.group(3) else 10,
            )
        )

    if mash_steps:
        result["mash_steps"] = mash_steps
        result["mash_profile_name"] = "Step Mash" if len(mash_steps) > 1 else "Single Infusion"

    # 2. Boil time
    m_boil = re.search(r"\bboil\s+(?:for\s+)?(\d{2,3})\s*(?:min|minutes?)\b", notes_text, re.I)
    if m_boil:
        result["boil_time_min"] = int(m_boil.group(1))

    # 3. Whirlpool & Dry hop timing backfill
    m_wp = re.search(r"\b(?:whirlpool|hop\s*stand)\s+(?:for\s+)?(\d+)\s*(?:min|minutes?)\b", notes_text, re.I)
    if m_wp:
        result["whirlpool_min"] = float(m_wp.group(1))

    m_dh = re.search(r"\bdry[\s-]*hop\s+(?:for\s+)?(\d+)\s*days?\b", notes_text, re.I)
    if m_dh:
        result["dry_hop_days"] = int(m_dh.group(1))

    # 4. Shared post-fermentation cold conditioning / lagering step
    cold_step: FermentationStep | None = None
    m_cold = re.search(
        r"(?:cold\s+condition|lager|cold\s+crash)\s+(?:for\s+)?(\d+)\s*(days?|weeks?)\s+at\s+(\d+(?:\.\d+)?)\s*°?\s*([FC])",
        notes_text,
        re.I,
    )
    if not m_cold:
        m_cold_alt = re.search(
            r"(?:cold\s+condition|lager|cold\s+crash)\s+at\s+(\d+(?:\.\d+)?)\s*°?\s*([FC])[^.]{0,40}?for\s+(\d+)\s*(days?|weeks?)",
            notes_text,
            re.I,
        )
        if m_cold_alt:
            cold_step = FermentationStep(
                name="Cold Condition",
                target_temp_c=_to_temp_c(float(m_cold_alt.group(1)), m_cold_alt.group(2)),
                duration_days=_duration_to_days(int(m_cold_alt.group(3)), m_cold_alt.group(4)),
            )
    else:
        cold_step = FermentationStep(
            name="Cold Condition",
            target_temp_c=_to_temp_c(float(m_cold.group(3)), m_cold.group(4)),
            duration_days=_duration_to_days(int(m_cold.group(1)), m_cold.group(2)),
        )

    # 5. Conditional dual yeast paths ("If using ale yeast, ... If using a hybrid lager yeast, ...")
    alt_schedules: dict[str, list[FermentationStep]] = {}
    for m_cond in re.finditer(
        r"if\s+using\s+(?:a\s+)?(hybrid\s+lager|lager|ale)\s+yeast,\s*([^.]+\.)",
        notes_text,
        re.I,
    ):
        key = re.sub(r"\s+", "_", m_cond.group(1).lower().strip())
        steps = _parse_fermentation_clause(m_cond.group(2))
        if steps:
            if cold_step:
                steps.append(cold_step.model_copy())
            alt_schedules[key] = steps

    if alt_schedules:
        result["fermentation_alternatives"] = alt_schedules
        _, preferred_family = _guess_yeast_attenuation_and_family(
            f"{primary_yeast.lab} {primary_yeast.code} {primary_yeast.name}" if primary_yeast else ""
        )
        chosen_key = (
            preferred_family
            if preferred_family in alt_schedules
            else ("hybrid_lager" if "hybrid_lager" in alt_schedules else next(iter(alt_schedules)))
        )
        result["fermentation_steps"] = alt_schedules[chosen_key]
        result["fermentation_profile_name"] = chosen_key.replace("_", " ").title()
    else:
        steps = _parse_fermentation_clause(notes_text)
        if cold_step:
            steps.append(cold_step)
        if steps:
            result["fermentation_steps"] = steps
            result["fermentation_profile_name"] = "Multi-Stage" if len(steps) > 1 else "Single Stage"

    return result


# ---------------------------------------------------------------------------
# Published Specs & Reconciliation
# ---------------------------------------------------------------------------

def _parse_published_specs_from_lines(lines: list[str]) -> tuple[PublishedRecipeSpecs, float | None, int | None]:
    """Parse Specifications key/value lines into PublishedRecipeSpecs, batch_size_ml, and efficiency."""
    pub = PublishedRecipeSpecs()
    batch_size_ml: float | None = None
    efficiency_pct: float | None = None

    for ln in lines:
        clean = re.sub(r"\s+", " ", ln).strip()
        if not clean:
            continue

        m_yield = re.match(r"^(?:yield|batch\s*size)\s*:\s*(.+)$", clean, re.I)
        if m_yield:
            val_str = m_yield.group(1).strip()
            pub.yield_text = val_str
            # Prefer exact metric liters in parentheses if present (e.g. "5 U.S. gal. (18.93 L)")
            m_gal = re.search(r"(\d+(?:\.\d+)?)\s*(?:U\.S\.\s*)?gal", val_str, re.I)
            m_lit = re.search(r"(\d+(?:\.\d+)?)\s*(?:L|liters?|litres?)\b", val_str, re.I)
            if m_gal:
                batch_size_ml = round(gal_to_ml(float(m_gal.group(1))), 2)
            elif m_lit:
                batch_size_ml = round(l_to_ml(float(m_lit.group(1))), 2)
            continue

        m_eff = re.match(r"^efficiency\s*:\s*(\d+(?:\.\d+)?)\s*%?", clean, re.I)
        if m_eff:
            efficiency_pct = float(m_eff.group(1))
            pub.efficiency_pct = efficiency_pct
            continue

        m_og = re.match(r"^(?:original\s+gravity|og)\s*:\s*(1\.\d{3})", clean, re.I)
        if m_og and pub.og is None:
            pub.og = float(m_og.group(1))
            continue

        m_fg = re.match(r"^(?:final\s+gravity|fg)\s*:\s*(1\.\d{3})", clean, re.I)
        if m_fg and pub.fg is None:
            pub.fg = float(m_fg.group(1))
            continue

        m_abv = re.match(r"^abv\s*:\s*(\d+(?:\.\d+)?)\s*%?", clean, re.I)
        if m_abv and pub.abv_pct is None:
            pub.abv_pct = float(m_abv.group(1))
            continue

        m_ibu = re.match(r"^ibu\s*:\s*(\d+(?:\.\d+)?)", clean, re.I)
        if m_ibu and pub.ibu is None:
            pub.ibu = float(m_ibu.group(1))
            continue

        m_srm = re.match(r"^srm\s*:\s*(\d+(?:\.\d+)?)", clean, re.I)
        if m_srm and pub.srm is None:
            pub.srm = float(m_srm.group(1))
            continue

    has_any = any(
        v is not None and v != ""
        for v in (pub.og, pub.fg, pub.abv_pct, pub.ibu, pub.srm, pub.yield_text, pub.efficiency_pct)
    )
    return (pub if has_any else PublishedRecipeSpecs()), batch_size_ml, efficiency_pct


def reconcile_published_specs(
    summary: RecipeCalculationResult,
    published: PublishedRecipeSpecs | None,
    source_label: str = "AHA",
) -> list[str]:
    """Compare Carson's calculated stats against published specs and return divergence warnings."""
    if not published:
        return []
    notes: list[str] = []
    if published.og is not None and abs(summary.og - published.og) > 0.006:
        notes.append(
            f"Calculated OG ({summary.og:.3f}) differs from {source_label} published OG ({published.og:.3f}) — verify fermentable weights or efficiency."
        )
    if published.ibu is not None and abs(summary.ibu - published.ibu) > 8.0:
        notes.append(
            f"Calculated IBU ({summary.ibu:.1f}) differs from {source_label} published IBU ({published.ibu:.1f}) — verify hop alpha acids and boil times."
        )
    if published.srm is not None and abs(summary.color_srm - published.srm) > 3.0:
        notes.append(
            f"Calculated SRM ({summary.color_srm:.1f}) differs from {source_label} published SRM ({published.srm:.1f}) — verify grain Lovibond ratings."
        )
    if published.abv_pct is not None and abs(summary.abv_pct - published.abv_pct) > 0.6:
        notes.append(
            f"Calculated ABV ({summary.abv_pct:.1f}%) differs from {source_label} published ABV ({published.abv_pct:.1f}%) — verify yeast attenuation."
        )
    return notes


# ---------------------------------------------------------------------------
# Section-Aware AHA DOM Extraction
# ---------------------------------------------------------------------------

def _classify_ingredient_heading(heading: str) -> str | None:
    low = re.sub(r"[:\s]+", " ", heading.lower()).strip()
    if not low or len(low) > 45:
        return None
    if re.search(r"\b(?:malts?|grains?|fermentables?|adjuncts?|sugars?|honey|fruit|grist|extract)\b", low):
        return "malts"
    if re.search(r"\bhops?\b", low):
        return "hops"
    if re.search(r"\bwater\b", low):
        return "water"
    if re.search(r"\b(?:yeasts?|cultures?|bacteria)\b", low):
        return "yeast"
    if re.search(r"\b(?:additional|misc|other|spices?|finings?|nutrients?|clarifiers?|post-fermentation|day of batching)\b", low):
        return "misc"
    return None


def _extract_ingredient_buckets(ing_panel: Tag) -> dict[str, list[str]]:
    """Walk the AHA Ingredients container sequentially, grouping lines by subsection heading."""
    buckets: dict[str, list[str]] = {
        "malts": [],
        "hops": [],
        "water": [],
        "yeast": [],
        "misc": [],
        "unknown": [],
    }
    current = "unknown"

    # Find the inner wrapper div after the <h3>Ingredients:</h3>
    inner_divs = [c for c in ing_panel.find_all("div", recursive=False)]
    container = inner_divs[0] if inner_divs else ing_panel

    for child in container.children:
        if not isinstance(child, Tag):
            continue
        if child.name in ("h3", "h4", "h5"):
            sec = _classify_ingredient_heading(child.get_text(" ", strip=True))
            if sec:
                current = sec
            continue
        if child.name == "strong":
            sec = _classify_ingredient_heading(child.get_text(" ", strip=True))
            if sec:
                current = sec
            continue
        if child.name == "p":
            txt = re.sub(r"\s+", " ", child.get_text(" ", strip=True))
            if not txt:
                continue
            strong = child.find("strong")
            if strong:
                strong_txt = re.sub(r"\s+", " ", strong.get_text(" ", strip=True))
                sec = _classify_ingredient_heading(strong_txt)
                if sec:
                    current = sec
                    remainder = txt[len(strong_txt):].strip(" :-")
                    if remainder:
                        buckets[current].append(remainder)
                    continue
            buckets[current].append(txt)
        elif child.name in ("ul", "ol"):
            for li in child.find_all("li", recursive=False):
                txt = re.sub(r"\s+", " ", li.get_text(" ", strip=True))
                if txt:
                    buckets[current].append(txt)
        elif child.name == "div":
            for el in child.find_all(["p", "li"], recursive=True):
                txt = re.sub(r"\s+", " ", el.get_text(" ", strip=True))
                if txt:
                    buckets[current].append(txt)

    return buckets


def _extract_additional_sections(additional_div: Tag) -> list[tuple[str, list[str]]]:
    """Split .recipe-additional into ordered (heading, paragraphs) sections."""
    sections: list[tuple[str, list[str]]] = []
    cur_heading = "Additional Notes"
    cur_paras: list[str] = []

    for child in additional_div.children:
        if not isinstance(child, Tag):
            continue
        if child.name in ("h2", "h3", "h4", "h5"):
            if cur_paras:
                sections.append((cur_heading, cur_paras))
                cur_paras = []
            cur_heading = re.sub(r"\s+", " ", child.get_text(" ", strip=True)).rstrip(":")
            continue
        if child.name == "p":
            txt = re.sub(r"\s+", " ", child.get_text(" ", strip=True))
            if not txt:
                continue
            strong = child.find("strong")
            if strong and len(txt) <= 60 and re.sub(r"\s+", " ", strong.get_text(" ", strip=True)) == txt:
                if cur_paras:
                    sections.append((cur_heading, cur_paras))
                    cur_paras = []
                cur_heading = txt.rstrip(":")
                continue
            cur_paras.append(txt)
        elif child.name in ("ul", "ol"):
            for li in child.find_all("li"):
                txt = re.sub(r"\s+", " ", li.get_text(" ", strip=True))
                if txt:
                    cur_paras.append(f"• {txt}")

    if cur_paras:
        sections.append((cur_heading, cur_paras))
    return sections


def _extract_author_and_tags(direction_paras: list[str]) -> tuple[str, list[str], list[str]]:
    """Extract brewer author, award tags, and clean background paragraphs (stripping sponsor boilerplate)."""
    author = "American Homebrewers Association"
    tags: list[str] = []
    clean_paras: list[str] = []

    for p in direction_paras:
        txt = re.sub(r"\s+", " ", p).strip()
        if not txt:
            continue
        if re.match(r"^brought\s+to\s+you\s+by\b", txt, re.I):
            continue
        clean_paras.append(txt)

        if author == "American Homebrewers Association":
            m_auth = re.search(
                r"(?i:recipe\s+(?:courtesy|by)\s+(?:of\s+)?(?:aha\s+member\s+)?|created\s+by\s+(?:[^,]+?\s+founder\s+)?)"
                r"([A-Z][A-Za-z.'\-]+(?:\s+[A-Z][A-Za-z.'\-]+){1,3})(?=\s+of\b|,|\.)",
                txt,
            )
            if m_auth:
                author = m_auth.group(1).strip()

        m_medal = re.search(
            r"\b(gold|silver|bronze)\s+medal\s+in\s+the\s+(\d{4})\s+National\s+Homebrew\s+Competition",
            txt,
            re.I,
        )
        if m_medal:
            tag = f"NHC {m_medal.group(2)} {m_medal.group(1).title()}"
            if tag not in tags:
                tags.append(tag)

    return author, tags, clean_paras


def _detect_paywall(soup: BeautifulSoup, article: Tag | None, has_ingredients: bool) -> bool:
    if has_ingredients:
        return False
    scope = article or soup
    if scope.select_one("#members-only-prompt, #members-only-recipe, .member-only, .members-only, .aha-member-gate"):
        return True
    txt = scope.get_text(" ", strip=True).lower()
    if any(
        marker in txt
        for marker in (
            "aha member-only content",
            "this recipe is for aha members",
            "member-only recipe",
            "members-only recipe",
            "join the aha to view",
            "log in to view this recipe",
            "become an aha member",
        )
    ):
        return True
    return False


# ---------------------------------------------------------------------------
# Plain-Text Parser (Paste Fallback & Unit Tests)
# ---------------------------------------------------------------------------

def _parse_plain_line_heuristic(line: str, warnings: list[str]) -> tuple[str, Any] | None:
    """Fallback single-line classifier for pasted plain text without HTML sections."""
    clean = re.sub(r"\s+", " ", line).strip("•*- \t")
    if not clean or len(clean) < 3:
        return None
    low = clean.lower()

    # Ignore pure section headers
    if _classify_ingredient_heading(clean) and not re.match(r"^\d", clean):
        return None

    # Yeast check
    if any(
        k in low
        for k in (
            "yeast", "safale", "saflager", "safbrew", "wyeast", "white labs",
            "wlp", "omega", "imperial yeast", "lallemand", "nottingham", "us-05",
            "s-04", "w-34/70", "34/70", "s-23", "wb-06", "k-97", "t-58",
        )
    ):
        ys, _ = _parse_yeast_section([clean])
        if ys:
            return ("yeast", ys[0])

    # Avoid misparsing water lines like "10 gal. (37.9 L) RO water..." as 10 g misc
    if re.match(r"^\d+(?:\.\d+)?\s*(?:U\.S\.\s*)?gal", low):
        return None

    # Non-hop adjunct/spice misc check before oz+min hop heuristic (e.g. "6 oz. flaked coconut, in boil @ 15 min", "4 oz. cacao nibs")
    if any(k in low for k in ("coconut", "cacao", "cocoa", "vanilla", "irish moss", "whirlfloc", "coriander", "orange peel", "cinnamon", "coffee", "oak", "ginger", "nutrient", "fermaid", "gypsum", "calcium chloride", "epsom", "baking soda")):
        misc = _parse_misc_line(clean, warnings)
        if misc:
            return ("misc", misc)

    # Hop check: AA%, min/boil/dry hop/whirlpool/flameout, or hop keywords
    is_hop = bool(
        re.search(r"a\.?\s*a\.?|alpha|dry[\s-]*hop|whirlpool|hop\s*stand|flameout|\bpellet|\bhops?\b|\(\s*\d+\s*min", low)
        or (re.match(r"^\d+(?:\.\d+)?\s*(?:oz|ounce|g|gram)(?:\.|\b)", low) and re.search(r"\b\d+\s*min\b", low))
    )
    if is_hop:
        hop = _parse_hop_line(clean)
        if hop:
            return ("hop", hop)

    # Fermentable check
    ferm_keywords = (
        "malt", "grain", "barley", "wheat", "oats", "rye", "flaked", "crystal",
        "caramel", "cara", "pilsner", "pils", "2-row", "maris otter", "vienna",
        "munich", "chocolate", "roast", "black patent", "victory", "biscuit",
        "honey", "sugar", "dextrose", "lactose", "lme", "dme", "extract",
        "candi", "rice", "corn", "melanoidin", "dextrin", "special b", "golden promise",
    )
    if any(k in low for k in ferm_keywords):
        ferm = _parse_fermentable_line(clean)
        if ferm:
            return ("fermentable", ferm)

    # Misc check (including quantity-less Irish moss / Whirlfloc)
    if any(k in low for k in ("irish moss", "whirlfloc", "gypsum", "calcium chloride", "epsom", "baking soda", "nutrient", "fermaid", "coriander", "orange peel", "cinnamon", "vanilla", "oak")):
        misc = _parse_misc_line(clean, warnings)
        if misc:
            return ("misc", misc)

    return None


def parse_aha_text_detailed(
    text: str,
    source_url: str = "",
    default_name: str = "AHA Recipe",
) -> AhaParseResult:
    """Deterministically parse pasted AHA plain text into LibraryRecipeIn (unscaled)."""
    warnings: list[str] = []
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    if not lines:
        raise ValueError("Recipe text is empty.")

    name = default_name
    if lines and len(lines[0]) < 120 and not re.match(r"^\d", lines[0]):
        name = lines[0].strip("#: ")

    pub_specs, batch_ml, eff_pct = _parse_published_specs_from_lines(lines)
    if batch_ml is None:
        batch_ml = gal_to_ml(5.0)
    if eff_pct is None:
        eff_pct = 75.0

    style_name = ""
    boil_time = 60
    for ln in lines:
        m_st = re.match(r"^(?:style|category)\s*:\s*(.+)$", ln, re.I)
        if m_st and not style_name:
            style_name = m_st.group(1).strip()
        m_bt = re.match(r"^boil\s*time\s*:\s*(\d+)\s*min", ln, re.I)
        if m_bt:
            boil_time = int(m_bt.group(1))

    # Track optional section headers in pasted text too
    current_sec: str | None = None
    ferms: list[RecipeFermentable] = []
    hops: list[RecipeHop] = []
    yeasts: list[RecipeYeast] = []
    yeast_alts: list[RecipeYeast] = []
    miscs: list[RecipeMisc] = []
    water_lines: list[str] = []
    yeast_lines: list[str] = []
    skip_variant = False

    for ln in lines[1:]:
        low = ln.lower()
        if re.match(r"^(?:partial\s+mash|extract)\s+version\b", low):
            skip_variant = True
            continue
        if skip_variant:
            continue

        sec = _classify_ingredient_heading(ln) if not re.match(r"^\d", ln) else None
        if sec:
            current_sec = sec
            continue
        if re.match(r"^(?:directions|brewing\s+notes|specifications)\s*:?$", low):
            current_sec = None
            continue

        if current_sec == "malts":
            f = _parse_fermentable_line(ln)
            if f:
                ferms.append(f)
                continue
        elif current_sec == "hops":
            h = _parse_hop_line(ln)
            if h:
                hops.append(h)
                continue
        elif current_sec == "water":
            water_lines.append(ln)
            continue
        elif current_sec == "yeast":
            yeast_lines.append(ln)
            continue
        elif current_sec == "misc":
            m = _parse_misc_line(ln, warnings)
            if m:
                miscs.append(m)
                continue

        parsed = _parse_plain_line_heuristic(ln, warnings)
        if not parsed:
            continue
        kind, obj = parsed
        if kind == "fermentable":
            ferms.append(obj)
        elif kind == "hop":
            hops.append(obj)
        elif kind == "yeast":
            yeasts.append(obj)
        elif kind == "misc":
            miscs.append(obj)

    water_profile: WaterProfile | None = None
    if water_lines:
        water_profile, salt_miscs = _parse_water_section(water_lines, name)
        miscs = salt_miscs + miscs

    if yeast_lines:
        ys, alts = _parse_yeast_section(yeast_lines)
        yeasts = ys
        yeast_alts = alts

    notes_parsed = _parse_brewing_notes(text, yeasts[0] if yeasts else None)
    if notes_parsed["boil_time_min"]:
        boil_time = notes_parsed["boil_time_min"]

    for h in hops:
        if h.use == "hopstand" and h.time_min is None:
            h.time_min = notes_parsed["whirlpool_min"] or 20.0
        if h.use == "dry_hop" and h.dry_hop_day is None:
            h.dry_hop_day = notes_parsed["dry_hop_days"] or 5

    mash_steps = notes_parsed["mash_steps"] or [MashStep(name="Saccharification", target_temp_c=66.7, duration_min=60)]
    ferm_steps = notes_parsed["fermentation_steps"] or [FermentationStep(name="Primary", target_temp_c=20.0, duration_days=14)]

    if not ferms:
        warnings.append("No fermentables could be automatically parsed — please review and add manually.")
    if not hops:
        warnings.append("No hops could be automatically parsed — please verify hop schedule.")

    bjcp_style = BjcpStyle(name=style_name) if style_name else None
    has_pub = any(
        v is not None and v != ""
        for v in (pub_specs.og, pub_specs.fg, pub_specs.abv_pct, pub_specs.ibu, pub_specs.srm, pub_specs.yield_text, pub_specs.efficiency_pct)
    )

    recipe = LibraryRecipeIn(
        name=name,
        author="American Homebrewers Association",
        style_name=style_name,
        recipe_type="All Grain",
        source_type="aha",
        source_external_id=source_url or None,
        source_url=source_url,
        batch_size_ml=batch_ml,
        boil_time_min=boil_time,
        efficiency_pct=eff_pct,
        recipe_spec=RecipeSpec(
            fermentables=ferms,
            hops=hops,
            yeasts=yeasts,
            miscs=miscs,
            mash_profile_name=notes_parsed["mash_profile_name"],
            mash_steps=mash_steps,
            fermentation_profile_name=notes_parsed["fermentation_profile_name"],
            fermentation_steps=ferm_steps,
            water_profile=water_profile,
            bjcp_style=bjcp_style,
            boil_time_min=boil_time,
        ),
        notes=text[:4000],
        raw_import_payload=text,
    )

    return AhaParseResult(
        recipe=recipe,
        warnings=warnings,
        published_specs=pub_specs if has_pub else None,
        yeast_alternatives=yeast_alts,
        fermentation_alternatives=notes_parsed["fermentation_alternatives"],
        paywall_detected=False,
    )


# ---------------------------------------------------------------------------
# HTML Parser (Primary Section-Aware AHA Path)
# ---------------------------------------------------------------------------

def parse_aha_html_detailed(html: str, source_url: str = "") -> AhaParseResult:
    """Deterministically parse an AHA recipe HTML page using section-aware DOM extraction."""
    soup = BeautifulSoup(html, "html.parser")
    warnings: list[str] = []

    article = soup.find("article")
    title_el = (article.select_one("h1.entry-title") if article else None) or soup.find("h1")
    title = re.sub(r"\s+", " ", title_el.get_text(" ", strip=True)) if title_el else "AHA Recipe"

    # 1. Check structured AHA DOM (`div.ingredients` inside `article.recipes`)
    ing_wrapper = (article.select_one("div.ingredients") if article else None) or soup.select_one("div.ingredients")

    if not ing_wrapper:
        # Check for Schema.org Recipe JSON-LD fallback (non-standard or older saved pages)
        for script in soup.find_all("script", type="application/ld+json"):
            try:
                payload = json.loads(script.string or "")
            except Exception:
                continue
            nodes = payload.get("@graph", [payload]) if isinstance(payload, dict) else (payload if isinstance(payload, list) else [])
            for node in nodes:
                if isinstance(node, dict) and node.get("@type") == "Recipe":
                    r_name = str(node.get("name") or title or "AHA Recipe").strip()
                    ing_list = node.get("recipeIngredient") or []
                    instr = node.get("recipeInstructions") or []
                    instr_text = (
                        "\n".join(i.get("text", str(i)) if isinstance(i, dict) else str(i) for i in instr)
                        if isinstance(instr, list)
                        else str(instr)
                    )
                    combined = "\n".join([r_name] + [str(x) for x in ing_list] + [instr_text])
                    res = parse_aha_text_detailed(combined, source_url=source_url, default_name=r_name)
                    if node.get("recipeCategory"):
                        cat = node["recipeCategory"]
                        res.recipe.style_name = str(cat[0] if isinstance(cat, list) else cat)
                    res.recipe.raw_import_payload = html
                    return res

        # Paywall check before falling back to plain text
        if _detect_paywall(soup, article, has_ingredients=False):
            empty_recipe = LibraryRecipeIn(
                name=title,
                author="American Homebrewers Association",
                source_type="aha",
                source_external_id=source_url or None,
                source_url=source_url,
                recipe_spec=RecipeSpec(),
                raw_import_payload=html,
            )
            return AhaParseResult(
                recipe=empty_recipe,
                warnings=[
                    "This AHA recipe is behind the member paywall. Log in to homebrewersassociation.org in your browser, copy the recipe text (or save the HTML page), and paste/upload it here to import."
                ],
                paywall_detected=True,
            )

        # Generic HTML fallback
        main = article or soup.find("main") or soup
        extracted_lines = [title] if title else []
        for tag in main.find_all(["li", "p"], recursive=True):
            txt = re.sub(r"\s+", " ", tag.get_text(" ", strip=True))
            if txt and 3 <= len(txt) <= 400:
                extracted_lines.append(txt)
        res = parse_aha_text_detailed("\n".join(extracted_lines), source_url=source_url, default_name=title)
        res.recipe.raw_import_payload = html
        return res

    # --- Structured AHA DOM Path ---
    # A. Published specs from header (.specs p.spec) and Specifications div
    spec_lines: list[str] = []
    ing_panel: Tag | None = None
    spec_panel: Tag | None = None

    for child_div in ing_wrapper.find_all("div", recursive=False):
        h3 = child_div.find("h3")
        h3_txt = h3.get_text(" ", strip=True).lower() if h3 else ""
        if "specification" in h3_txt:
            spec_panel = child_div
        elif "ingredient" in h3_txt:
            ing_panel = child_div

    if spec_panel:
        for p in spec_panel.find_all("p"):
            txt = re.sub(r"\s+", " ", p.get_text(" ", strip=True))
            if txt:
                spec_lines.append(txt)

    if article:
        for p in article.select(".entry-header .specs p.spec"):
            txt = re.sub(r"\s+", " ", p.get_text(" ", strip=True))
            if txt:
                spec_lines.append(txt)

    pub_specs, batch_ml, eff_pct = _parse_published_specs_from_lines(spec_lines)
    if batch_ml is None:
        batch_ml = round(gal_to_ml(5.0), 2)
        warnings.append("Yield was not found in Specifications — defaulted to 5.0 gal (unscaled).")
    if eff_pct is None:
        eff_pct = 75.0

    # B. Style from .recipe-meta .style
    style_name = ""
    style_el = (article.select_one(".recipe-meta .style a") if article else None) or soup.select_one(".recipe-meta .style a")
    if style_el:
        style_name = re.sub(r"\s+", " ", style_el.get_text(" ", strip=True))

    # C. Section-aware ingredient buckets
    buckets = _extract_ingredient_buckets(ing_panel) if ing_panel else {
        "malts": [], "hops": [], "water": [], "yeast": [], "misc": [], "unknown": []
    }

    ferms: list[RecipeFermentable] = []
    for ln in buckets["malts"]:
        f = _parse_fermentable_line(ln)
        if f:
            ferms.append(f)
        else:
            warnings.append(f"Could not parse fermentable line: '{ln}'")

    hops: list[RecipeHop] = []
    for ln in buckets["hops"]:
        h = _parse_hop_line(ln)
        if h:
            hops.append(h)
        else:
            warnings.append(f"Could not parse hop line: '{ln}'")

    water_profile, salt_miscs = _parse_water_section(buckets["water"], title)
    yeasts, yeast_alts = _parse_yeast_section(buckets["yeast"])

    miscs: list[RecipeMisc] = list(salt_miscs)
    for ln in buckets["misc"]:
        m = _parse_misc_line(ln, warnings)
        if m:
            miscs.append(m)

    # Route any unheaded lines heuristically
    for ln in buckets["unknown"]:
        parsed = _parse_plain_line_heuristic(ln, warnings)
        if not parsed:
            continue
        kind, obj = parsed
        if kind == "fermentable":
            ferms.append(obj)
        elif kind == "hop":
            hops.append(obj)
        elif kind == "yeast" and not yeasts:
            yeasts.append(obj)
        elif kind == "misc":
            miscs.append(obj)

    # D. Directions & Author attribution
    dir_container = (
        (article.select_one(".directions [itemprop='recipeInstructions']") if article else None)
        or (article.select_one(".directions") if article else None)
    )
    dir_paras = [
        re.sub(r"\s+", " ", p.get_text(" ", strip=True))
        for p in (dir_container.find_all("p") if dir_container else [])
        if p.get_text(" ", strip=True)
    ]
    author, tags, clean_dir_paras = _extract_author_and_tags(dir_paras)

    # E. Additional sections (.recipe-additional): Brewing Notes vs Partial Mash / Extract variants
    additional_div = (article.select_one(".recipe-additional") if article else None) or soup.select_one(".recipe-additional")
    additional_sections = _extract_additional_sections(additional_div) if additional_div else []

    brewing_notes_parts: list[str] = []
    other_note_blocks: list[str] = []

    for sec_heading, sec_paras in additional_sections:
        low_h = sec_heading.lower()
        body = "\n".join(sec_paras)
        if any(k in low_h for k in ("brewing notes", "directions", "instructions", "method", "process", "batch notes")):
            brewing_notes_parts.append(body)
        else:
            # Partial Mash Version, Extract Version, etc. — isolated strictly to Notes
            other_note_blocks.append(f"{sec_heading}\n{body}")

    # Parse schedules from Brewing Notes (and fallback to directions if Brewing Notes is absent)
    schedule_source = "\n".join(brewing_notes_parts) if brewing_notes_parts else "\n".join(clean_dir_paras)
    notes_parsed = _parse_brewing_notes(schedule_source, yeasts[0] if yeasts else None)

    boil_time = notes_parsed["boil_time_min"] or 60

    # Backfill hop whirlpool and dry-hop durations from Brewing Notes
    for h in hops:
        if h.use == "hopstand" and h.time_min is None:
            h.time_min = notes_parsed["whirlpool_min"] or 20.0
        if h.use == "dry_hop" and h.dry_hop_day is None:
            h.dry_hop_day = notes_parsed["dry_hop_days"] or 5

    mash_steps = notes_parsed["mash_steps"] or [MashStep(name="Saccharification", target_temp_c=66.7, duration_min=60)]
    ferm_steps = notes_parsed["fermentation_steps"] or [FermentationStep(name="Primary", target_temp_c=20.0, duration_days=14)]

    # Assemble clean, chrome-free Notes
    note_sections: list[str] = []
    if clean_dir_paras:
        note_sections.append("\n\n".join(clean_dir_paras))
    if brewing_notes_parts:
        note_sections.append("Brewing Notes\n" + "\n\n".join(brewing_notes_parts))
    if other_note_blocks:
        note_sections.extend(other_note_blocks)
    clean_notes = "\n\n".join(note_sections).strip()

    if not ferms:
        warnings.append("No fermentables were detected in this AHA recipe — review before saving.")
    if not hops:
        warnings.append("No hops were detected in this AHA recipe — verify if this is a mead/cider or check the hop schedule.")

    bjcp_style = BjcpStyle(name=style_name, category=style_name) if style_name else None
    has_pub = any(
        v is not None and v != ""
        for v in (pub_specs.og, pub_specs.fg, pub_specs.abv_pct, pub_specs.ibu, pub_specs.srm, pub_specs.yield_text, pub_specs.efficiency_pct)
    )

    recipe = LibraryRecipeIn(
        name=title,
        author=author,
        style_name=style_name,
        style_category=style_name,
        recipe_type="All Grain",
        source_type="aha",
        source_external_id=source_url or None,
        source_url=source_url,
        batch_size_ml=batch_ml,
        boil_time_min=boil_time,
        efficiency_pct=eff_pct,
        recipe_spec=RecipeSpec(
            fermentables=ferms,
            hops=hops,
            yeasts=yeasts,
            miscs=miscs,
            mash_profile_name=notes_parsed["mash_profile_name"],
            mash_steps=mash_steps,
            fermentation_profile_name=notes_parsed["fermentation_profile_name"],
            fermentation_steps=ferm_steps,
            water_profile=water_profile,
            bjcp_style=bjcp_style,
            boil_time_min=boil_time,
        ),
        tags=tags,
        notes=clean_notes,
        raw_import_payload=html,
    )

    return AhaParseResult(
        recipe=recipe,
        warnings=warnings,
        published_specs=pub_specs if has_pub else None,
        yeast_alternatives=yeast_alts,
        fermentation_alternatives=notes_parsed["fermentation_alternatives"],
        paywall_detected=False,
    )


def _extract_memberclicks_oauth_url(paywall_html: str, safe_url: str) -> str:
    """Extract the official MemberClicks OAuth authorize URL from the AHA paywall page."""
    soup = BeautifulSoup(paywall_html, "html.parser")
    for a in soup.find_all("a", href=True):
        href = str(a["href"]).strip()
        parsed = urlparse(href)
        if (parsed.hostname or "").lower() == MEMBERCLICKS_HOST and "/oauth/v1/authorize" in parsed.path:
            return href
    state_path = urlparse(safe_url).path or "/"
    return (
        f"https://{MEMBERCLICKS_HOST}/oauth/v1/authorize"
        f"?response_type=code&client_id={DEFAULT_MEMBERCLICKS_CLIENT_ID}"
        f"&scope=read&state={quote(state_path, safe='/')}"
        f"&redirect_uri=https://homebrewersassociation.org"
    )


async def _login_aha_memberclicks(
    client: httpx.AsyncClient,
    safe_url: str,
    paywall_html: str,
    username: str,
    password: str,
) -> tuple[str, str | None]:
    """Authenticate with the user's AHA MemberClicks credentials via the official OAuth + WP AJAX flow.

    Matches homebrewersassociation.org's login-form.module.js protocol:
      1. GET MemberClicks /oauth/v1/authorize -> /login?return=...
      2. POST /ui-login/v1/authenticate -> { state: 0 (Authenticated), token }
      3. POST /index.php?option=com_user&task=loginByToken -> redirect to AHA /?code=...&state=...
      4. POST /wp-admin/admin-ajax.php (curlToSalesforceAuth) -> OAuth access_token + userId
      5. POST /wp-admin/admin-ajax.php (curlToSalesforceJSON) -> verify Active/Graced membership
      6. Set AHA member session cookies on homebrewersassociation.org and fetch recipe HTML.
    """
    oauth_url = _extract_memberclicks_oauth_url(paywall_html, safe_url)

    # Step 1: Initiate OAuth authorize -> redirects to /login?return=<base64> and sets MC session cookies
    login_page = await client.get(oauth_url)
    login_page.raise_for_status()
    login_qs = dict(parse_qsl(urlparse(str(login_page.url)).query))

    # Step 2: Submit credentials to MemberClicks ui-login/v1/authenticate
    auth_resp = await client.post(
        f"https://{MEMBERCLICKS_HOST}/ui-login/v1/authenticate",
        json={
            "username": username,
            "password": password,
            "authenticationType": 0,
            "keepMeLoggedIn": False,
            "preventLapsedAuth": True,
        },
        headers={
            **BROWSER_HEADERS,
            "Accept": "application/json, text/plain, */*",
            "Origin": f"https://{MEMBERCLICKS_HOST}",
            "Referer": str(login_page.url),
        },
    )
    try:
        auth_data = auth_resp.json()
    except Exception:
        auth_data = {}

    if auth_resp.status_code >= 400:
        msg = (
            auth_data.get("message")
            or auth_data.get("error_description")
            or auth_data.get("error")
            or f"HTTP {auth_resp.status_code}"
        )
        raise ValueError(f"AHA member login failed: {msg}")

    raw_state = auth_data.get("state")
    token = str(auth_data.get("token") or "")
    is_authenticated = (raw_state == 0) or (str(raw_state).lower() in ("0", "authenticated"))
    if not token or not is_authenticated:
        return (
            paywall_html,
            "AHA login requires additional interactive verification on homebrewer.memberclicks.net — log in via your browser and paste the recipe text/HTML instead.",
        )

    # Step 3: Submit mcid_token + return query params -> redirects back to homebrewersassociation.org/?code=...
    form_data = {k: v for k, v in login_qs.items() if k and k != "mcid_token"}
    form_data["mcid_token"] = token
    callback_resp = await client.post(
        f"https://{MEMBERCLICKS_HOST}/index.php?option=com_user&task=loginByToken",
        data=form_data,
        headers={
            **BROWSER_HEADERS,
            "Origin": f"https://{MEMBERCLICKS_HOST}",
            "Referer": str(login_page.url),
        },
    )
    callback_resp.raise_for_status()

    # Step 4: Exchange OAuth authorization code via AHA's admin-ajax.php curlToSalesforceAuth
    cb_qs = dict(parse_qsl(urlparse(str(callback_resp.url)).query))
    code = cb_qs.get("code")
    if code:
        ajax_url = "https://homebrewersassociation.org/wp-admin/admin-ajax.php"
        ajax_headers = {
            **BROWSER_HEADERS,
            "X-Requested-With": "XMLHttpRequest",
            "Origin": "https://homebrewersassociation.org",
            "Referer": str(callback_resp.url),
        }
        tok_resp = await client.post(
            ajax_url,
            data={
                "action": "curlToSalesforceAuth",
                "endpoint": (
                    f"https://{MEMBERCLICKS_HOST}/oauth/v1/token"
                    f"?grant_type=authorization_code&code={code}&scope=read"
                    f"&redirect_uri=https://homebrewersassociation.org"
                ),
                "method": "POST",
            },
            headers=ajax_headers,
        )
        tok_resp.raise_for_status()
        tok_wrap = tok_resp.json()
        if not tok_wrap.get("success"):
            raise ValueError("AHA OAuth token exchange failed — please retry or verify your AHA account.")
        tok_payload = json.loads(tok_wrap["data"]) if isinstance(tok_wrap.get("data"), str) else (tok_wrap.get("data") or {})
        access_token = str(tok_payload.get("access_token") or "")
        user_id = str(tok_payload.get("userId") or "")
        if not access_token or not user_id:
            raise ValueError("AHA OAuth token exchange did not return a member session.")

        # Step 5: Verify Active / Graced membership profile via curlToSalesforceJSON
        prof_resp = await client.post(
            ajax_url,
            data={
                "action": "curlToSalesforceJSON",
                "endpoint": f"https://{MEMBERCLICKS_HOST}/api/v1/profile/{user_id}",
                "method": "GET",
                "accessToken": access_token,
            },
            headers=ajax_headers,
        )
        prof_resp.raise_for_status()
        prof_wrap = prof_resp.json()
        prof = json.loads(prof_wrap["data"]) if isinstance(prof_wrap.get("data"), str) else (prof_wrap.get("data") or {})
        member_status = str(prof.get("[Member Status]") or "")
        if member_status not in ("Active", "Graced"):
            return (
                paywall_html,
                f"AHA account signed in, but membership status is '{member_status or 'Inactive'}' (Active membership required for member-only recipes).",
            )

        # Step 6: Establish the exact session cookies set by AHA's login-form.module.js
        profile_id = str(prof.get("[Profile ID]") or user_id)
        first_name = str(prof.get("[Name | First]") or "")
        member_type = str(prof.get("[Member Type]") or "")
        for cname, cval in (
            ("userid", user_id),
            ("uimis", profile_id),
            ("fontid", profile_id),
            ("firstname", first_name),
            ("customerType", member_type),
            ("authCheck", "true"),
            ("subscription", member_type),
            ("aha_member", "true"),
        ):
            client.cookies.set(cname, cval, domain="homebrewersassociation.org", path="/")

    # Step 7: Fetch unlocked recipe page
    if urlparse(str(callback_resp.url)).path.rstrip("/") == urlparse(safe_url).path.rstrip("/"):
        if 'class="ingredients"' in callback_resp.text or "class='ingredients'" in callback_resp.text:
            return callback_resp.text, None

    recipe_resp = await client.get(safe_url)
    recipe_resp.raise_for_status()
    return recipe_resp.text, None


async def _try_embedded_beerxml(client: httpx.AsyncClient, html: str, safe_url: str) -> AhaParseResult | None:
    soup = BeautifulSoup(html, "html.parser")
    for a in soup.find_all("a", href=True):
        href = str(a["href"])
        if ".xml" in href.lower() and ("beer" in href.lower() or "recipe" in href.lower()):
            xml_url = urljoin(safe_url, href)
            if urlparse(xml_url).hostname and urlparse(xml_url).hostname.lower() in ALLOWED_AHA_HOSTS:
                try:
                    xml_resp = await client.get(xml_url)
                    if xml_resp.status_code == 200 and "<RECIPE>" in xml_resp.text.upper():
                        parsed = parse_beerxml_recipes(xml_resp.text)
                        if parsed:
                            rec = parsed[0]
                            rec.source_type = "aha"
                            rec.source_url = safe_url
                            rec.source_external_id = safe_url
                            return AhaParseResult(recipe=rec, warnings=[])
                except Exception:
                    pass
    return None


async def fetch_aha_recipe_url_detailed(
    url: str,
    aha_username: str | None = None,
    aha_password: str | None = None,
    transport: httpx.AsyncBaseTransport | None = None,
) -> AhaParseResult:
    """Fetch an AHA recipe URL (SSRF-guarded), logging in via MemberClicks ONLY if member-gated."""
    safe_url = validate_aha_url(url)
    client_kwargs: dict[str, Any] = {
        "timeout": 20.0,
        "follow_redirects": True,
        "headers": BROWSER_HEADERS,
    }
    if transport is not None:
        client_kwargs["transport"] = transport

    async with httpx.AsyncClient(**client_kwargs) as client:
        resp = await client.get(safe_url)
        resp.raise_for_status()
        html = resp.text

        xml_result = await _try_embedded_beerxml(client, html, safe_url)
        if xml_result is not None:
            return xml_result

        parsed = parse_aha_html_detailed(html, source_url=safe_url)
        if not parsed.paywall_detected:
            return parsed

        # Member-only recipe: log in only if the user configured AHA credentials in Settings
        user = (aha_username or "").strip()
        pw = aha_password or ""
        if not user or not pw:
            parsed.warnings = [
                "This AHA recipe is limited to AHA members. Save your AHA username and password in Settings to sign in automatically, or copy/paste the recipe text/HTML below."
            ]
            return parsed

        member_html, login_warn = await _login_aha_memberclicks(
            client=client,
            safe_url=safe_url,
            paywall_html=html,
            username=user,
            password=pw,
        )
        if login_warn:
            parsed.warnings = [login_warn]
            return parsed

        xml_result = await _try_embedded_beerxml(client, member_html, safe_url)
        if xml_result is not None:
            return xml_result

        unlocked = parse_aha_html_detailed(member_html, source_url=safe_url)
        if unlocked.paywall_detected:
            unlocked.warnings = [
                "Signed in to AHA, but this recipe is still restricted to active AHA members. Verify your AHA membership status or paste the recipe text/HTML below."
            ]
        return unlocked


# ---------------------------------------------------------------------------
# Backward-Compatible Wrappers
# ---------------------------------------------------------------------------

def parse_aha_text(
    text: str,
    source_url: str = "",
    default_name: str = "AHA Recipe",
) -> tuple[LibraryRecipeIn, list[str]]:
    res = parse_aha_text_detailed(text, source_url=source_url, default_name=default_name)
    return res.recipe, res.warnings


def parse_aha_html(html: str, source_url: str = "") -> tuple[LibraryRecipeIn, list[str]]:
    res = parse_aha_html_detailed(html, source_url=source_url)
    return res.recipe, res.warnings


async def fetch_aha_recipe_url(
    url: str,
    aha_username: str | None = None,
    aha_password: str | None = None,
) -> tuple[LibraryRecipeIn, list[str]]:
    res = await fetch_aha_recipe_url_detailed(url, aha_username=aha_username, aha_password=aha_password)
    return res.recipe, res.warnings
