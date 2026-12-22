from __future__ import annotations

import asyncio
from typing import Any, Sequence
from urllib.parse import quote_plus, urljoin

import httpx
from bs4 import BeautifulSoup
from pydantic import BaseModel

from carson.importers.malt_lookup import extract_lovibond_from_text
from carson.importers.suppliers import (
    DEFAULT_APPROVED_VENDORS,
    USER_AGENT,
    canonicalize_product_url,
)


class VendorSearchHit(BaseModel):
    vendor_id: str | None = None
    vendor_name: str
    priority_rank: int
    title: str
    url: str
    price_usd: float | None = None
    color_lovibond: float | None = None


async def _search_shopify_vendor(
    client: httpx.AsyncClient,
    vendor: dict[str, Any],
    query: str,
    limit: int = 3,
    category: str | None = None,
) -> list[VendorSearchHit]:
    base = str(vendor.get("website_url") or "").rstrip("/")
    if not base:
        return []
    url = f"{base}/search/suggest.json?q={quote_plus(query)}&resources[type]=product&resources[limit]={limit}"
    try:
        resp = await client.get(url)
        if resp.status_code != 200:
            return []
        data = resp.json()
        products = data.get("resources", {}).get("results", {}).get("products", [])
        hits: list[VendorSearchHit] = []
        for p in products[:limit]:
            raw_url = p.get("url") or ""
            if not raw_url:
                continue
            full_url = canonicalize_product_url(urljoin(f"{base}/", raw_url))
            price = None
            try:
                if p.get("price") is not None:
                    price = float(p["price"])
            except (ValueError, TypeError):
                pass
            title = str(p.get("title") or "").strip()
            color_lov = None
            if category == "fermentable":
                raw_body = str(p.get("body") or "")
                body_text = BeautifulSoup(raw_body, "html.parser").get_text(" ", strip=True) if raw_body else ""
                color_lov = extract_lovibond_from_text(title, body_text)
            hits.append(
                VendorSearchHit(
                    vendor_id=vendor.get("id"),
                    vendor_name=str(vendor["name"]),
                    priority_rank=int(vendor.get("priority_rank") or 99),
                    title=title,
                    url=full_url,
                    price_usd=price,
                    color_lovibond=color_lov,
                )
            )
        return hits
    except Exception:
        return []


async def _search_odoo_vendor(
    client: httpx.AsyncClient,
    vendor: dict[str, Any],
    query: str,
    limit: int = 3,
    category: str | None = None,
) -> list[VendorSearchHit]:
    base = str(vendor.get("website_url") or "").rstrip("/")
    tmpl = str(vendor.get("search_url_template") or f"{base}/shop?search={{query}}")
    url = tmpl.replace("{query}", quote_plus(query))
    try:
        resp = await client.get(url)
        if resp.status_code != 200:
            return []
        soup = BeautifulSoup(resp.text, "html.parser")
        hits: list[VendorSearchHit] = []
        seen: set[str] = set()
        for a in soup.select("a[itemprop='name'], .oe_product_cart a[href*='/shop/']"):
            href = (a.get("href") or "").strip()
            title = a.get_text(" ", strip=True)
            if not href or not title or "/category/" in href or "/cart" in href or "/wishlist" in href:
                continue
            full_url = canonicalize_product_url(urljoin(f"{base}/", href))
            if full_url in seen:
                continue
            seen.add(full_url)
            color_lov = None
            if category == "fermentable":
                card = a.find_parent("form") or a.find_parent("div")
                card_text = card.get_text(" ", strip=True) if card else ""
                color_lov = extract_lovibond_from_text(title, card_text)
            hits.append(
                VendorSearchHit(
                    vendor_id=vendor.get("id"),
                    vendor_name=str(vendor["name"]),
                    priority_rank=int(vendor.get("priority_rank") or 99),
                    title=title,
                    url=full_url,
                    color_lovibond=color_lov,
                )
            )
            if len(hits) >= limit:
                break
        return hits
    except Exception:
        return []


