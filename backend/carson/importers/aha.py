from __future__ import annotations

import json
import re
from typing import Any
from urllib.parse import urljoin

import httpx
from bs4 import BeautifulSoup

from carson.engine.units import f_to_c, gal_to_ml, kg_to_g, l_to_ml, lb_to_g, oz_to_g
from carson.importers.brewfather import parse_beerxml_recipes
from carson.importers.malt_lookup import guess_malt_specs
from carson.schemas import (
    BjcpStyle,
    FermentationStep,
    LibraryRecipeIn,
    MashStep,
    RecipeFermentable,
    RecipeHop,
    RecipeMisc,
    RecipeSpec,
    RecipeYeast,
)

USER_AGENT = "CarsonBreweryManager/0.1 (+https://github.com/bradree13/carson)"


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


def _parse_ingredient_line(line: str) -> tuple[str, Any] | None:
    """Heuristically classify and parse a single AHA recipe ingredient line."""
    clean = re.sub(r"\s+", " ", line).strip("•*- \t")
    if not clean or len(clean) < 3:
        return None
    low = clean.lower()

    # Check Yeast line first
    if any(
        k in low
        for k in [
            "yeast", "safale", "saflager", "safbrew", "wyeast", "white labs",
            "wlp", "omega", "imperial yeast", "lallemand", "nottingham", "us-05",
            "s-04", "w-34/70", "34/70", "s-23", "wb-06", "k-97", "t-58",
        ]
    ):
        amt = 1.0
        m_cnt = re.match(r"^(\d+(?:\.\d+)?)\s*(?:pkg|pkgs|pack|packs|packet|packets|vial|vials|sachet|sachets)\b", low)
        if m_cnt:
            amt = float(m_cnt.group(1))
        form = "liquid" if any(w in low for w in ["liquid", "wyeast", "white labs", "wlp", "vial", "smack"]) else "dry"
        return (
            "yeast",
            RecipeYeast(
                name=clean,
                amount_count=amt,
                form=form,
                attenuation_pct=75.0,
            ),
        )

    # Extract leading quantity + unit (e.g., "10 lb.", "1 1/2 oz", "1.5 oz (43 g)", "4.5 kg")
    m_qty = re.match(
        r"^(\d+\s+\d+/\d+|\d+/\d+|\d+(?:\.\d+)?)\s*"
        r"(lb|lbs|pound|pounds|oz|ounce|ounces|kg|kilograms?|g|grams?|tsp|tbsp|pkg|pack|packet|tablet|tablets|whirlfloc|unit|units)\.?\s*"
        r"(?:\([^)]*\)\s*)?(.*)$",
        clean,
        re.I,
    )
    if not m_qty:
        return None

    qty_val = _parse_fraction(m_qty.group(1))
    unit = m_qty.group(2).lower()
    rest = m_qty.group(3).strip(" ,;-")

    # Convert mass
    mass_g: float | None = None
    if unit in ("lb", "lbs", "pound", "pounds"):
        mass_g = round(lb_to_g(qty_val), 2)
    elif unit in ("oz", "ounce", "ounces"):
        mass_g = round(oz_to_g(qty_val), 2)
    elif unit in ("kg", "kilogram", "kilograms"):
        mass_g = round(kg_to_g(qty_val), 2)
    elif unit in ("g", "gram", "grams"):
        mass_g = round(qty_val, 2)

    # Check Hop line: contains AA%, min/boil/dry hop/whirlpool/flameout, or hop keywords
    is_hop = bool(
        re.search(r"a\.?\s*a\.?|alpha|dry\s*hop|whirlpool|hopstand|flameout|\bpellet|\bhops?\b|\(\s*\d+\s*min", low)
        or (unit in ("oz", "ounce", "ounces", "g", "gram", "grams") and re.search(r"\b\d+\s*min\b", low))
    )
    if is_hop and mass_g is not None:
        aa = 5.5
        m_aa = re.search(r"(\d+(?:\.\d+)?)\s*%?\s*(?:a\.?\s*a\.?|alpha)", clean, re.I)
        if m_aa:
            aa = float(m_aa.group(1))
        use = "boil"
        time_min: float | None = 60.0
        dry_hop_day: int | None = None
        if "dry hop" in low or "dry-hop" in low:
            use = "dry_hop"
            time_min = None
            m_day = re.search(r"(\d+)\s*days?", low)
            dry_hop_day = int(m_day.group(1)) if m_day else 5
        elif "whirlpool" in low or "hopstand" in low:
            use = "hopstand"
            m_t = re.search(r"(\d+)\s*min", low)
            time_min = float(m_t.group(1)) if m_t else 20.0
        elif "flameout" in low or "0 min" in low or "knockout" in low:
            use = "flameout"
            time_min = 0.0
        elif "first wort" in low or "fwh" in low:
            use = "first_wort"
            time_min = 60.0
        else:
            m_t = re.search(r"(\d+)\s*min", low)
            time_min = float(m_t.group(1)) if m_t else 60.0

        hop_name = re.sub(r",?\s*\d+(?:\.\d+)?\s*%?\s*a\.?\s*a\.?.*$", "", rest, flags=re.I)
        hop_name = re.sub(r"\([^)]*\)", "", hop_name).strip(" ,;-")
        hop_name = re.sub(r"\b(pellet|pellets|whole|leaf|hops?)\b", "", hop_name, flags=re.I).strip(" ,;-")
        return (
            "hop",
            RecipeHop(
                name=hop_name or rest,
                amount_g=mass_g,
                alpha_acid_pct=aa,
                form="whole" if "whole" in low else ("cryo" if "cryo" in low else "pellet"),
                use=use,
                time_min=time_min,
                dry_hop_day=dry_hop_day,
            ),
        )

    # Check Fermentable line
    is_malt = bool(
        any(
            k in low
            for k in [
                "malt", "2-row", "2 row", "pilsner", "maris otter", "vienna", "munich",
                "crystal", "caramel", "cara", "wheat", "oats", "barley", "rye",
                "chocolate", "roasted", "biscuit", "victory", "special b", "honey",
                "sugar", "dextrose", "lactose", "dme", "lme", "extract", "flaked",
            ]
        )
        or unit in ("lb", "lbs", "pound", "pounds", "kg", "kilogram", "kilograms")
    )
    if is_malt and mass_g is not None:
        lov, ppg, ftype = guess_malt_specs(rest)
        return (
            "fermentable",
            RecipeFermentable(
                name=rest,
                amount_g=mass_g,
                color_lovibond=lov,
                potential_sg=ppg,
                type=ftype,
            ),
        )

    # Otherwise Misc
    return (
        "misc",
        RecipeMisc(
            name=rest or clean,
            amount=mass_g if mass_g is not None else qty_val,
            unit_kind="mass_g" if mass_g is not None else "count",
            unit="g" if mass_g is not None else unit,
            use="boil",
            type="other",
        ),
    )


