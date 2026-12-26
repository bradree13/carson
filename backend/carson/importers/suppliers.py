from __future__ import annotations

import html as html_lib
import json
import re
from typing import Any, Sequence
from urllib.parse import urljoin, urlparse, urlunparse

import httpx
from bs4 import BeautifulSoup

from carson.engine.units import f_to_c, lb_to_g, oz_to_g
from carson.importers.malt_lookup import guess_malt_specs
from carson.schemas import ProductVariant, SupplierProductPreview

USER_AGENT = "CarsonBreweryManager/0.1 (+https://github.com/bradree13/carson)"


class VendorRateLimitedError(RuntimeError):
    """Raised when a vendor website returns HTTP 429 or blocks automated scraping."""

    def __init__(self, supplier_name: str, url: str, retry_after: str | None = None):
        self.supplier_name = supplier_name
        self.url = url
        self.retry_after = retry_after
        retry_hint = f", Retry-After: {retry_after}s" if retry_after else ""
        super().__init__(
            f"{supplier_name} rate-limited or blocked automated fetching (HTTP 429{retry_hint}). "
            "Use Manual Entry to add this link and enter its details directly."
        )

DEFAULT_APPROVED_VENDORS: list[dict[str, Any]] = [
    {
        "id": None,
        "name": "MoreBeer",
        "priority_rank": 1,
        "website_url": "https://morebeer.com",
        "search_url_template": "https://morebeer.com/search?q={query}",
        "platform_type": "shopify",
    },
    {
        "id": None,
        "name": "Williams Brewing",
        "priority_rank": 2,
        "website_url": "https://www.williamsbrewing.com",
        "search_url_template": "https://www.williamsbrewing.com/Search?Keywords={query}",
        "platform_type": "custom",
    },
    {
        "id": None,
        "name": "Great Fermentations",
        "priority_rank": 3,
        "website_url": "https://www.greatfermentations.com",
        "search_url_template": "https://www.greatfermentations.com/shop?search={query}",
        "platform_type": "odoo",
    },
]


def canonicalize_product_url(url: str) -> str:
    """Strip storefront tracking/search query parameters like ?_pos=1&_psq=..."""
    raw = url.strip()
    if raw and not re.match(r"^https?://", raw, re.I):
        raw = f"https://{raw}"
    parsed = urlparse(raw)
    scheme = parsed.scheme or "https"
    netloc = parsed.netloc
    path = parsed.path.rstrip("/")
    return urlunparse((scheme, netloc, path, "", "", ""))


def extract_root_domain(url: str) -> str:
    raw = url.strip()
    if raw and not re.match(r"^https?://", raw, re.I):
        raw = f"https://{raw}"
    host = urlparse(raw).netloc.lower()
    if host.startswith("www."):
        host = host[4:]
    return host


def match_approved_vendor(
    url: str,
    approved_vendors: Sequence[dict[str, Any]] | None = None,
) -> dict[str, Any] | None:
    """Return the matching approved vendor dict for a URL, or None if not approved."""
    vendors = approved_vendors if approved_vendors is not None else DEFAULT_APPROVED_VENDORS
    host = extract_root_domain(url)
    if not host:
        return None
    for v in vendors:
        v_domain = extract_root_domain(str(v.get("website_url") or ""))
        if not v_domain:
            continue
        if host == v_domain or host.endswith(f".{v_domain}"):
            return dict(v)
    return None


def is_allowed_vendor_url(
    url: str,
    approved_vendors: Sequence[dict[str, Any]] | None = None,
) -> bool:
    return match_approved_vendor(url, approved_vendors) is not None


def validate_allowed_vendor_url(
    url: str,
    approved_vendors: Sequence[dict[str, Any]] | None = None,
) -> tuple[str, dict[str, Any]]:
    """
    Validate that the URL belongs to one of the user's approved vendors.
    Returns (canonical_url, matched_vendor_dict).
    """
    vendors = list(approved_vendors) if approved_vendors is not None else list(DEFAULT_APPROVED_VENDORS)
    canonical = canonicalize_product_url(url)
    matched = match_approved_vendor(canonical, vendors)
    if not canonical or not matched:
        names = ", ".join(
            f"{v['name']} ({extract_root_domain(str(v.get('website_url') or ''))})"
            for v in vendors
        )
        raise ValueError(
            f"URL is not from an approved vendor. Approved vendors: {names or 'None configured'}. "
            "You can add approved vendors in Equipment & Vendors."
        )
    return canonical, matched


