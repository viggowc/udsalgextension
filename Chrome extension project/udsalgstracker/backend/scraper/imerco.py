import json
import logging
from datetime import datetime
from typing import List, Optional

import requests
from bs4 import BeautifulSoup

from backend.models import Price, Product

logger = logging.getLogger(__name__)

IMERCO_HOMEPAGE_URL = "https://www.imerco.dk"
IMERCO_SALE_URL = f"{IMERCO_HOMEPAGE_URL}/tilbud"

_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "da-DK,da;q=0.9,en;q=0.8",
}


def check_for_sales() -> bool:
    """Check if there are active sales on Imerco homepage."""
    try:
        response = requests.get(IMERCO_HOMEPAGE_URL, timeout=15, headers=_HEADERS)
        response.raise_for_status()
    except requests.RequestException as e:
        logger.warning("Error checking Imerco sales: %s", e)
        return False

    soup = BeautifulSoup(response.text, "html.parser")
    sale_patterns = [
        soup.find("a", href=lambda h: h and ("tilbud" in h.lower() or "udsalg" in h.lower())),
        soup.find(string=lambda s: s and ("tilbud" in s.lower() or "udsalg" in s.lower())),
    ]
    return any(p is not None for p in sale_patterns)


def _as_float(value) -> Optional[float]:
    """Coerce a JSON numeric to a positive float, or None."""
    if value is None:
        return None
    try:
        f = float(value)
    except (TypeError, ValueError):
        return None
    return f if f > 0 else None


def scrape_imerco_sale() -> List[Product]:
    """
    Scrape Imerco's /tilbud page.

    Imerco uses a Next.js PLP with its full search state embedded in the
    ``__NEXT_DATA__`` JSON blob. Parsing that JSON is much more stable than
    guessing CSS class names (which get hashed on each deploy).
    """
    try:
        response = requests.get(IMERCO_SALE_URL, timeout=15, headers=_HEADERS)
        response.raise_for_status()
    except requests.RequestException as e:
        logger.warning("Error fetching Imerco sale page: %s", e)
        return []

    soup = BeautifulSoup(response.text, "html.parser")
    script = soup.find("script", id="__NEXT_DATA__")
    if script is None or not script.string:
        logger.warning("Imerco: no __NEXT_DATA__ script found on %s", IMERCO_SALE_URL)
        return []

    try:
        data = json.loads(script.string)
        hits = (
            data["props"]["pageProps"]["page"]["data"]
                ["plpResult"]["serverState"]["initialResults"]
                ["product-list"]["results"][0]["hits"]
        )
    except (KeyError, IndexError, TypeError, json.JSONDecodeError) as e:
        logger.warning("Imerco: could not locate hits in __NEXT_DATA__: %s", e)
        return []

    logger.info("Imerco: found %d hits on %s", len(hits), IMERCO_SALE_URL)

    products: List[Product] = []

    for hit in hits[:20]:
        try:
            name = hit.get("name")
            if not name:
                continue

            list_amount = _as_float((hit.get("price") or {}).get("DKK"))
            promo_obj = hit.get("promotionalPrice")
            promo_amount = (
                _as_float(promo_obj.get("DKK")) if isinstance(promo_obj, dict) else None
            )
            effective_amount = _as_float(hit.get("cust_effectivePrice"))

            # Prefer cust_effectivePrice (what the user actually pays); fall back
            # to promotionalPrice, then list price.
            amount = effective_amount or promo_amount or list_amount
            if amount is None:
                continue

            price_kwargs = {"amount": amount, "currency": "DKK"}
            if list_amount is not None and list_amount > amount:
                price_kwargs["original_amount"] = list_amount

            rel_url = hit.get("url")
            url: Optional[str] = None
            if isinstance(rel_url, str) and rel_url:
                url = (
                    rel_url if rel_url.startswith("http")
                    else f"{IMERCO_HOMEPAGE_URL}{rel_url}"
                )

            products.append(
                Product(
                    store="IMERCO",
                    name=name,
                    price=Price(**price_kwargs),
                    url=url,
                    scraped_at=datetime.utcnow(),
                )
            )
        except Exception as e:
            logger.warning("Error parsing Imerco hit: %s", e)
            continue

    logger.info("Imerco: parsed %d products", len(products))
    return products