def parse_aha_text(text: str, source_url: str = "", default_name: str = "AHA Imported Recipe") -> tuple[LibraryRecipeIn, list[str]]:
    """Parse raw AHA recipe text (copied/pasted or extracted from HTML)."""
    warnings: list[str] = []
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]

    name = default_name
    if lines and len(lines[0]) < 120 and not re.match(r"^\d", lines[0]):
        name = lines[0]

    full_text = "\n".join(lines)

    # Batch size
    batch_ml = gal_to_ml(5.0)
    m_gal = re.search(r"(?:batch\s*size|yield|for)\s*[:\-]?\s*(\d+(?:\.\d+)?)\s*(?:us\s*)?gal", full_text, re.I)
    if m_gal:
        batch_ml = round(gal_to_ml(float(m_gal.group(1))), 2)
    else:
        m_l = re.search(r"(?:batch\s*size|yield)\s*[:\-]?\s*(\d+(?:\.\d+)?)\s*l(?:iters?)?\b", full_text, re.I)
        if m_l:
            batch_ml = round(l_to_ml(float(m_l.group(1))), 2)

    # Boil time
    boil_time = 60
    m_boil = re.search(r"boil(?:\s*time)?\s*[:\-]?\s*(\d{2,3})\s*min", full_text, re.I)
    if m_boil:
        boil_time = int(m_boil.group(1))

    # Mash temp
    mash_temp_c = 66.7
    mash_min = 60
    m_mash_f = re.search(r"mash[^.\n]{0,40}?(\d{3}(?:\.\d+)?)\s*°?\s*f", full_text, re.I)
    if m_mash_f:
        mash_temp_c = round(f_to_c(float(m_mash_f.group(1))), 2)
    m_mash_t = re.search(r"mash[^.\n]{0,50}?(\d{2,3})\s*min", full_text, re.I)
    if m_mash_t:
        mash_min = int(m_mash_t.group(1))

    # Fermentation temp & duration
    ferm_temp_c = 20.0
    ferm_days = 14
    m_ferm_f = re.search(r"ferment[^.\n]{0,40}?(\d{2}(?:\.\d+)?)\s*°?\s*f", full_text, re.I)
    if m_ferm_f:
        ferm_temp_c = round(f_to_c(float(m_ferm_f.group(1))), 2)
    m_ferm_d = re.search(r"ferment[^.\n]{0,60}?(\d{1,3})\s*days?", full_text, re.I)
    if m_ferm_d:
        ferm_days = int(m_ferm_d.group(1))
    else:
        m_ferm_w = re.search(r"ferment[^.\n]{0,60}?(\d{1,2})\s*weeks?", full_text, re.I)
        if m_ferm_w:
            ferm_days = int(m_ferm_w.group(1)) * 7

    style_name = ""
    bjcp_style: BjcpStyle | None = None
    m_style = re.search(r"style\s*[:\-]\s*([^\n]+)", full_text, re.I)
    if m_style:
        raw_style = m_style.group(1).strip()[:80]
        m_code = re.search(r"\b(\d{1,2}[A-Z])\b", raw_style)
        bjcp_code = m_code.group(1) if m_code else ""
        style_name = re.sub(r"^\d{1,2}[A-Z]\s*[-:.]?\s*", "", raw_style).strip() or raw_style
        bjcp_style = BjcpStyle(
            code=bjcp_code,
            guide="BJCP" if bjcp_code else "",
            name=style_name,
        )

    ferms: list[RecipeFermentable] = []
    hops: list[RecipeHop] = []
    yeasts: list[RecipeYeast] = []
    miscs: list[RecipeMisc] = []

    for line in lines:
        parsed = _parse_ingredient_line(line)
        if not parsed:
            continue
        kind, obj = parsed
        if kind == "fermentable":
            ferms.append(obj)
        elif kind == "hop":
            hops.append(obj)
        elif kind == "yeast":
            yeasts.append(obj)
        else:
            miscs.append(obj)

    if not ferms:
        warnings.append("No fermentables were auto-detected. Review and add grains in the preview before saving.")
    if not hops:
        warnings.append("No hop additions were auto-detected. Verify hop schedule before saving.")
    if not yeasts:
        warnings.append("No yeast strain was auto-detected. Add yeast before saving.")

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
        efficiency_pct=75.0,
        recipe_spec=RecipeSpec(
            fermentables=ferms,
            hops=hops,
            yeasts=yeasts,
            miscs=miscs,
            mash_steps=[MashStep(name="Saccharification", target_temp_c=mash_temp_c, duration_min=mash_min)],
            fermentation_steps=[FermentationStep(name="Primary", target_temp_c=ferm_temp_c, duration_days=ferm_days)],
            bjcp_style=bjcp_style,
            boil_time_min=boil_time,
        ),
        notes=full_text[:3000],
    )
    return recipe, warnings


