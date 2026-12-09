from decimal import Decimal

import pytest

from arkraider.domain.events import Event, EventKind, OfferState, detect_changes
from arkraider.domain.models import Availability
from tests.domain.factories import NOW, make_entry, make_offer


def state(
    availability: Availability = Availability.OUT_OF_STOCK,
    total_price: str = "1169.00",
    *,
    is_hit: bool = False,
) -> OfferState:
    return OfferState(availability=availability, total_price=Decimal(total_price), is_hit=is_hit)


def kinds(events: list[Event]) -> list[EventKind]:
    return [e.kind for e in events]


class TestFirstObservation:
    def test_first_observation_is_recorded(self) -> None:
        offer = make_offer(availability=Availability.OUT_OF_STOCK)

        new_state, events = detect_changes(make_entry(), None, offer, NOW)

        assert kinds(events) == [EventKind.FIRST_SEEN]
        assert new_state == state(Availability.OUT_OF_STOCK, "1169.00", is_hit=False)

    def test_first_observation_that_is_a_hit_alerts_immediately(self) -> None:
        _, events = detect_changes(make_entry(), None, make_offer(), NOW)

        assert kinds(events) == [EventKind.FIRST_SEEN, EventKind.HIT]


class TestTransitions:
    def test_restock_at_msrp_gives_back_in_stock_and_hit(self) -> None:
        _, events = detect_changes(make_entry(), state(), make_offer(), NOW)

        assert kinds(events) == [
            EventKind.AVAILABILITY_CHANGED,
            EventKind.BACK_IN_STOCK,
            EventKind.HIT,
        ]
        hit = events[-1]
        assert hit.previous_availability is Availability.OUT_OF_STOCK
        assert hit.entry_id == "rtx-5080"
        assert hit.shop == "alternate"
        assert hit.occurred_at == NOW

    def test_restock_above_the_limit_is_back_in_stock_without_hit(self) -> None:
        offer = make_offer(price=Decimal("1499.00"))

        _, events = detect_changes(make_entry(), state(total_price="1499.00"), offer, NOW)

        assert kinds(events) == [EventKind.AVAILABILITY_CHANGED, EventKind.BACK_IN_STOCK]

    def test_unknown_to_in_stock_is_not_a_restock(self) -> None:
        previous = state(Availability.UNKNOWN, "1499.00")
        offer = make_offer(price=Decimal("1499.00"))

        _, events = detect_changes(make_entry(), previous, offer, NOW)

        assert kinds(events) == [EventKind.AVAILABILITY_CHANGED]

    def test_preorder_opening_is_flagged(self) -> None:
        offer = make_offer(availability=Availability.PREORDER, price=Decimal("1499.00"))

        _, events = detect_changes(make_entry(), state(total_price="1499.00"), offer, NOW)

        assert kinds(events) == [EventKind.AVAILABILITY_CHANGED, EventKind.PREORDER_OPENED]

    def test_release_after_preorder_counts_as_back_in_stock(self) -> None:
        previous = state(Availability.PREORDER, "1499.00")
        offer = make_offer(price=Decimal("1499.00"))

        _, events = detect_changes(make_entry(), previous, offer, NOW)

        assert EventKind.BACK_IN_STOCK in kinds(events)

    def test_price_drop_into_the_limit_is_a_hit(self) -> None:
        previous = state(Availability.IN_STOCK, "1299.00")

        _, events = detect_changes(make_entry(), previous, make_offer(), NOW)

        assert kinds(events) == [EventKind.PRICE_CHANGED, EventKind.HIT]
        assert events[0].previous_total_price == Decimal("1299.00")
        assert events[0].reason == "total price 1299.00 € -> 1169.00 €"

    def test_price_rise_out_of_the_limit_is_only_a_price_change(self) -> None:
        previous = state(Availability.IN_STOCK, "1169.00", is_hit=True)
        offer = make_offer(price=Decimal("1199.00"))

        new_state, events = detect_changes(make_entry(), previous, offer, NOW)

        assert kinds(events) == [EventKind.PRICE_CHANGED]
        assert not new_state.is_hit


class TestDuplicateSuppression:
    def test_unchanged_offer_produces_no_events(self) -> None:
        offer = make_offer(availability=Availability.OUT_OF_STOCK)
        previous = state(Availability.OUT_OF_STOCK, "1169.00")

        _, events = detect_changes(make_entry(), previous, offer, NOW)

        assert events == []

    def test_a_hit_is_reported_once_while_it_lasts(self) -> None:
        previous = state(Availability.IN_STOCK, "1169.00", is_hit=True)

        _, events = detect_changes(make_entry(), previous, make_offer(), NOW)

        assert events == []

    @pytest.mark.parametrize("price", ["1169.00", "1150.00"])
    def test_cheaper_price_during_a_hit_is_no_new_hit(self, price: str) -> None:
        previous = state(Availability.IN_STOCK, "1169.00", is_hit=True)

        _, events = detect_changes(make_entry(), previous, make_offer(price=Decimal(price)), NOW)

        assert EventKind.HIT not in kinds(events)
