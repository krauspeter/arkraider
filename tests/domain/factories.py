"""Small builders so each test only states what matters to it."""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from arkraider.domain.models import Availability, Offer, Product, ShopTarget, WatchEntry

NOW = datetime(2026, 12, 9, 10, 0, tzinfo=UTC)
EAN_RTX_5060_TI = "4711387994306"  # real EAN from an Alternate product page


def make_product(**overrides: Any) -> Product:
    fields: dict[str, Any] = {
        "shop": "alternate",
        "product_id": "100124310",
        "name": "ASUS GeForce RTX 5080",
        "url": "https://www.alternate.de/html/product/100124310",
        "ean": EAN_RTX_5060_TI,
    }
    fields.update(overrides)
    return Product(**fields)


def make_offer(**overrides: Any) -> Offer:
    fields: dict[str, Any] = {
        "product": make_product(),
        "price": Decimal("1169.00"),
        "shipping": Decimal("0.00"),
        "availability": Availability.IN_STOCK,
        "observed_at": NOW,
    }
    fields.update(overrides)
    return Offer(**fields)


def make_target(**overrides: Any) -> ShopTarget:
    fields: dict[str, Any] = {
        "category_urls": ["https://www.alternate.de/Grafikkarten/NVIDIA-Grafikkarten/RTX-5080"]
    }
    fields.update(overrides)
    return ShopTarget(**fields)


def make_entry(**overrides: Any) -> WatchEntry:
    fields: dict[str, Any] = {
        "id": "rtx-5080",
        "name": "RTX 5080",
        "msrp": Decimal("1169.00"),
        "shops": {"alternate": make_target()},
    }
    fields.update(overrides)
    return WatchEntry(**fields)