def parse_aha_html(html: str, source_url: str = "") -> tuple[LibraryRecipeIn, list[str]]:
    """Parse an AHA recipe HTML page using JSON-LD first, then DOM extraction."""
    soup = BeautifulSoup(html, "html.parser")
    warnings: list[str] = []

    title = ""
    h1 = soup.find("h1")
    if h1:
        title = h1.get_text(" ", strip=True)

    # Strategy A: Schema.org JSON-LD Recipe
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
                instr_text = ""
                if isinstance(instr, list):
                    instr_text = "\n".join(
                        i.get("text", str(i)) if isinstance(i, dict) else str(i) for i in instr
                    )
                elif isinstance(instr, str):
                    instr_text = instr
                combined = "\n".join([r_name] + [str(x) for x in ing_list] + [instr_text])
                recipe, w = parse_aha_text(combined, source_url=source_url, default_name=r_name)
                if node.get("recipeCategory"):
                    cat = node["recipeCategory"]
                    recipe.style_name = str(cat[0] if isinstance(cat, list) else cat)
                return recipe, w

    # Strategy B: Extract main article / ingredient list items
    main = soup.find("main") or soup.find("article") or soup
    extracted_lines: list[str] = []
    if title:
        extracted_lines.append(title)
    for tag in main.find_all(["li", "p", "div"], recursive=True):
        if tag.name == "div" and tag.find(["li", "p", "div"]):
            continue
        txt = tag.get_text(" ", strip=True)
        if txt and 3 <= len(txt) <= 300:
            extracted_lines.append(txt)

    # Deduplicate consecutive lines
    deduped: list[str] = []
    for ln in extracted_lines:
        if not deduped or deduped[-1] != ln:
            deduped.append(ln)

    recipe, w = parse_aha_text("\n".join(deduped), source_url=source_url, default_name=title or "AHA Recipe")
    warnings.extend(w)
    if "member" in html.lower() and "log in" in html.lower() and not recipe.recipe_spec.fermentables:
        warnings.insert(
            0,
            "This AHA recipe appears to be behind the member login gate. Copy/paste the recipe text or upload its BeerXML/HTML file instead.",
        )
    return recipe, warnings


async def fetch_aha_recipe_url(url: str) -> tuple[LibraryRecipeIn, list[str]]:
    async with httpx.AsyncClient(
        timeout=15.0,
        follow_redirects=True,
        headers={"User-Agent": USER_AGENT},
    ) as client:
        resp = await client.get(url.strip())
        resp.raise_for_status()
        html = resp.text

        # If a direct BeerXML link is embedded and accessible, prefer it!
        soup = BeautifulSoup(html, "html.parser")
        for a in soup.find_all("a", href=True):
            href = str(a["href"])
            if ".xml" in href.lower() and ("beer" in href.lower() or "recipe" in href.lower()):
                try:
                    xml_resp = await client.get(urljoin(url, href))
                    if xml_resp.status_code == 200 and "<RECIPE>" in xml_resp.text.upper():
                        parsed = parse_beerxml_recipes(xml_resp.text)
                        if parsed:
                            rec = parsed[0]
                            rec.source_type = "aha"
                            rec.source_url = url.strip()
                            rec.source_external_id = url.strip()
                            return rec, []
                except Exception:
                    pass

        return parse_aha_html(html, source_url=url.strip())
