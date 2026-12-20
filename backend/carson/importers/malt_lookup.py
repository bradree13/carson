from __future__ import annotations

import re

# Standard reference table: (pattern, default_lovibond, potential_sg, fermentable_type)
MALT_REFERENCE: list[tuple[str, float, float, str]] = [
    (r"pilsner|pils\b", 1.7, 1.037, "base_malt"),
    (r"2[\s-]?row|brewers malt|pale malt", 1.8, 1.037, "base_malt"),
    (r"maris otter|golden promise|pale ale", 3.0, 1.038, "base_malt"),
    (r"vienna", 3.5, 1.036, "base_malt"),
    (r"munich\s*ii|dark munich", 9.0, 1.035, "base_malt"),
    (r"munich", 6.0, 1.036, "base_malt"),
    (r"wheat malt|white wheat|red wheat", 2.3, 1.038, "base_malt"),
    (r"flaked oats|oats", 1.0, 1.033, "adjunct"),
    (r"flaked wheat|flaked barley|flaked corn|flaked rice", 1.5, 1.035, "adjunct"),
    (r"carapils|dextrine|carafoam", 1.5, 1.033, "crystal_caramel"),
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
    (r"roasted barley", 300.0, 1.028, "roasted"),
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

    # Check explicit Lovibond in name first, e.g. 'Caramel 120L', 'Crystal 40°L', 'Cara 45'
    m_lov = re.search(r"(?:caramel|crystal|cara)[^0-9]*?(\d{1,3})\s*°?\s*l?\b", low)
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
            return (explicit_lov if explicit_lov is not None else lov, ppg, ftype)

    return (explicit_lov if explicit_lov is not None else 2.5, 1.036, "base_malt")
