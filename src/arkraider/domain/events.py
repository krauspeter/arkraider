"""Domain events and state-change detection (REQ-021, REQ-070, REQ-105, REQ-114).

The monitor keeps the last known `OfferState` per (watch entry, shop, product).
Each new observation is compared with it; every difference becomes an `Event`.
Events are append-only history (REQ-114) and the input for alerts.
"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from enum import StrEnum

from pydantic import BaseModel, ConfigDict

from arkraider.domain.models import Availability, Offer, UtcDatetime, WatchEntry
from arkraider.domain.rules import evaluate


class EventKind(StrEnum):
    FIRST_SEEN = "first_seen"
    PRICE_CHANGED = "price_changed"
    AVAILABILITY_CHANGED = "availability_changed"
    BACK_IN_STOCK = "back_in_stock"
    PREORDER_OPENED = "preorder_opened"
    HIT = "hit"
    HEARTBEAT = "heartbeat"
    """Unchanged, still observed - written hourly so history has no silent gaps (REQ-106)."""


# Transitions that count as "back in stock". UNKNOWN is left out on purpose:
# UNKNOWN -> IN_STOCK is usually a parser hiccup, not a restock.
_WAS_UNAVAILABLE = frozenset({Availability.OUT_OF_STOCK, Availability.PREORDER})


class Event(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    kind: EventKind
    entry_id: str
    offer: Offer
    occurred_at: UtcDatetime
    reason: str
    previous_total_price: Decimal | None = None
    previous_availability: Availability | None = None

    @property
    def shop(self) -> str:
        return self.offer.product.shop

    @property
    def product_id(self) -> str:
        return self.offer.product.product_id


class OfferState(BaseModel):
    """What we remember about an offer between two observations."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    availability: Availability
    total_price: Decimal
    is_hit: bool


def detect_changes(
    entry: WatchEntry,
    previous: OfferState | None,
    offer: Offer,
    now: datetime,
) -> tuple[OfferState, list[Event]]:
    """Compare a new observation with the previous state.

    Returns the new state to remember and the events in a stable order.
    A HIT is only emitted when an offer *becomes* a hit, never while it stays
    one - that is the first half of duplicate suppression (REQ-075).
    """
    decision = evaluate(entry, offer, now)
    current = OfferState(
        availability=offer.availability,
        total_price=offer.total_price,
        is_hit=decision.is_hit,
    )

    def event(kind: EventKind, reason: str) -> Event:
        return Event(
            kind=kind,
            entry_id=entry.id,
            offer=offer,
            occurred_at=now,
            reason=reason,
            previous_total_price=previous.total_price if previous else None,
            previous_availability=previous.availability if previous else None,
        )

    if previous is None:
        events = [event(EventKind.FIRST_SEEN, "first observation")]
        if decision.is_hit:
            events.append(event(EventKind.HIT, decision.reason))
        return current, events

    events = []
    if current.total_price != previous.total_price:
        events.append(
            event(
                EventKind.PRICE_CHANGED,
                f"total price {previous.total_price} € -> {current.total_price} €",
            )
        )
    if current.availability is not previous.availability:
        events.append(
            event(
                EventKind.AVAILABILITY_CHANGED,
                f"{previous.availability} -> {current.availability}",
            )
        )
        if current.availability is Availability.IN_STOCK and (
            previous.availability in _WAS_UNAVAILABLE
        ):
            events.append(event(EventKind.BACK_IN_STOCK, f"was {previous.availability}"))
        if current.availability is Availability.PREORDER:
            events.append(event(EventKind.PREORDER_OPENED, "pre-orders are open"))
    if decision.is_hit and not previous.is_hit:
        events.append(event(EventKind.HIT, decision.reason))
    return current, events