async def _search_custom_vendor(
    client: httpx.AsyncClient,
    vendor: dict[str, Any],
    query: str,
    limit: int = 3,
    category: str | None = None,
) -> list[VendorSearchHit]:
    base = str(vendor.get("website_url") or "").rstrip("/")
    tmpl = str(vendor.get("search_url_template") or "")
    if not tmpl or "{query}" not in tmpl:
        # Try Shopify predictive search optimistically before giving up
        shopify_hits = await _search_shopify_vendor(client, vendor, query, limit=limit, category=category)
        if shopify_hits:
            return shopify_hits
        if not base:
            return []
        url = f"{base}/search?q={quote_plus(query)}"
    else:
        url = tmpl.replace("{query}", quote_plus(query))

    try:
        resp = await client.get(url)
        if resp.status_code != 200:
            return []
        soup = BeautifulSoup(resp.text, "html.parser")
        hits: list[VendorSearchHit] = []
        seen: set[str] = set()
        selectors = ".product-item h3 a, .product-item a, .product-title a, .product-card a, article h2 a, main h3 a"
        for a in soup.select(selectors):
            href = (a.get("href") or "").strip()
            title = a.get_text(" ", strip=True)
            if (
                not href
                or not title
                or len(title) < 4
                or title.lower() in ("quick view", "more info", "add to cart", "view product")
                or href.startswith("#")
                or href.lower().startswith("javascript:")
            ):
                continue
            full_url = canonicalize_product_url(urljoin(f"{base}/", href))
            if full_url in seen:
                continue
            seen.add(full_url)
            color_lov = extract_lovibond_from_text(title) if category == "fermentable" else None
            hits.append(
                VendorSearchHit(
                    vendor_id=vendor.get("id"),
                    vendor_name=str(vendor["name"]),
                    priority_rank=int(vendor.get("priority_rank") or 99),
                    title=title,
                    url=full_url,
                    color_lovibond=color_lov,
                )
            )
            if len(hits) >= limit:
                break
        return hits
    except Exception:
        return []


async def search_preferred_vendors(
    query: str,
    category: str | None = None,
    limit_per_vendor: int = 3,
    approved_vendors: Sequence[dict[str, Any]] | None = None,
) -> list[VendorSearchHit]:
    """Search all approved vendors concurrently and return results ordered by priority_rank ASC."""
    vendors = sorted(
        list(approved_vendors) if approved_vendors is not None else list(DEFAULT_APPROVED_VENDORS),
        key=lambda v: (int(v.get("priority_rank") or 99), str(v.get("name") or "")),
    )
    if not vendors:
        return []

    search_q = query.strip()
    if category == "hop" and "hop" not in search_q.lower():
        search_q = f"{search_q} hops"
    elif category == "yeast" and "yeast" not in search_q.lower():
        search_q = f"{search_q} yeast"

    async with httpx.AsyncClient(
        timeout=10.0,
        follow_redirects=True,
        headers={"User-Agent": USER_AGENT},
    ) as client:
        async def _search_one(v: dict[str, Any]) -> list[VendorSearchHit]:
            ptype = str(v.get("platform_type") or "custom").lower()
            if ptype == "shopify":
                return await _search_shopify_vendor(client, v, search_q, limit=limit_per_vendor, category=category)
            if ptype == "odoo":
                return await _search_odoo_vendor(client, v, search_q, limit=limit_per_vendor, category=category)
            return await _search_custom_vendor(client, v, search_q, limit=limit_per_vendor, category=category)

        batches = await asyncio.gather(*[_search_one(v) for v in vendors])

    flattened: list[VendorSearchHit] = []
    for batch in batches:
        flattened.extend(batch)
    flattened.sort(key=lambda h: h.priority_rank)
    return flattened
