"""An in-memory shop and a recording subscriber for monitor tests."""

from __future__ import annotations

from collections.abc import Callable
from decimal import Decimal
from typing import Any

from arkraider.adapters.base import AdapterError, ListingItem, ShopAdapter
from arkraider.domain.clock import FrozenClock
from arkraider.domain.models import Availability, Offer
from arkraider.monitor import EventBus
from tests.domain.factories import make_offer, make_product

CATEGORY = "https://www.alternate.de/Grafikkarten/NVIDIA-Grafikkarten/RTX-5080"


class FakeShop(ShopAdapter):
    """Serves listings and offers from dictionaries; errors can be queued."""

    shop = "alternate"

    def __init__(self, clock: FrozenClock) -> None:
        self._clock = clock
        self.listing: dict[str, tuple[Decimal, Availability]] = {}
        """product_id -> (price, availability) on the category page"""
        self.offers: dict[str, dict[str, Any]] = {}
        """product_id -> overrides for the product page offer"""
        self.listing_errors: list[AdapterError] = []
        self.offer_errors: list[AdapterError] = []
        self.listing_calls = 0
        self.offer_calls: list[str] = []

    @classmethod
    def is_product_url(cls, url: str) -> bool:
        return "/html/product/" in url

    def show(self, product_id: str, price: str, availability: Availability, **offer: Any) -> None:
        self.listing[product_id] = (Decimal(price), availability)
        self.offers[product_id] = {"price": Decimal(price), "availability": availability, **offer}

    async def fetch_listing(self, category_url: str) -> list[ListingItem]:
        self.listing_calls += 1
        if self.listing_errors:
            raise self.listing_errors.pop(0)
        return [
            ListingItem(
                product=_product(pid),
                price=price,
                availability=availability,
                observed_at=self._clock.now(),
            )
            for pid, (price, availability) in self.listing.items()
        ]

    async def fetch_offer(self, product_url: str) -> Offer:
        pid = product_url.rsplit("/", 1)[-1]
        self.offer_calls.append(pid)
        if self.offer_errors:
            raise self.offer_errors.pop(0)
        return make_offer(product=_product(pid), observed_at=self._clock.now(), **self.offers[pid])


def _product(pid: str) -> Any:
    return make_product(
        product_id=pid,
        name=f"ASUS GeForce RTX 5080 #{pid}",
        url=f"https://www.alternate.de/html/product/{pid}",
    )


class Recorder:
    """Subscribes to everything and keeps the messages by type."""

    def __init__(self, bus: EventBus) -> None:
        self.messages: list[object] = []

        async def keep(message: object) -> None:
            self.messages.append(message)

        bus.subscribe(object, keep)

    def of[T](self, kind: type[T], where: Callable[[T], bool] = lambda _: True) -> list[T]:
        return [m for m in self.messages if isinstance(m, kind) and where(m)]

    def clear(self) -> None:
        self.messages.clear()