def detect_supplier_name(
    url: str,
    approved_vendors: Sequence[dict[str, Any]] | None = None,
) -> str:
    matched = match_approved_vendor(url, approved_vendors)
    if matched:
        return str(matched["name"])
    return extract_root_domain(url) or "Custom Vendor"


def _parse_variant_weight_g(title: str) -> float | None:
    low = title.lower()
    m = re.search(r"(\d+(?:\.\d+)?)\s*(lb|lbs|pound|pounds)\.?\b", low)
    if m:
        return round(lb_to_g(float(m.group(1))), 2)
    m = re.search(r"(\d+(?:\.\d+)?)\s*(oz|ounce|ounces)\.?\b", low)
    if m:
        return round(oz_to_g(float(m.group(1))), 2)
    m = re.search(r"(\d+(?:\.\d+)?)\s*(kg|kilogram)\.?\b", low)
    if m:
        return round(float(m.group(1)) * 1000.0, 2)
    m = re.search(r"(\d+(?:\.\d+)?)\s*(g|gram|grams)\b", low)
    if m:
        return round(float(m.group(1)), 2)
    return None


def _classify_category(title: str, product_type: str, text: str) -> tuple[str, str]:
    blob = f"{title} {product_type}".lower()
    if any(k in blob for k in ["yeast", "safale", "saflager", "safbrew", "lallemand", "white labs", "wyeast", "omega"]):
        return ("yeast", "count")
    if any(k in blob for k in ["hop", "hops", "pellet", "cryo", "lupomax"]):
        return ("hop", "mass_g")
    if any(k in blob for k in ["malt", "grain", "barley", "wheat", "oats", "rye", "extract", "dme", "lme", "candi", "sugar", "lactose"]):
        return ("fermentable", "mass_g")
    low_text = text.lower()
    if "alpha acids:" in low_text or "cohumulone" in low_text:
        return ("hop", "mass_g")
    if "attenuation:" in low_text and "fermentation temp" in low_text:
        return ("yeast", "count")
    if re.search(r"\d+(?:\.\d+)?\s*°\s*l\b", low_text):
        return ("fermentable", "mass_g")
    return ("misc", "mass_g")


