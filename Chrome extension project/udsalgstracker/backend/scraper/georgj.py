import logging
from datetime import datetime
from typing import List, Optional

import requests
from bs4 import BeautifulSoup

from backend.models import Price, Product

logger = logging.getLogger(__name__)

GEORGJ_HOMEPAGE_URL = "https://www.georgjensen.com"
# The /da-dk/udsalg and /da-dk/tilbud roots both 302 to the homepage. The only
# live sale category surfaced on the Danish homepage is "Sæt til hjemmet".
GEORGJ_SALE_URL = f"{GEORGJ_HOMEPAGE_URL}/da-dk/tilbud/saet-til-hjemmet"

_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "da-DK,da;q=0.9,en;q=0.8",
}


def check_for_sales() -> bool:
    """Check if there are active sales on Georg Jensen homepage."""
    try:
        response = requests.get(
            f"{GEORGJ_HOMEPAGE_URL}/da-dk", timeout=15, headers=_HEADERS
        )
        response.raise_for_status()
    except requests.RequestException as e:
        logger.warning("Error checking Georg Jensen sales: %s", e)
        return False

    soup = BeautifulSoup(response.text, "html.parser")
    return soup.find(
        "a",
        href=lambda h: h and ("tilbud" in h.lower() or "udsalg" in h.lower() or "sale" in h.lower()),
    ) is not None


def _as_float(value) -> Optional[float]:
    """Coerce a numeric string/number to a positive float, or None."""
    if value is None:
        return None
    try:
        f = float(value)
    except (TypeError, ValueError):
        return None
    return f if f > 0 else None


def scrape_georgj_sale() -> List[Product]:
    """
    Scrape Georg Jensen's active sale category.

    The site is Salesforce Commerce Cloud / Demandware with customized tiles.
    The tile ``<a class="product-tile">`` carries the product's canonical URL
    and ``data-ga-name`` / ``data-ga-id`` analytics attributes. Inside the
    tile, ``span.product-sales-price[data-ga-price]`` holds the numeric sale
    price (no strike-through original is rendered).
    """
    try:
        response = requests.get(GEORGJ_SALE_URL, timeout=15, headers=_HEADERS)
        response.raise_for_status()
    except requests.RequestException as e:
        logger.warning("Error fetching Georg Jensen sale page: %s", e)
        return []

    soup = BeautifulSoup(response.text, "html.parser")
    tiles = soup.select("a.product-tile")
    logger.info("Georg Jensen: found %d tiles on %s", len(tiles), GEORGJ_SALE_URL)

    products: List[Product] = []

    for tile in tiles[:20]:
        try:
            # Name: prefer the analytics attribute, fall back to the rendered
            # name block text, then the tile's title.
            name: Optional[str] = tile.get("data-ga-name") or None
            if not name:
                name_tag = tile.select_one(".product-name .name-link") or tile.select_one(".product-name")
                if name_tag is not None:
                    name = name_tag.get_text(" ", strip=True) or None
            if not name:
                continue

            # URL: the tile anchor's own href.
            href = tile.get("href")
            url: Optional[str] = None
            if isinstance(href, str) and href:
                url = href if href.startswith("http") else f"{GEORGJ_HOMEPAGE_URL}{href}"

            # Price: prefer the numeric data-ga-price attribute on the sales
            # price span; fall back to the tile-level data-ga-price.
            price_span = tile.select_one("span.product-sales-price[data-ga-price]")
            amount = _as_float(price_span.get("data-ga-price")) if price_span is not None else None
            if amount is None:
                amount = _as_float(tile.get("data-ga-price"))
            if amount is None:
                continue

            currency = (
                (price_span.get("data-ga-price-currency") if price_span is not None else None)
                or tile.get("data-ga-currency")
                or "DKK"
            )

            products.append(
                Product(
                    store="GEORG JENSEN",
                    name=name,
                    price=Price(amount=amount, currency=currency),
                    url=url,
                    scraped_at=datetime.utcnow(),
                )
            )
        except Exception as e:
            logger.warning("Error parsing Georg Jensen tile: %s", e)
            continue

    logger.info("Georg Jensen: parsed %d products", len(products))
    return products
