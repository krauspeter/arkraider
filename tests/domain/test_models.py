from datetime import UTC, datetime, timedelta, timezone
from decimal import Decimal

import pytest
from pydantic import ValidationError

from tests.domain.factories import NOW, make_entry, make_offer, make_product


class TestGtin:
    @pytest.mark.parametrize("ean", ["4711387994306", "96385074", "036000291452"])
    def test_valid_gtins_are_accepted(self, ean: str) -> None:
        assert make_product(ean=ean).ean == ean

    @pytest.mark.parametrize(
        "ean",
        [
            "4711387994307",  # wrong check digit
            "47113879943",  # wrong length
            "47113879943AB",  # not digits
        ],
    )
    def test_invalid_gtins_are_rejected(self, ean: str) -> None:
        with pytest.raises(ValidationError):
            make_product(ean=ean)

    def test_ean_is_optional(self) -> None:
        assert make_product(ean=None).ean is None


class TestTimestamps:
    def test_naive_timestamp_is_rejected(self) -> None:
        with pytest.raises(ValidationError, match="timezone-aware"):
            make_offer(observed_at=datetime(2026, 12, 9, 10, 0))

    def test_other_timezones_are_normalised_to_utc(self) -> None:
        berlin = timezone(timedelta(hours=1))
        offer = make_offer(observed_at=datetime(2026, 12, 9, 11, 0, tzinfo=berlin))

        assert offer.observed_at == NOW
        assert offer.observed_at.tzinfo is UTC


class TestOffer:
    def test_total_price_includes_shipping(self) -> None:
        offer = make_offer(price=Decimal("999.00"), shipping=Decimal("6.99"))

        assert offer.total_price == Decimal("1005.99")

    def test_unknown_shipping_counts_as_zero(self) -> None:
        assert make_offer(price=Decimal("999.00"), shipping=None).total_price == Decimal("999.00")

    def test_only_euro_is_accepted(self) -> None:
        with pytest.raises(ValidationError):
            make_offer(currency="USD")

    def test_negative_price_is_rejected(self) -> None:
        with pytest.raises(ValidationError):
            make_offer(price=Decimal("-1"))

    def test_offers_are_immutable(self) -> None:
        offer = make_offer()
        with pytest.raises(ValidationError):
            offer.price = Decimal(1)  # type: ignore[misc]

    def test_unknown_fields_are_rejected(self) -> None:
        with pytest.raises(ValidationError):
            make_offer(colour="black")


class TestWatchEntry:
    def test_price_limit_defaults_to_msrp(self) -> None:
        assert make_entry(msrp=Decimal("1169.00")).price_limit == Decimal("1169.00")

    def test_max_price_overrides_msrp(self) -> None:
        entry = make_entry(msrp=Decimal("1169.00"), max_price=Decimal("1100.00"))

        assert entry.price_limit == Decimal("1100.00")

    def test_tolerance_is_added_and_rounded_to_cents(self) -> None:
        entry = make_entry(msrp=Decimal("1169.00"), tolerance_pct=Decimal("2.5"))

        assert entry.price_limit == Decimal("1198.23")  # 1169 * 1.025 = 1198.225

    @pytest.mark.parametrize("tolerance", [Decimal("-1"), Decimal("101")])
    def test_tolerance_must_be_a_percentage(self, tolerance: Decimal) -> None:
        with pytest.raises(ValidationError):
            make_entry(tolerance_pct=tolerance)

    @pytest.mark.parametrize("entry_id", ["RTX 5080", "-rtx", "rtx_5080", ""])
    def test_id_must_be_a_slug(self, entry_id: str) -> None:
        with pytest.raises(ValidationError):
            make_entry(id=entry_id)

    def test_entry_without_expiry_is_always_active(self) -> None:
        assert make_entry().is_active(NOW + timedelta(days=3650))

    def test_entry_is_inactive_from_its_expiry_on(self) -> None:
        entry = make_entry(expires_at=NOW)

        assert entry.is_active(NOW - timedelta(seconds=1))
        assert not entry.is_active(NOW)