def _extract_common_specs_from_text(
    text: str,
    title: str,
    category: str,
    brand: str,
) -> dict[str, Any]:
    out: dict[str, Any] = {}
    clean_text = re.sub(r"\s+", " ", text).strip()
    out["flavor_notes"] = clean_text[:600]

    if category == "fermentable":
        guessed_lov, guessed_ppg, guessed_ftype = guess_malt_specs(title)
        m_lov = re.search(r"(\d+(?:\.\d+)?)\s*(?:[-–]\s*(\d+(?:\.\d+)?))?\s*°?\s*L\b", clean_text)
        if m_lov:
            lo = float(m_lov.group(1))
            hi = float(m_lov.group(2)) if m_lov.group(2) else lo
            out["color_lovibond"] = round((lo + hi) / 2.0, 2)
        else:
            out["color_lovibond"] = guessed_lov
        out["potential_sg"] = guessed_ppg
        out["fermentable_type"] = guessed_ftype
        out["maltster"] = brand or None
        out["milled_state"] = "unmilled"

    elif category == "hop":
        low = f"{title} {clean_text}".lower()
        if "cryo" in low:
            out["hop_form"] = "cryo"
        elif "whole" in low or "leaf" in low:
            out["hop_form"] = "whole"
        else:
            out["hop_form"] = "pellet"

        m_aa = re.search(r"alpha\s+acids?\s*[:\-]?\s*(\d+(?:\.\d+)?)\s*(?:[-–to]+\s*(\d+(?:\.\d+)?))?\s*%", clean_text, re.I)
        if m_aa:
            lo = float(m_aa.group(1))
            hi = float(m_aa.group(2)) if m_aa.group(2) else lo
            out["alpha_acid_min_pct"] = lo
            out["alpha_acid_max_pct"] = hi
            out["alpha_acid_pct"] = round((lo + hi) / 2.0, 2)

        m_ba = re.search(r"beta\s+acids?\s*[:\-]?\s*(\d+(?:\.\d+)?)\s*(?:[-–to]+\s*(\d+(?:\.\d+)?))?\s*%", clean_text, re.I)
        if m_ba:
            out["beta_acid_min_pct"] = float(m_ba.group(1))
            out["beta_acid_max_pct"] = float(m_ba.group(2) or m_ba.group(1))

        m_abr = re.search(r"alpha[\s-]+beta\s+ratio\s*[:\-]?\s*([0-9.]+\s*[-–]\s*[0-9.]+|[0-9.]+)", clean_text, re.I)
        if m_abr:
            out["alpha_beta_ratio"] = m_abr.group(1).strip()

        m_co = re.search(r"cohumulone[^:]*:\s*([0-9.]+\s*(?:[-–]\s*[0-9.]+)?\s*%?)", clean_text, re.I)
        if m_co:
            out["cohumulone_pct_range"] = m_co.group(1).strip()

        m_oil = re.search(r"total\s+oils?[^:]*:\s*([0-9.]+\s*(?:[-–]\s*[0-9.]+)?)", clean_text, re.I)
        if m_oil:
            out["total_oils_ml_100g"] = m_oil.group(1).strip()

        m_sim = re.search(r"similar\s+hop\s+variet(?:y|ies)\s*[:\-]\s*([^\n.;]+)", clean_text, re.I)
        if m_sim:
            raw_sim = m_sim.group(1).strip()
            out["similar_varieties"] = [s.strip() for s in re.split(r",|/", raw_sim) if s.strip()]

    elif category == "yeast":
        low = f"{title} {clean_text}".lower()
        out["yeast_form"] = "liquid" if "liquid" in low else "dry"
        out["yeast_lab"] = brand or None

        m_code = re.search(r"\b([A-Z]{1,4}[-\s]?\d{2,4}(?:/\d{2})?)\b", title)
        if m_code:
            out["yeast_code"] = m_code.group(1).replace(" ", "")

        m_att = re.search(r"attenuation\s*[:\-]?\s*(\d+(?:\.\d+)?)\s*(?:[-–to]+\s*(\d+(?:\.\d+)?))?\s*%", clean_text, re.I)
        if m_att:
            lo = float(m_att.group(1))
            hi = float(m_att.group(2)) if m_att.group(2) else lo
            out["attenuation_min_pct"] = lo
            out["attenuation_max_pct"] = hi
            out["attenuation_pct"] = round((lo + hi) / 2.0, 1)

        m_sed = re.search(r"(?:sedimentation(?:\s+time)?|flocculation)\s*[:\-]?\s*(very\s+high|high|medium[\s-]+high|medium[\s-]+low|medium|low)", clean_text, re.I)
        if m_sed:
            val = m_sed.group(1).lower().replace("-", " ")
            out["sedimentation"] = "very_high" if "very" in val else ("high" if "high" in val else ("low" if "low" in val else "medium"))

        m_abv = re.search(r"alcohol\s+tolerance\s*[:\-]?\s*(\d+(?:\.\d+)?)\s*(?:[-–to]+\s*(\d+(?:\.\d+)?))?\s*%", clean_text, re.I)
        if m_abv:
            out["alcohol_tolerance_min_abv"] = float(m_abv.group(1))
            out["alcohol_tolerance_max_abv"] = float(m_abv.group(2) or m_abv.group(1))

        m_temp_f = re.search(r"(?:optimum\s+)?fermentation\s+temp(?:erature)?\s*[:\-]?\s*(\d+(?:\.\d+)?)\s*[-–to]+\s*(\d+(?:\.\d+)?)\s*°?\s*F", clean_text, re.I)
        if m_temp_f:
            out["ferm_temp_min_c"] = round(f_to_c(float(m_temp_f.group(1))), 2)
            out["ferm_temp_max_c"] = round(f_to_c(float(m_temp_f.group(2))), 2)
        else:
            m_temp_c = re.search(r"(?:optimum\s+)?fermentation\s+temp(?:erature)?\s*[:\-]?\s*(\d+(?:\.\d+)?)\s*[-–to]+\s*(\d+(?:\.\d+)?)\s*°?\s*C", clean_text, re.I)
            if m_temp_c:
                out["ferm_temp_min_c"] = float(m_temp_c.group(1))
                out["ferm_temp_max_c"] = float(m_temp_c.group(2))

        m_rehyd = re.search(r"(Sprinkle the yeast[^*]+)", clean_text, re.I)
        if m_rehyd:
            out["rehydration_notes"] = m_rehyd.group(1).strip()[:400]

    return out


