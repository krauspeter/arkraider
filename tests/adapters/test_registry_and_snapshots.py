from datetime import timedelta, timezone
from decimal import Decimal
from pathlib import Path

import pytest

from arkraider.adapters import ShopAdapter, adapter_class, registered_shops
from arkraider.adapters.base import ListingItem, load_entry_points, register
from arkraider.adapters.snapshots import save_snapshot
from arkraider.domain.models import Availability, Offer
from tests.domain.factories import NOW, make_product


class TestRegistry:
    def test_builtin_shops(self) -> None:
        assert "alternate" in registered_shops()

    def test_unknown_shop_lists_the_known_ones(self) -> None:
        with pytest.raises(KeyError, match="no adapter for shop 'nope' \\(known: alternate"):
            adapter_class("nope")

    def test_second_adapter_for_the_same_shop_is_rejected(self) -> None:
        class Impostor(ShopAdapter):
            shop = "alternate"

            @classmethod
            def is_product_url(cls, url: str) -> bool:
                return False

            async def fetch_listing(self, category_url: str) -> list[ListingItem]:
                return []

            async def fetch_offer(self, product_url: str) -> Offer:
                raise NotImplementedError

        with pytest.raises(ValueError, match="already registered"):
            register(Impostor)

    def test_entry_points_without_plugins_change_nothing(self) -> None:
        before = registered_shops()
        load_entry_points()

        assert registered_shops() == before


def test_listing_signature_is_price_and_availability() -> None:
    item = ListingItem(
        product=make_product(),
        price=Decimal(1),
        availability=Availability.IN_STOCK,
        observed_at=NOW,
    )

    assert item.signature == (Decimal(1), Availability.IN_STOCK)


class TestSnapshots:
    def test_snapshot_path_and_content(self, tmp_path: Path) -> None:
        berlin = NOW.astimezone(timezone(timedelta(hours=1)))

        path = save_snapshot(tmp_path, "alternate", "Category RTX/5080", "<html/>", berlin)

        assert path == tmp_path / "alternate" / "20261209T100000Z-category-rtx-5080.html"
        assert path.read_text(encoding="utf-8") == "<html/>"

    def test_unusable_label_falls_back(self, tmp_path: Path) -> None:
        path = save_snapshot(tmp_path, "alternate", "///", "x", NOW)

        assert path.name.endswith("-page.html")
