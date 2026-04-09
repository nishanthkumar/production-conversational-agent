"""LangGraph tools for the perfume finder agent."""

import json
import logging
import re
from typing import Optional
from urllib.parse import quote_plus

import requests
from bs4 import BeautifulSoup
from langchain_core.tools import tool

logger = logging.getLogger(__name__)

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
}


@tool
def search_catalogue(
    query: Optional[str] = None,
    brand: Optional[str] = None,
    note: Optional[str] = None,
    gender: Optional[str] = None,
) -> str:
    """Search The Perfume Shop's internal catalogue of top perfumes.

    Args:
        query: Free-text search across brand, range, and product name.
        brand: Filter by brand name (e.g. 'DIOR', 'CHANEL').
        note: Filter by fragrance note (e.g. 'vanilla', 'bergamot', 'rose').
        gender: Filter by gender ('male', 'female', 'unisex').

    Returns:
        JSON list of matching perfumes with their notes and details.
    """
    from flask import current_app
    from ..models import db, Perfume

    with current_app.app_context():
        q = Perfume.query
        if query:
            q = q.filter(
                db.or_(
                    Perfume.brand.ilike(f"%{query}%"),
                    Perfume.range_name.ilike(f"%{query}%"),
                    Perfume.product.ilike(f"%{query}%"),
                )
            )
        if brand:
            q = q.filter(Perfume.brand.ilike(f"%{brand}%"))
        if note:
            q = q.filter(
                db.or_(
                    Perfume.top_notes.ilike(f"%{note}%"),
                    Perfume.mid_notes.ilike(f"%{note}%"),
                    Perfume.base_notes.ilike(f"%{note}%"),
                )
            )
        if gender:
            q = q.filter(Perfume.gender.ilike(f"%{gender}%"))

        results = q.limit(10).all()
        if not results:
            return json.dumps({"results": [], "message": "No matches found in catalogue."})

        items = []
        for p in results:
            items.append({
                "brand": p.brand,
                "range": p.range_name,
                "product": p.product,
                "top_notes": p.top_notes,
                "mid_notes": p.mid_notes,
                "base_notes": p.base_notes,
                "gender": p.gender or "unspecified",
                "price": p.price,
                "tps_url": p.tps_url or f"https://www.theperfumeshop.com/search?q={quote_plus(f'{p.brand} {p.range_name}')}",
                "image_url": p.image_url,
                "rating": p.rating,
            })
        return json.dumps({"results": items, "count": len(items)})


@tool
def search_tps_website(query: str) -> str:
    """Search theperfumeshop.com for current products, pricing and availability.

    Args:
        query: Search query (e.g. 'Dior Sauvage', 'vanilla perfume for her').

    Returns:
        JSON list of products found on The Perfume Shop website with prices and links.
    """
    url = f"https://www.theperfumeshop.com/search?q={quote_plus(query)}"
    try:
        resp = requests.get(url, headers=HEADERS, timeout=10)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")

        products = []
        for card in soup.select(".product-card, .product-tile, [data-product-id]")[:8]:
            name_el = card.select_one(".product-name, .product-title, h3, h2")
            price_el = card.select_one(".product-price, .price, [data-price]")
            link_el = card.select_one("a[href]")
            img_el = card.select_one("img[src], img[data-src]")

            name = name_el.get_text(strip=True) if name_el else ""
            price = price_el.get_text(strip=True) if price_el else ""
            link = ""
            if link_el:
                href = link_el.get("href", "")
                link = href if href.startswith("http") else f"https://www.theperfumeshop.com{href}"
            img = ""
            if img_el:
                img = img_el.get("data-src") or img_el.get("src", "")

            if name:
                products.append({"name": name, "price": price, "url": link, "image": img})

        if not products:
            return json.dumps({
                "results": [],
                "search_url": url,
                "message": f"Search page loaded but couldn't parse product cards. Users can browse directly at: {url}",
            })
        return json.dumps({"results": products, "search_url": url})
    except Exception as e:
        logger.warning("TPS search failed: %s", e)
        return json.dumps({
            "results": [],
            "search_url": url,
            "message": f"Could not scrape TPS website. Direct link: {url}",
        })


