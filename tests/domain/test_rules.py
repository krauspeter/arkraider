from datetime import timedelta
from decimal import Decimal

import pytest

from arkraider.domain.models import Availability, Condition
from arkraider.domain.rules import evaluate
from tests.domain.factories import NOW, make_entry, make_offer


def test_in_stock_at_msrp_is_a_hit() -> None:
    decision = evaluate(make_entry(), make_offer(), NOW)

    assert decision.is_hit
    assert not decision.is_preorder
    assert decision.reason == "in stock at 1169.00 € (limit 1169.00 €)"


def test_one_cent_above_the_limit_is_no_hit() -> None:
    decision = evaluate(make_entry(), make_offer(price=Decimal("1169.01")), NOW)

    assert not decision.is_hit
    assert "above limit" in decision.reason


def test_shipping_can_push_an_offer_above_the_limit() -> None:
    offer = make_offer(price=Decimal("1165.00"), shipping=Decimal("6.99"))

    assert not evaluate(make_entry(), offer, NOW).is_hit


def test_tolerance_turns_a_slightly_higher_price_into_a_hit() -> None:
    entry = make_entry(tolerance_pct=Decimal(5))

    assert evaluate(entry, make_offer(price=Decimal("1220.00")), NOW).is_hit


def test_preorder_within_the_limit_is_a_flagged_hit() -> None:
    decision = evaluate(make_entry(), make_offer(availability=Availability.PREORDER), NOW)

    assert decision.is_hit
    assert decision.is_preorder
    assert decision.reason.startswith("pre-order")


@pytest.mark.parametrize(
    ("overrides", "reason"),
    [
        ({"availability": Availability.OUT_OF_STOCK}, "not orderable (out_of_stock)"),
        ({"availability": Availability.UNKNOWN}, "not orderable (unknown)"),
        ({"condition": Condition.REFURBISHED}, "condition is refurbished, not new"),
        ({"condition": Condition.USED}, "condition is used, not new"),
        ({"sold_by_shop": False}, "sold by a marketplace seller"),
    ],
)
def test_offers_that_are_never_hits(overrides: dict[str, object], reason: str) -> None:
    decision = evaluate(make_entry(), make_offer(**overrides), NOW)

    assert not decision.is_hit
    assert decision.reason == reason


def test_expired_entry_never_produces_a_hit() -> None:
    entry = make_entry(expires_at=NOW - timedelta(minutes=1))

    decision = evaluate(entry, make_offer(), NOW)

    assert not decision.is_hit
    assert decision.reason == "watch entry has expired"
