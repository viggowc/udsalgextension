import logging
import re
from datetime import datetime
from typing import List, Optional

import requests
from bs4 import BeautifulSoup

from backend.models import Price, Product

logger = logging.getLogger(__name__)

JYSK_HOMEPAGE_URL = "https://www.jysk.dk"
JYSK_SALE_URL = f"{JYSK_HOMEPAGE_URL}/kampagne"

_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "da-DK,da;q=0.9,en;q=0.8",
}


def check_for_sales() -> bool:
    """Check if there are active sales on JYSK homepage."""
    try:
        response = requests.get(JYSK_HOMEPAGE_URL, timeout=15, headers=_HEADERS)
        response.raise_for_status()
    except requests.RequestException as e:
        logger.warning("Error checking JYSK sales: %s", e)
        return False

    soup = BeautifulSoup(response.text, "html.parser")
    sale_patterns = [
        soup.find("a", href=lambda h: h and ("kampagne" in h.lower() or "udsalg" in h.lower() or "tilbud" in h.lower())),
        soup.find(string=lambda s: s and ("udsalg" in s.lower() or "tilbud" in s.lower() or "kampagne" in s.lower())),
        soup.find(class_=lambda c: c and ("sale" in c.lower() or "discount" in c.lower())),
    ]
    return any(p is not None for p in sale_patterns)


_PRICE_RE = re.compile(r"(\d+(?:[.\s]\d{3})*(?:,\d+)?)")


def _parse_price(text: Optional[str]) -> Optional[float]:
    """Parse a Danish-format price string like '1.299,95' or '175,-' to a float."""
    if not text:
        return None
    m = _PRICE_RE.search(text)
    if not m:
        return None
    raw = m.group(1).replace(" ", "").replace(".", "").replace(",", ".")
    try:
        value = float(raw)
    except ValueError:
        return None
    return value if value > 0 else None


def scrape_jysk_sale() -> List[Product]:
    """
    Scrape JYSK campaign page for products on sale.

    JYSK moved their sale page from /udsalg to /kampagne and switched their markup
    to Next.js-style ``data-testid`` attributes. This scraper targets those,
    which are far more stable than CSS class names.
    """
    try:
        response = requests.get(JYSK_SALE_URL, timeout=15, headers=_HEADERS)
        response.raise_for_status()
    except requests.RequestException as e:
        logger.warning("Error fetching JYSK sale page: %s", e)
        return []

    soup = BeautifulSoup(response.text, "html.parser")
    cards = soup.select('[data-testid="product-card"]')
    logger.info("JYSK: found %d product cards on %s", len(cards), JYSK_SALE_URL)

    products: List[Product] = []

    for card in cards[:20]:
        try:
            # Name: the <h3 data-testid="product-card-title"> has two spans
            # (short name + full name). We prefer the full name if present.
            title_tag = card.select_one('[data-testid="product-card-title"]')
            name: Optional[str] = None
            if title_tag is not None:
                spans = title_tag.find_all("span")
                if len(spans) >= 2:
                    name = spans[1].get_text(strip=True)
                if not name:
                    name = title_tag.get_text(" ", strip=True)

            # URL: <a data-testid="product-pdp-link" href="/...">
            link_tag = card.select_one('a[data-testid="product-pdp-link"]')
            url: Optional[str] = None
            if link_tag and link_tag.has_attr("href"):
                href = link_tag["href"]
                url = href if href.startswith("http") else f"{JYSK_HOMEPAGE_URL}{href}"

            # Current price. The aria-label is cleaner than nested spans:
            # 'Produktpris - 175,- /stk.'
            price_tag = card.select_one('[data-testid="product-price"]')
            price_text = (
                price_tag.get("aria-label") if price_tag and price_tag.has_attr("aria-label")
                else (price_tag.get_text(" ", strip=True) if price_tag else None)
            )
            amount = _parse_price(price_text)

            # Original (strike-through) price — optional; only set if present.
            strike_tag = card.select_one('[data-testid="product-card-strike-price"]')
            original_amount = _parse_price(
                strike_tag.get_text(" ", strip=True) if strike_tag else None
            )

            if not name or amount is None:
                continue

            price_kwargs = {"amount": amount, "currency": "DKK"}
            if original_amount is not None and original_amount > amount:
                price_kwargs["original_amount"] = original_amount

            products.append(
                Product(
                    store="JYSK",
                    name=name,
                    price=Price(**price_kwargs),
                    url=url,
                    scraped_at=datetime.utcnow(),
                )
            )
        except Exception as e:
            logger.warning("Error parsing JYSK product card: %s", e)
            continue

    logger.info("JYSK: parsed %d products", len(products))
    return products
