from __future__ import annotations

import re

G_PER_LB = 453.59237
G_PER_OZ = 28.349523125
ML_PER_GAL = 3785.411784
ML_PER_QT = 946.352946
ML_PER_L = 1000.0


def lb_to_g(lb: float) -> float:
    return lb * G_PER_LB


def g_to_lb(g: float) -> float:
    return g / G_PER_LB


def oz_to_g(oz: float) -> float:
    return oz * G_PER_OZ


def g_to_oz(g: float) -> float:
    return g / G_PER_OZ


def kg_to_g(kg: float) -> float:
    return kg * 1000.0


def g_to_kg(g: float) -> float:
    return g / 1000.0


def gal_to_ml(gal: float) -> float:
    return gal * ML_PER_GAL


def ml_to_gal(ml: float) -> float:
    return ml / ML_PER_GAL


def l_to_ml(liters: float) -> float:
    return liters * ML_PER_L


def ml_to_l(ml: float) -> float:
    return ml / ML_PER_L


def f_to_c(temp_f: float) -> float:
    return (temp_f - 32.0) * 5.0 / 9.0


def c_to_f(temp_c: float) -> float:
    return (temp_c * 9.0 / 5.0) + 32.0


def ebc_to_srm(ebc: float) -> float:
    return ebc / 1.97


def srm_to_ebc(srm: float) -> float:
    return srm * 1.97


def srm_to_lovibond(srm: float) -> float:
    if srm <= 0:
        return 0.0
    return max(0.0, (srm + 0.76) / 1.3546)


def lovibond_to_srm(lovibond: float) -> float:
    if lovibond <= 0:
        return 0.0
    return max(0.0, 1.3546 * lovibond - 0.76)


def ebc_to_lovibond(ebc: float) -> float:
    return srm_to_lovibond(ebc_to_srm(ebc))


def normalize_ingredient_name(name: str) -> str:
    """Produce a normalized matching key for ingredient reconciliation."""
    s = name.lower().strip()
    s = re.sub(r"[™®©]", "", s)
    s = re.sub(r"[^a-z0-9]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def yield_pct_to_potential_sg(yield_pct: float) -> float:
    """Convert dry-basis fine grind yield % (e.g. 80%) to potential SG (e.g. 1.0368)."""
    if yield_pct <= 0:
        return 1.036
    return round(1.0 + (0.04621 * (yield_pct / 100.0)), 4)


def potential_sg_to_yield_pct(potential_sg: float) -> float:
    if potential_sg <= 1.0:
        return 78.0
    return round(((potential_sg - 1.0) / 0.04621) * 100.0, 1)


def stock_tolerance(required: float, unit_kind: str | None = None) -> float:
    """Rounding tolerance when comparing inventory stock against recipe requirements.

    Absorbs imperial<->metric rounding drift (e.g. 1 oz stored as 28.35 g vs
    exact 28.349523125 g) without masking genuine shortages.
    """
    if unit_kind == "count":
        return 1e-6
    return max(1e-6, min(0.05, abs(required) * 0.01))


def has_sufficient_stock(available: float, required: float, unit_kind: str | None = None) -> bool:
    if available <= 0:
        return False
    return available + stock_tolerance(required, unit_kind) >= required


def compute_shortage(available: float, required: float, unit_kind: str | None = None) -> float:
    gap = required - max(0.0, available)
    if gap <= stock_tolerance(required, unit_kind):
        return 0.0
    return gap
