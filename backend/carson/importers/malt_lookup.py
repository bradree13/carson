from __future__ import annotations

import re

# Standard reference table: (pattern, default_lovibond, potential_sg, fermentable_type)
MALT_REFERENCE: list[tuple[str, float, float, str]] = [
    (r"\bpilsner|\bpils\b", 1.7, 1.037, "base_malt"),
    (r"2[\s-]?row|brewers malt|pale malt", 1.8, 1.037, "base_malt"),
    (r"maris otter|golden promise|pale ale", 3.0, 1.038, "base_malt"),
    (r"vienna", 3.5, 1.036, "base_malt"),
    (r"\bmunich\s*ii|dark munich", 9.0, 1.035, "base_malt"),
    (r"\bmunich\b", 6.0, 1.036, "base_malt"),
    (r"wheat malt|white wheat|red wheat", 2.3, 1.038, "base_malt"),
    (r"flaked oats|oats", 1.0, 1.033, "adjunct"),
    (r"flaked wheat|flaked barley|flaked corn|flaked rice", 1.5, 1.035, "adjunct"),
    (r"carapils|dextrine?|carafoam", 1.5, 1.033, "crystal_caramel"),
    (r"biscuit|victory|abbey|aromatic", 23.0, 1.035, "crystal_caramel"),
    (r"honey malt", 25.0, 1.037, "crystal_caramel"),
    (r"melanoidin", 27.0, 1.037, "crystal_caramel"),
    (r"special b", 140.0, 1.031, "crystal_caramel"),
    (r"caramunich\s*iii", 56.0, 1.033, "crystal_caramel"),
    (r"caramunich\s*ii", 45.0, 1.034, "crystal_caramel"),
    (r"caramunich", 34.0, 1.034, "crystal_caramel"),
    (r"carafa\s*iii|blackprinz|midnight wheat", 525.0, 1.030, "roasted"),
    (r"carafa\s*ii", 412.0, 1.031, "roasted"),
    (r"carafa", 337.0, 1.032, "roasted"),
    (r"pale chocolate", 200.0, 1.032, "roasted"),
    (r"chocolate", 350.0, 1.030, "roasted"),
    (r"black patent|black malt", 500.0, 1.028, "roasted"),
    (r"roast(?:ed)?\s+barley", 300.0, 1.028, "roasted"),
    (r"candi sugar|dextrose|corn sugar|table sugar|sucrose", 1.0, 1.046, "sugar"),
    (r"dark candi|candi syrup", 80.0, 1.032, "sugar"),
    (r"honey\b", 2.0, 1.035, "sugar"),
    (r"lactose", 1.0, 1.041, "sugar"),
    (r"dme|dry malt extract", 4.0, 1.044, "dry_extract"),
    (r"lme|liquid malt extract", 6.0, 1.036, "liquid_extract"),
]


def guess_malt_specs(name: str) -> tuple[float, float, str]:
    """Return (lovibond, potential_sg, fermentable_type) from a malt name."""
    low = name.lower()

    # Check explicit Lovibond in name first, e.g. 'Caramel 120L', 'Crystal 40°L', '20L crystal malt', 'Cara 45'
    m_lov = re.search(r"(?:caramel|crystal|cara)[^0-9]*?(\d{1,3})\s*°?\s*l?\b", low)
    if not m_lov:
        m_lov = re.search(r"\b(\d{1,3})\s*°?\s*l\b[^a-z]*(?:caramel|crystal|cara)\b", low)
    if m_lov:
        lov = float(m_lov.group(1))
        return (lov, 1.034, "crystal_caramel")

    m_explicit = re.search(r"\b(\d{1,3}(?:\.\d+)?)\s*°\s*l\b|\b(\d{1,3})\s*l\b", low)
    explicit_lov: float | None = None
    if m_explicit:
        val = float(m_explicit.group(1) or m_explicit.group(2))
        if 0.5 <= val <= 650:
            explicit_lov = val

    for pattern, lov, ppg, ftype in MALT_REFERENCE:
        if re.search(pattern, low):
            final_lov = explicit_lov if explicit_lov is not None else lov
            final_type = "crystal_caramel" if (ftype == "base_malt" and explicit_lov is not None and explicit_lov >= 15.0) else ftype
            return (final_lov, ppg, final_type)

    if explicit_lov is not None and explicit_lov >= 15.0:
        return (explicit_lov, 1.034, "crystal_caramel")
    return (explicit_lov if explicit_lov is not None else 2.5, 1.036, "base_malt")
_NON_FERMENTABLE_TITLE_RE = re.compile(
    r"\b(yeast|hops?|pellets?|beer\s+kit|brewing\s+kit|recipe\s+kit|extract\s+kit|all[-\s]grain\s+kit|brewzilla|kettle|fermenter|keg|carboy|chiller|hydrometer)\b",
    re.I,
)


def _avg_lovibond_match(lo_s: str, hi_s: str | None) -> float | None:
    lo = float(lo_s)
    hi = float(hi_s) if hi_s else lo
    val = (lo + hi) / 2.0
    if 0.5 <= val <= 650.0:
        return round(val, 2)
    return None


def extract_lovibond_from_text(title: str, text: str = "") -> float | None:
    """Extract a fermentable's Lovibond rating (°L) from description text or title.

    Returns None for non-fermentable titles or unrecognized items instead of
    falling back to an arbitrary default.
    """
    clean_title = re.sub(r"\s+", " ", title or "").strip()
    clean_text = re.sub(r"\s+", " ", text or "").strip()
    if not clean_title and not clean_text:
        return None
    if clean_title and _NON_FERMENTABLE_TITLE_RE.search(clean_title):
        return None

    # 1. Explicit °L or Lovibond label in description text, then title
    for blob in (clean_text, clean_title):
        if not blob:
            continue
        m_deg = re.search(
            r"(\d+(?:\.\d+)?)\s*(?:[-–/]\s*(\d+(?:\.\d+)?))?\s*°\s*L\b",
            blob,
            re.I,
        )
        if m_deg:
            val = _avg_lovibond_match(m_deg.group(1), m_deg.group(2))
            if val is not None:
                return val

        m_label = re.search(
            r"\blovibond\s*[:\-]?\s*(\d+(?:\.\d+)?)(?:\s*(?:[-–/]|to)\s*(\d+(?:\.\d+)?))?",
            blob,
            re.I,
        )
        if m_label:
            val = _avg_lovibond_match(m_label.group(1), m_label.group(2))
            if val is not None:
                return val

    # 2. Explicit uppercase 'L' rating (e.g. '1.9 L', '60L', '50/60L') in description text, then title
    for blob in (clean_text, clean_title):
        if not blob:
            continue
        m_plain = re.search(
            r"\b(\d+(?:\.\d+)?)\s*(?:[-–/]\s*(\d+(?:\.\d+)?))?\s*L\b",
            blob,
        )
        if m_plain:
            val = _avg_lovibond_match(m_plain.group(1), m_plain.group(2))
            if val is not None:
                return val

    # 3. Caramel / Crystal / Cara N pattern in title
    low_title = clean_title.lower()
    m_cara = re.search(
        r"(?:caramel|crystal|cara)[^0-9]*?(\d{1,3})(?:\s*[-–/]\s*(\d{1,3}))?\s*°?\s*l?\b",
        low_title,
    )
    if m_cara:
        val = _avg_lovibond_match(m_cara.group(1), m_cara.group(2))
        if val is not None:
            return val

    # 4. Standard malt reference table match on title
    for pattern, lov, _ppg, _ftype in MALT_REFERENCE:
        if re.search(pattern, low_title):
            return lov

    return None