def parse_shopify_product_json(
    canonical_url: str,
    product_json: dict[str, Any],
    supplier_name: str = "MoreBeer",
    vendor_id: str | None = None,
    datasheet_url: str = "",
) -> SupplierProductPreview:
    p = product_json.get("product") or product_json
    title = (p.get("title") or "").strip()
    brand = (p.get("vendor") or "").strip()
    product_type = (p.get("product_type") or "").strip()
    body_html = p.get("body_html") or ""
    body_text = BeautifulSoup(body_html, "html.parser").get_text(" ", strip=True)

    category, unit_kind = _classify_category(title, product_type, body_text)
    specs = _extract_common_specs_from_text(body_text, title, category, brand)

    variants: list[ProductVariant] = []
    first_sku = ""
    first_price: float | None = None
    pack_weight_g: float | None = None

    for v in p.get("variants") or []:
        v_title = (v.get("title") or "").strip()
        v_sku = (v.get("sku") or "").strip()
        v_price = float(v["price"]) if v.get("price") is not None else None
        if not first_sku and v_sku:
            first_sku = v_sku
        if first_price is None and v_price is not None:
            first_price = v_price

        weight_g = _parse_variant_weight_g(v_title)
        if category == "yeast" and pack_weight_g is None and weight_g is not None:
            pack_weight_g = weight_g

        milled: bool | None = None
        if "unmilled" in v_title.lower():
            milled = False
        elif "milled" in v_title.lower():
            milled = True

        variants.append(
            ProductVariant(
                title=v_title,
                sku=v_sku,
                price_usd=v_price,
                quantity_canonical=weight_g,
                milled=milled,
            )
        )

    if category == "yeast" and pack_weight_g is not None:
        specs["pack_weight_g"] = pack_weight_g

    return SupplierProductPreview(
        canonical_url=canonical_url,
        supplier_name=supplier_name,
        vendor_id=vendor_id,
        name=title,
        category=category,  # type: ignore[arg-type]
        unit_kind=unit_kind,  # type: ignore[arg-type]
        manufacturer_brand=brand,
        supplier_sku=first_sku,
        unit_price_usd=first_price,
        pack_variants=variants,
        datasheet_url=datasheet_url,
        **specs,
    )


# Backwards-compatible alias for existing tests
parse_morebeer_shopify_json = parse_shopify_product_json


