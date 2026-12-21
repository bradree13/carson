from __future__ import annotations

import asyncio
from urllib.parse import quote_plus, urljoin

import httpx
from bs4 import BeautifulSoup
from pydantic import BaseModel

from carson.importers.suppliers import USER_AGENT, canonicalize_product_url


class VendorSearchHit(BaseModel):
    vendor_name: str
    priority_rank: int
    title: str
    url: str
    price_usd: float | None = None


async def search_morebeer(client: httpx.AsyncClient, query: str, limit: int = 4) -> list[VendorSearchHit]:
    url = f"https://morebeer.com/search/suggest.json?q={quote_plus(query)}&resources[type]=product&resources[limit]={limit}"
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
            full_url = canonicalize_product_url(urljoin("https://morebeer.com", raw_url))
            price = None
            try:
                if p.get("price") is not None:
                    price = float(p["price"])
            except (ValueError, TypeError):
                pass
            hits.append(
                VendorSearchHit(
                    vendor_name="MoreBeer",
                    priority_rank=1,
                    title=str(p.get("title") or "").strip(),
                    url=full_url,
                    price_usd=price,
                )
            )
        return hits
    except Exception:
        return []


async def search_williams_brewing(client: httpx.AsyncClient, query: str, limit: int = 3) -> list[VendorSearchHit]:
    url = f"https://www.williamsbrewing.com/Search?Keywords={quote_plus(query)}"
    try:
        resp = await client.get(url)
        if resp.status_code != 200:
            return []
        soup = BeautifulSoup(resp.text, "html.parser")
        hits: list[VendorSearchHit] = []
        seen: set[str] = set()
        for a in soup.select(".product-item h3 a, .product-item a"):
            href = (a.get("href") or "").strip()
            title = a.get_text(" ", strip=True)
            if not href or not title or title.lower() in ("quick view", "more info") or href.startswith("#"):
                continue
            full_url = canonicalize_product_url(urljoin("https://www.williamsbrewing.com", href))
            if full_url in seen:
                continue
            seen.add(full_url)
            hits.append(
                VendorSearchHit(
                    vendor_name="Williams Brewing",
                    priority_rank=2,
                    title=title,
                    url=full_url,
                )
            )
            if len(hits) >= limit:
                break
        return hits
    except Exception:
        return []


async def search_great_fermentations(client: httpx.AsyncClient, query: str, limit: int = 3) -> list[VendorSearchHit]:
    url = f"https://www.greatfermentations.com/shop?search={quote_plus(query)}"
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
            full_url = canonicalize_product_url(urljoin("https://www.greatfermentations.com", href))
            if full_url in seen:
                continue
            seen.add(full_url)
            hits.append(
                VendorSearchHit(
                    vendor_name="Great Fermentations",
                    priority_rank=3,
                    title=title,
                    url=full_url,
                )
            )
            if len(hits) >= limit:
                break
        return hits
    except Exception:
        return []


async def search_preferred_vendors(query: str, category: str | None = None, limit_per_vendor: int = 3) -> list[VendorSearchHit]:
    """Search MoreBeer, Williams Brewing, and Great Fermentations concurrently in priority order."""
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
        mb, wb, gf = await asyncio.gather(
            search_morebeer(client, search_q, limit=limit_per_vendor),
            search_williams_brewing(client, search_q, limit=limit_per_vendor),
            search_great_fermentations(client, search_q, limit=limit_per_vendor),
        )
    # Ordered strictly by vendor priority: MoreBeer (1), Williams Brewing (2), Great Fermentations (3)
    return mb + wb + gf
