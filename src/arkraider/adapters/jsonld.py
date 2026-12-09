"""schema.org Product/Offer from JSON-LD - the default strategy for product pages (REQ-051).

Shop-independent; quirks are handled here once (e.g. Alternate puts the 13-digit EAN
into `gtin8`, so every GTIN field is tried and validated by its check digit).
"""

from __future__ import annotations

import json
from collections.abc import Iterable, Iterator
from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import Any

from pydantic import HttpUrl
from selectolax.lexbor import LexborHTMLParser

from arkraider.adapters.base import ParserError
from arkraider.domain.models import (
    CENT,
    Availability,
    Condition,
    Offer,
    Product,
    is_valid_gtin,
)

_AVAILABILITY = {
    "instock": Availability.IN_STOCK,
    "instoreonly": Availability.IN_STOCK,
    "limitedavailability": Availability.IN_STOCK,
    "backorder": Availability.IN_STOCK,  # orderable, ships later
    "onlineonly": Availability.IN_STOCK,
    "preorder": Availability.PREORDER,
    "presale": Availability.PREORDER,
    "outofstock": Availability.OUT_OF_STOCK,
    "soldout": Availability.OUT_OF_STOCK,
    "discontinued": Availability.OUT_OF_STOCK,
}
_CONDITION = {
    "newcondition": Condition.NEW,
    "usedcondition": Condition.USED,
    "refurbishedcondition": Condition.REFURBISHED,
    "damagedcondition": Condition.USED,
}
_GTIN_KEYS = ("gtin13", "gtin", "gtin14", "gtin12", "gtin8")


def offer_from_html(
    html: str,
    *,
    shop: str,
    url: str,
    observed_at: datetime,
    shop_sellers: Iterable[str],
) -> Offer:
    """Build an `Offer` from the first schema.org Product on the page.

    `shop_sellers` are names that identify the shop itself as seller; anyone else
    is a marketplace seller (REQ-022).
    """
    product = next(_products(html), None)
    if product is None:
        raise ParserError("no schema.org Product in JSON-LD", url, html)
    try:
        return _offer(product, shop=shop, url=url, observed_at=observed_at, sellers=shop_sellers)
    except (KeyError, TypeError, ValueError, InvalidOperation) as exc:
        raise ParserError(f"unexpected JSON-LD: {type(exc).__name__}: {exc}", url, html) from exc


def _products(html: str) -> Iterator[dict[str, Any]]:
    tree = LexborHTMLParser(html)
    for script in tree.css('script[type="application/ld+json"]'):
        try:
            data = json.loads(script.text())
        except json.JSONDecodeError:
            continue
        yield from (item for item in _flatten(data) if _is_type(item, "Product"))


def _flatten(data: object) -> Iterator[dict[str, Any]]:
    if isinstance(data, list):
        for item in data:
            yield from _flatten(item)
    elif isinstance(data, dict):
        yield data
        if "@graph" in data:
            yield from _flatten(data["@graph"])


def _is_type(item: dict[str, Any], name: str) -> bool:
    kind = item.get("@type")
    return kind == name or (isinstance(kind, list) and name in kind)


def _offer(
    product: dict[str, Any],
    *,
    shop: str,
    url: str,
    observed_at: datetime,
    sellers: Iterable[str],
) -> Offer:
    offers = product["offers"]
    offer: dict[str, Any] = offers[0] if isinstance(offers, list) else offers

    seller = (offer.get("seller") or {}).get("name", "")
    sold_by_shop = not seller or any(s.casefold() in seller.casefold() for s in sellers)

    return Offer(
        product=Product(
            shop=shop,
            product_id=str(product.get("sku") or product.get("productID") or offer["url"]),
            name=_name(product),
            url=HttpUrl(str(offer.get("url") or url)),
            ean=next((g for g in _gtins(product) if is_valid_gtin(g)), None),
        ),
        price=_money(offer["price"]),
        shipping=_shipping(offer),
        currency=offer.get("priceCurrency", "EUR"),
        availability=_AVAILABILITY.get(_term(offer.get("availability")), Availability.UNKNOWN),
        condition=_CONDITION.get(_term(offer.get("itemCondition")), Condition.NEW),
        sold_by_shop=sold_by_shop,
        delivery_time=_delivery_time(offer),
        observed_at=observed_at,
    )


def _name(product: dict[str, Any]) -> str:
    """'ASUS GeForce RTX 5080 …' - brand in front, like on the category page."""
    name = str(product["name"]).strip()
    brand = product.get("brand")
    brand_name = brand.get("name") if isinstance(brand, dict) else brand
    if (
        isinstance(brand_name, str)
        and brand_name
        and not name.casefold().startswith(brand_name.casefold())
    ):
        return f"{brand_name} {name}"
    return name


def _gtins(product: dict[str, Any]) -> Iterator[str]:
    for key in _GTIN_KEYS:
        value = product.get(key)
        if value:
            yield str(value).strip()


def _term(value: object) -> str:
    """'https://schema.org/InStock' -> 'instock'."""
    return str(value or "").rstrip("/").rsplit("/", 1)[-1].casefold()


def _money(value: object) -> Decimal:
    return Decimal(str(value)).quantize(CENT)


def _shipping(offer: dict[str, Any]) -> Decimal | None:
    details = offer.get("shippingDetails")
    if isinstance(details, list):
        details = details[0] if details else None
    if not isinstance(details, dict):
        return None
    rate = details.get("shippingRate") or {}
    value = rate.get("value") if isinstance(rate, dict) else None
    return None if value is None else _money(value)


def _delivery_time(offer: dict[str, Any]) -> str | None:
    """Handling + transit time in days, e.g. '1-2 Tage'."""
    details = offer.get("shippingDetails")
    if isinstance(details, list):
        details = details[0] if details else None
    delivery = details.get("deliveryTime") if isinstance(details, dict) else None
    if not isinstance(delivery, dict):
        return None
    low = high = 0
    for part in ("handlingTime", "transitTime"):
        span = delivery.get(part) or {}
        if not isinstance(span, dict) or "minValue" not in span or "maxValue" not in span:
            return None
        low += int(span["minValue"])
        high += int(span["maxValue"])
    return f"{low} Tage" if low == high else f"{low}-{high} Tage"