def parse_generic_product_html(
    canonical_url: str,
    html: str,
    supplier_name: str | None = None,
    vendor_id: str | None = None,
) -> SupplierProductPreview:
    soup = BeautifulSoup(html, "html.parser")
    resolved_supplier = supplier_name or detect_supplier_name(canonical_url)

    title = ""
    brand = ""
    sku = ""
    price: float | None = None
    description = ""
    warnings: list[str] = []

    for script in soup.find_all("script", type="application/ld+json"):
        try:
            payload = json.loads(script.string or "")
        except Exception:
            continue
        candidates = payload if isinstance(payload, list) else [payload]
        for item in candidates:
            if not isinstance(item, dict):
                continue
            if item.get("@type") == "Product":
                title = title or html_lib.unescape(str(item.get("name") or "")).strip()
                sku = sku or str(item.get("sku") or "").strip()
                description = description or str(item.get("description") or "").strip()
                b = item.get("brand")
                if isinstance(b, dict):
                    brand = brand or str(b.get("name") or "").strip()
                elif isinstance(b, str):
                    brand = brand or b.strip()
                offers = item.get("offers")
                if isinstance(offers, list) and offers:
                    offers = offers[0]
                if isinstance(offers, dict) and offers.get("price") is not None:
                    try:
                        price = float(offers["price"])
                    except ValueError:
                        pass

    if not title:
        h1 = soup.find("h1")
        title = html_lib.unescape(h1.get_text(" ", strip=True) if h1 else (soup.title.string.strip() if soup.title and soup.title.string else "Imported Ingredient"))

    main_text = soup.get_text(" ", strip=True)
    spec_source = description if len(description) > 60 else main_text[:4000]
    category, unit_kind = _classify_category(title, "", spec_source)
    specs = _extract_common_specs_from_text(spec_source, title, category, brand)

    datasheet_url = ""
    for a in soup.find_all("a", href=True):
        href = str(a["href"])
        if ".pdf" in href.lower():
            datasheet_url = urljoin(canonical_url, href)
            break

    if not description:
        warnings.append("Limited structured metadata found; verify extracted specs from the vendor page.")

    return SupplierProductPreview(
        canonical_url=canonical_url,
        supplier_name=resolved_supplier,
        vendor_id=vendor_id,
        name=title,
        category=category,  # type: ignore[arg-type]
        unit_kind=unit_kind,  # type: ignore[arg-type]
        manufacturer_brand=brand,
        supplier_sku=sku,
        unit_price_usd=price,
        datasheet_url=datasheet_url,
        warnings=warnings,
        **specs,
    )


async def fetch_supplier_product(
    url: str,
    approved_vendors: Sequence[dict[str, Any]] | None = None,
    enforce_allowed_vendors: bool = True,
) -> SupplierProductPreview:
    matched_vendor: dict[str, Any] | None = None
    if enforce_allowed_vendors:
        canonical_url, matched_vendor = validate_allowed_vendor_url(url, approved_vendors)
    else:
        canonical_url = canonicalize_product_url(url)
        matched_vendor = match_approved_vendor(canonical_url, approved_vendors)

    supplier_name = str(matched_vendor["name"]) if matched_vendor else detect_supplier_name(canonical_url, approved_vendors)
    vendor_id = matched_vendor.get("id") if matched_vendor else None
    platform_type = str(matched_vendor.get("platform_type") or "custom").lower() if matched_vendor else "custom"

    async with httpx.AsyncClient(
        timeout=12.0,
        follow_redirects=True,
        headers={"User-Agent": USER_AGENT},
    ) as client:
        # Use Shopify JSON endpoint for any approved Shopify vendor (MoreBeer, Northern Brewer, Yakima Valley Hops, etc.)
        if (platform_type == "shopify" or "/products/" in canonical_url) and "/products/" in canonical_url:
            try:
                json_resp = await client.get(f"{canonical_url}.json")
                if json_resp.status_code == 429:
                    raise VendorRateLimitedError(
                        supplier_name,
                        canonical_url,
                        json_resp.headers.get("retry-after"),
                    )
                if json_resp.status_code == 200:
                    payload = json_resp.json()
                    if "product" in payload:
                        body_html = str((payload.get("product") or {}).get("body_html") or "")
                        m_pdf = re.search(r'https?://[^\s"\'<>]+\.pdf[^\s"\'<>]*', body_html, re.I)
                        datasheet_url = m_pdf.group(0) if m_pdf else ""
                        return parse_shopify_product_json(
                            canonical_url,
                            payload,
                            supplier_name=supplier_name,
                            vendor_id=vendor_id,
                            datasheet_url=datasheet_url,
                        )
            except VendorRateLimitedError:
                raise
            except Exception:
                pass

        resp = await client.get(canonical_url)
        if resp.status_code == 429:
            raise VendorRateLimitedError(
                supplier_name,
                canonical_url,
                resp.headers.get("retry-after"),
            )
        resp.raise_for_status()
        return parse_generic_product_html(
            canonical_url,
            resp.text,
            supplier_name=supplier_name,
            vendor_id=vendor_id,
        )