@tool
def scrape_perfume_info(perfume_name: str, brand: str = "") -> str:
    """Get detailed perfume information, reviews and ratings from Fragrantica.

    Args:
        perfume_name: Name of the perfume (e.g. 'Sauvage', "J'adore").
        brand: Brand name (e.g. 'Dior', 'Chanel') for more accurate results.

    Returns:
        JSON with perfume details including notes, accords, rating and reviews.
    """
    search_q = f"{brand} {perfume_name}".strip()
    search_url = f"https://www.fragrantica.com/search/?query={quote_plus(search_q)}"
    try:
        resp = requests.get(search_url, headers=HEADERS, timeout=10)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")

        # Find first perfume link in search results
        link = None
        for a in soup.select("a[href*='/perfume/']"):
            href = a.get("href", "")
            if "/perfume/" in href and href != "/perfume/":
                link = href if href.startswith("http") else f"https://www.fragrantica.com{href}"
                break

        if not link:
            return json.dumps({"error": f"No Fragrantica page found for '{search_q}'", "search_url": search_url})

        # Fetch the perfume page
        page = requests.get(link, headers=HEADERS, timeout=10)
        page.raise_for_status()
        psoup = BeautifulSoup(page.text, "html.parser")

        # Extract details
        title = psoup.select_one("h1")
        title_text = title.get_text(strip=True) if title else search_q

        # Description
        desc_el = psoup.select_one("[itemprop='description'], .fragrantica-blockquote, .review-body")
        description = desc_el.get_text(strip=True)[:500] if desc_el else ""

        # Notes
        notes = {"top": [], "mid": [], "base": []}
        for pyramid_div in psoup.select(".notes-pyramid div, #pyramid div"):
            text = pyramid_div.get_text(" ", strip=True).lower()
            if "top" in text:
                notes["top"] = [s.strip() for s in re.split(r"[,\n]", pyramid_div.get_text()) if s.strip() and s.strip().lower() not in ("top notes", "top")]
            elif "middle" in text or "heart" in text:
                notes["mid"] = [s.strip() for s in re.split(r"[,\n]", pyramid_div.get_text()) if s.strip() and s.strip().lower() not in ("middle notes", "heart notes", "middle", "heart")]
            elif "base" in text:
                notes["base"] = [s.strip() for s in re.split(r"[,\n]", pyramid_div.get_text()) if s.strip() and s.strip().lower() not in ("base notes", "base")]

        # Rating
        rating_el = psoup.select_one("[itemprop='ratingValue'], .rating-value")
        rating = rating_el.get_text(strip=True) if rating_el else None

        # Accords
        accords = []
        for acc in psoup.select(".accord-bar, .cell.accord"):
            accords.append(acc.get_text(strip=True))

        return json.dumps({
            "name": title_text,
            "description": description,
            "notes": notes,
            "rating": rating,
            "accords": accords[:8],
            "fragrantica_url": link,
            "buy_url": f"https://www.theperfumeshop.com/search?q={quote_plus(search_q)}",
        })
    except Exception as e:
        logger.warning("Fragrantica scrape failed: %s", e)
        return json.dumps({"error": str(e), "search_url": search_url})


@tool
def get_user_preferences(user_id: Optional[int] = None) -> str:
    """Get saved preferences for a logged-in user.

    Args:
        user_id: The user's ID. Pass None for anonymous users.

    Returns:
        JSON with user's saved preferences (gender, favourite notes, etc.)
    """
    if not user_id:
        return json.dumps({"preferences": {}, "message": "Anonymous user — no saved preferences."})

    from flask import current_app
    from ..models import User

    with current_app.app_context():
        user = db.session.get(User, user_id)
        if not user:
            return json.dumps({"preferences": {}, "message": "User not found."})
        return json.dumps({
            "name": user.name,
            "gender": user.gender,
            "preferences": user.preferences or {},
        })


ALL_TOOLS = [search_catalogue, search_tps_website, scrape_perfume_info, get_user_preferences]
