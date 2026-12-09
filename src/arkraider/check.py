"""`arkraider check <shop> <url>`: fetch one page and show what the adapter sees (REQ-131).

Useful when writing a watchlist entry or after a parser error. It goes through the
same polite client as the monitor (robots.txt, rate limit, bot-protection stop).
"""

from __future__ import annotations

import asyncio

import httpx

from arkraider.adapters import ListingItem, adapter_class
from arkraider.adapters.http import PoliteClient
from arkraider.adapters.ratelimit import RateLimiter, Sleep
from arkraider.domain.clock import Clock, SystemClock
from arkraider.domain.models import Offer

HTTP_TIMEOUT = httpx.Timeout(30.0)
SHOWN = 10


async def check_page(
    shop: str, url: str, *, clock: Clock | None = None, sleep: Sleep = asyncio.sleep
) -> list[str]:
    """Lines describing the page. Raises `KeyError` for an unknown shop and an
    `AdapterError` when the page cannot be fetched or parsed."""
    clock = clock or SystemClock()
    adapter_type = adapter_class(shop)
    async with httpx.AsyncClient(timeout=HTTP_TIMEOUT) as http:
        client = PoliteClient(http, RateLimiter(clock, sleep=sleep), clock, sleep=sleep)
        adapter = adapter_type(client, clock)
        if adapter_type.is_product_url(url):
            return format_offer(await adapter.fetch_offer(url))
        return format_listing(await adapter.fetch_listing(url))


def format_listing(items: list[ListingItem], shown: int = SHOWN) -> list[str]:
    cheapest = sorted(items, key=lambda item: item.price)[:shown]
    lines = [f"Category page: {len(items)} products, the {len(cheapest)} cheapest:"]
    lines += [
        f"  {item.price:>9.2f} €  {item.availability:<12}  {item.product.name}  {item.product.url}"
        for item in cheapest
    ]
    return lines


def format_offer(offer: Offer) -> list[str]:
    product = offer.product
    shipping = "unknown" if offer.shipping is None else f"{offer.shipping:.2f} €"
    rows = [
        ("Product", product.name),
        ("Shop / ID", f"{product.shop} / {product.product_id}"),
        ("EAN", product.ean or "-"),
        ("Price", f"{offer.price:.2f} €"),
        ("Shipping", shipping),
        ("Total", f"{offer.total_price:.2f} €"),
        ("Availability", str(offer.availability)),
        ("Delivery", offer.delivery_time or "-"),
        ("Condition", str(offer.condition)),
        ("Sold by shop", "yes" if offer.sold_by_shop else "no (marketplace)"),
        ("URL", str(product.url)),
    ]
    return ["Product page:"] + [f"  {label + ':':<14}{value}" for label, value in rows]
