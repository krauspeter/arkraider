"""Adapter interface, errors and registry (REQ-033, REQ-034, REQ-145).

A shop adapter answers two questions:
- `fetch_listing`: which products does a category page show, at what price, and
  are they available? (cheap pre-filter, ADR-0003)
- `fetch_offer`: the full offer from a product page (seller, condition, shipping).

Adapters register themselves with `@register`; the monitor looks them up by the
shop key used in the watchlist (`shops: {alternate: ...}`).
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from decimal import Decimal
from importlib.metadata import entry_points
from typing import TYPE_CHECKING, ClassVar

from pydantic import BaseModel, ConfigDict

from arkraider.domain.models import Availability, Offer, Price, Product, UtcDatetime

if TYPE_CHECKING:
    from arkraider.adapters.http import PoliteClient
    from arkraider.domain.clock import Clock

ENTRY_POINT_GROUP = "arkraider.adapters"


class ListingItem(BaseModel):
    """One product as shown on a category page - price and availability only."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    product: Product
    price: Price
    availability: Availability
    observed_at: UtcDatetime

    @property
    def signature(self) -> tuple[Decimal, Availability]:
        """What has to change before the product page is fetched again (ADR-0003)."""
        return (self.price, self.availability)


class AdapterError(Exception):
    """Base class for everything that can go wrong while talking to a shop."""

    def __init__(self, message: str, url: str) -> None:
        super().__init__(f"{message} ({url})")
        self.url = url


class FetchError(AdapterError):
    """The page could not be loaded, even after retries."""


class RobotsDisallowedError(AdapterError):
    """robots.txt forbids the URL - it is never requested (REQ-048)."""


class BotProtectionError(AdapterError):
    """The shop answered with a challenge or rate limit; never bypassed (REQ-177, ADR-0002)."""


class ParserError(AdapterError):
    """The page loaded but does not look as expected - layout change (REQ-036).

    Carries the HTML so it can be saved as a snapshot and turned into a fixture (REQ-053).
    """

    def __init__(self, message: str, url: str, html: str) -> None:
        super().__init__(message, url)
        self.html = html


class ShopAdapter(ABC):
    shop: ClassVar[str]
    """Key used in the watchlist, e.g. 'alternate'."""

    def __init__(self, client: PoliteClient, clock: Clock) -> None:
        self._client = client
        self._clock = clock

    @classmethod
    @abstractmethod
    def is_product_url(cls, url: str) -> bool:
        """True for a product page (`fetch_offer`), False for a category page."""

    @abstractmethod
    async def fetch_listing(self, category_url: str) -> list[ListingItem]:
        """Products shown on a category page."""

    @abstractmethod
    async def fetch_offer(self, product_url: str) -> Offer:
        """The full offer from a product page."""


_REGISTRY: dict[str, type[ShopAdapter]] = {}


def register[A: type[ShopAdapter]](adapter: A) -> A:
    """Class decorator: make an adapter available under its `shop` key."""
    existing = _REGISTRY.get(adapter.shop)
    if existing is not None and existing is not adapter:
        msg = f"shop '{adapter.shop}' is already registered by {existing.__name__}"
        raise ValueError(msg)
    _REGISTRY[adapter.shop] = adapter
    return adapter


def load_entry_points() -> None:
    """Register adapters installed as separate packages (entry point group
    `arkraider.adapters`). Prepared for later; nothing uses it in the MVP."""
    for entry_point in entry_points(group=ENTRY_POINT_GROUP):
        register(entry_point.load())


def adapter_class(shop: str) -> type[ShopAdapter]:
    try:
        return _REGISTRY[shop]
    except KeyError:
        known = ", ".join(sorted(_REGISTRY)) or "none"
        msg = f"no adapter for shop '{shop}' (known: {known})"
        raise KeyError(msg) from None


def registered_shops() -> list[str]:
    return sorted(_REGISTRY)
