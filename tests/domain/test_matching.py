from datetime import timedelta

import pytest
from pydantic import ValidationError

from tests.domain.factories import NOW, make_entry, make_product, make_target

PS5_PRO = "PlayStation 5 Pro 2 TB E-Chassis, Spielkonsole"
PS5_BUNDLE = "PlayStation Pro We Love Gaming Edge Bundle 2, Spielkonsole"


class TestShopTarget:
    def test_without_filters_every_listed_product_matches(self) -> None:
        assert make_target().matches(make_product(name=PS5_BUNDLE))

    def test_include_keywords_must_all_appear(self) -> None:
        target = make_target(include=["playstation 5", "pro"])

        assert target.matches(make_product(name=PS5_PRO))
        assert not target.matches(make_product(name=PS5_BUNDLE))

    def test_exclude_keywords_reject_a_product(self) -> None:
        target = make_target(exclude=["Bundle"])

        assert target.matches(make_product(name=PS5_PRO))
        assert not target.matches(make_product(name=PS5_BUNDLE))

    def test_keywords_ignore_case_and_extra_whitespace(self) -> None:
        target = make_target(include=["PLAYSTATION   5  PRO"])

        assert target.matches(make_product(name="playstation 5 pro digital"))

    def test_product_ids_restrict_to_listed_articles(self) -> None:
        target = make_target(product_ids=["100160951"])

        assert target.matches(make_product(product_id="100160951"))
        assert not target.matches(make_product(product_id="100225848"))

    def test_at_least_one_category_page_is_required(self) -> None:
        with pytest.raises(ValidationError):
            make_target(category_urls=[])


class TestWatchEntryShops:
    def test_entry_needs_at_least_one_shop(self) -> None:
        with pytest.raises(ValidationError):
            make_entry(shops={})

    def test_shop_key_must_be_a_slug(self) -> None:
        with pytest.raises(ValidationError):
            make_entry(shops={"Alternate DE": make_target()})

    def test_entry_watches_matching_products_of_its_shops(self) -> None:
        entry = make_entry(shops={"alternate": make_target(exclude=["bundle"])})

        assert entry.watches(make_product(name=PS5_PRO))
        assert not entry.watches(make_product(name=PS5_BUNDLE))
        assert not entry.watches(make_product(name=PS5_PRO, shop="other-shop"))


class TestActiveWindow:
    def test_entry_becomes_active_at_active_from(self) -> None:
        entry = make_entry(active_from=NOW)

        assert not entry.is_active(NOW - timedelta(seconds=1))
        assert entry.is_active(NOW)

    def test_window_must_be_ordered(self) -> None:
        with pytest.raises(ValidationError, match="active_from must be before expires_at"):
            make_entry(active_from=NOW, expires_at=NOW)
