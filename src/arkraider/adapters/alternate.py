"""Alternate.de adapter (REQ-027, REQ-041, REQ-043, REQ-045, ADR-0003).

Terms of service (checked 2026-12-09): Alternate's AGB (sections 1-21) govern
purchases only and contain no clause on automated access. robots.txt (version of
2025-11-17) allows product and category pages and disallows `/rest/` and `*.json`,
which ArkRaider never requests. ArkRaider only reads public pages, at most
60 requests per hour (REQ-175, REQ-176). This note is not legal advice.

Page structure (verified 2026-12-09):
- Category pages list 24 products per page as `a.productBox` with `.product-name`,
  `span.price` ("€ 2.195,00") and `.delivery-info` ("Sofort verfügbar" in green,
  "Artikel kann derzeit nicht gekauft werden"). They carry no Product JSON-LD.
  With `?s=price_asc` the cheapest products come first - a hit is always among
  them, so one page per category is enough.
- Product pages carry a full schema.org Product/Offer in JSON-LD.
"""

from __future__ import annotations

import re
from datetime import datetime
from decimal import Decimal
from urllib.parse import parse_qsl, urlencode, urljoin, urlsplit, urlunsplit

from pydantic import HttpUrl
from selectolax.lexbor import LexborHTMLParser, LexborNode

from arkraider.adapters.base import ListingItem, ParserError, ShopAdapter, register
from arkraider.adapters.jsonld import offer_from_html
from arkraider.domain.models import Availability, Offer, Product

BASE_URL = "https://www.alternate.de"
SHOP = "alternate"
SELLER_NAMES = ("ALTERNATE",)

_PRODUCT_ID = re.compile(r"/html/product/(\d+)")
_PRICE = re.compile(r"(\d{1,3}(?:\.\d{3})*|\d+),(\d{2})")


@register
class AlternateAdapter(ShopAdapter):
    shop = SHOP

    @classmethod
    def is_product_url(cls, url: str) -> bool:
        return _PRODUCT_ID.search(urlsplit(url).path) is not None

    async def fetch_listing(self, category_url: str) -> list[ListingItem]:
        url = listing_url(category_url)
        html = await self._client.get_text(url)
        return parse_listing(html, url=url, observed_at=self._clock.now())

    async def fetch_offer(self, product_url: str) -> Offer:
        html = await self._client.get_text(product_url)
        return offer_from_html(
            html,
            shop=SHOP,
            url=product_url,
            observed_at=self._clock.now(),
            shop_sellers=SELLER_NAMES,
        )


def listing_url(category_url: str) -> str:
    """First page of a category, cheapest products first."""
    parts = urlsplit(category_url)
    query = [(k, v) for k, v in parse_qsl(parts.query) if k not in {"s", "page"}]
    query.append(("s", "price_asc"))
    return urlunsplit(parts._replace(query=urlencode(query), fragment=""))


def parse_listing(html: str, *, url: str, observed_at: datetime) -> list[ListingItem]:
    """All product boxes of a category page.

    Raises `ParserError` when the page has no product boxes or a box lacks a field -
    both mean the layout changed (REQ-036), an empty category is not expected.
    """
    boxes = LexborHTMLParser(html).css("a.productBox")
    if not boxes:
        raise ParserError("no product boxes on category page", url, html)
    items = []
    for index, box in enumerate(boxes, start=1):
        try:
            items.append(_listing_item(box, observed_at))
        except ValueError as exc:
            raise ParserError(f"product box {index}: {exc}", url, html) from exc
    return items


def _listing_item(box: LexborNode, observed_at: datetime) -> ListingItem:
    href = box.attributes.get("href") or ""
    match = _PRODUCT_ID.search(href)
    if match is None:
        msg = f"no product id in link {href!r}"
        raise ValueError(msg)

    name = _text(box, ".product-name")
    if not name:
        msg = "no product name"
        raise ValueError(msg)

    price_text = _text(box, "span.price")
    price = _parse_price(price_text)
    if price is None:
        msg = f"no price in {price_text!r}"
        raise ValueError(msg)

    delivery = box.css_first(".delivery-info span")
    if delivery is None:
        msg = "no delivery info"
        raise ValueError(msg)

    return ListingItem(
        product=Product(
            shop=SHOP,
            product_id=match.group(1),
            name=name,
            url=HttpUrl(urljoin(BASE_URL, href)),
        ),
        price=price,
        availability=_availability(
            delivery.text(strip=True), delivery.attributes.get("style") or ""
        ),
        observed_at=observed_at,
    )


def _text(node: LexborNode, selector: str) -> str:
    found = node.css_first(selector)
    return " ".join(found.text(separator=" ").split()) if found is not None else ""


def _parse_price(text: str) -> Decimal | None:
    """'€ 2.195,00' -> Decimal('2195.00')."""
    match = _PRICE.search(text)
    if match is None:
        return None
    return Decimal(f"{match.group(1).replace('.', '')}.{match.group(2)}")


def _availability(text: str, style: str) -> Availability:
    words = text.casefold()
    if "nicht gekauft" in words or "nicht verfügbar" in words or "ausverkauft" in words:
        return Availability.OUT_OF_STOCK
    if "vorbestell" in words or "erscheint" in words or "vorverkauf" in words:
        return Availability.PREORDER
    if "availability-green" in style.casefold() or any(
        hint in words for hint in ("sofort", "auf lager", "versandfertig", "verfügbar")
    ):
        return Availability.IN_STOCK
    return Availability.UNKNOWN
