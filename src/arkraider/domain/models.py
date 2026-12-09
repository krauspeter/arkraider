"""Domain models (REQ-016, REQ-017, REQ-073, REQ-147).

Prices are `Decimal`, never `float`: 0.1 + 0.2 must equal 0.3 when we compare
against a price limit.
"""

from __future__ import annotations

from datetime import UTC, date, datetime
from decimal import ROUND_HALF_UP, Decimal
from enum import StrEnum
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, HttpUrl, model_validator

CENT = Decimal("0.01")


def _require_aware_utc(value: datetime) -> datetime:
    """Accept only timezone-aware timestamps and normalise them to UTC (REQ-112)."""
    if value.tzinfo is None or value.utcoffset() is None:
        msg = "timestamp must be timezone-aware"
        raise ValueError(msg)
    return value.astimezone(UTC)


def is_valid_gtin(value: str) -> bool:
    try:
        _validate_gtin(value)
    except ValueError:
        return False
    return True


def _validate_gtin(value: str) -> str:
    """Validate an EAN/GTIN (8, 12, 13 or 14 digits) including its check digit."""
    digits = value.strip()
    if not digits.isdigit() or len(digits) not in (8, 12, 13, 14):
        msg = "GTIN must have 8, 12, 13 or 14 digits"
        raise ValueError(msg)
    body, check = digits[:-1], int(digits[-1])
    # Weights alternate 3, 1, 3, ... starting from the digit next to the check digit.
    total = sum(int(d) * (3 if i % 2 == 0 else 1) for i, d in enumerate(reversed(body)))
    if (10 - total % 10) % 10 != check:
        msg = "GTIN check digit is invalid"
        raise ValueError(msg)
    return digits


UtcDatetime = Annotated[datetime, AfterValidator(_require_aware_utc)]
Gtin = Annotated[str, AfterValidator(_validate_gtin)]
Price = Annotated[Decimal, Field(ge=0, max_digits=10, decimal_places=2)]
Percent = Annotated[Decimal, Field(ge=0, le=100)]


class _Frozen(BaseModel):
    """Immutable value object: unknown fields are an error, not silently ignored."""

    model_config = ConfigDict(frozen=True, extra="forbid")


class Availability(StrEnum):
    IN_STOCK = "in_stock"
    PREORDER = "preorder"
    OUT_OF_STOCK = "out_of_stock"
    UNKNOWN = "unknown"


class Condition(StrEnum):
    NEW = "new"
    USED = "used"
    REFURBISHED = "refurbished"


class Priority(StrEnum):
    """Drives interval, loudness and quiet hours (REQ-058)."""

    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class Product(_Frozen):
    """A concrete article in one shop (REQ-016, REQ-017)."""

    shop: str = Field(min_length=1)
    product_id: str = Field(min_length=1, description="The shop's own article number")
    name: str = Field(min_length=1)
    url: HttpUrl
    ean: Gtin | None = None
    variant: str | None = Field(default=None, description="e.g. 'disc' or 'digital'")


class Offer(_Frozen):
    """What a shop offers for a product at one point in time."""

    product: Product
    price: Price
    shipping: Price | None = Field(default=None, description="None = unknown, counted as 0")
    currency: Literal["EUR"] = "EUR"  # REQ-073: EUR only, but stored explicitly
    availability: Availability
    condition: Condition = Condition.NEW
    sold_by_shop: bool = Field(default=True, description="False for marketplace sellers")
    delivery_time: str | None = None
    observed_at: UtcDatetime

    @property
    def total_price(self) -> Decimal:
        """Price including shipping - the value compared against limits (REQ-068)."""
        return self.price + (self.shipping or Decimal(0))


def _normalise(text: str) -> str:
    return " ".join(text.casefold().split())


class ShopTarget(_Frozen):
    """Where and how to find a watch entry in one shop (REQ-016, REQ-018, ADR-0003).

    The category pages are polled; every product listed there is matched against
    `include`, `exclude` and `product_ids`. Keywords are case-insensitive.
    """

    category_urls: list[HttpUrl] = Field(min_length=1)
    include: list[str] = Field(default=[], description="All of these must be in the name")
    exclude: list[str] = Field(default=[], description="None of these may be in the name")
    product_ids: list[str] = Field(default=[], description="If set, only these articles")

    def matches(self, product: Product) -> bool:
        if self.product_ids and product.product_id not in self.product_ids:
            return False
        name = _normalise(product.name)
        if not all(_normalise(word) in name for word in self.include):
            return False
        return not any(_normalise(word) in name for word in self.exclude)


Slug = Annotated[str, Field(pattern=r"^[a-z0-9][a-z0-9-]*$")]


class WatchEntry(_Frozen):
    """One item on the watchlist (REQ-056)."""

    id: Slug = Field(description="Stable identifier, e.g. 'rtx-5080'")
    name: str = Field(min_length=1)
    msrp: Price
    max_price: Price | None = Field(default=None, description="Defaults to the MSRP (REQ-067)")
    tolerance_pct: Percent = Decimal(0)  # REQ-069
    priority: Priority = Priority.MEDIUM
    shops: dict[Slug, ShopTarget] = Field(min_length=1)
    launch_date: date | None = None  # REQ-026
    active_from: UtcDatetime | None = None  # active window start (REQ-056)
    expires_at: UtcDatetime | None = None  # active window end (REQ-061)

    @model_validator(mode="after")
    def _window_is_ordered(self) -> WatchEntry:
        if self.active_from and self.expires_at and self.active_from >= self.expires_at:
            msg = "active_from must be before expires_at"
            raise ValueError(msg)
        return self

    @property
    def price_limit(self) -> Decimal:
        """Highest total price that still counts as a hit, rounded to the cent."""
        base = self.max_price if self.max_price is not None else self.msrp
        limit = base * (1 + self.tolerance_pct / 100)
        return limit.quantize(CENT, rounding=ROUND_HALF_UP)

    def is_active(self, now: datetime) -> bool:
        """Inside the active window: from `active_from` (inclusive) to `expires_at`."""
        started = self.active_from is None or self.active_from <= now
        return started and (self.expires_at is None or now < self.expires_at)

    def watches(self, product: Product) -> bool:
        """Whether a product listed in a shop belongs to this entry."""
        target = self.shops.get(product.shop)
        return target is not None and target.matches(product)
