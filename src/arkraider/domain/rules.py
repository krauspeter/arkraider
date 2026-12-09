"""Hit rule (REQ-019, REQ-021, REQ-022, REQ-061, REQ-067 - REQ-069).

An offer is a hit when the watch entry is active, the offer is new and sold by
the shop itself, it can be ordered (in stock or pre-order) and its total price
including shipping is at or below the entry's price limit.

Every decision carries a human-readable reason, so a missed or unexpected alert
can be explained from the log.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from arkraider.domain.models import Availability, Condition, Offer, WatchEntry

ORDERABLE = frozenset({Availability.IN_STOCK, Availability.PREORDER})


@dataclass(frozen=True, slots=True)
class HitDecision:
    is_hit: bool
    reason: str
    is_preorder: bool = False


def evaluate(entry: WatchEntry, offer: Offer, now: datetime) -> HitDecision:
    """Decide whether `offer` is a hit for `entry` at time `now`."""
    if not entry.is_active(now):
        return HitDecision(is_hit=False, reason="watch entry has expired")
    if offer.condition is not Condition.NEW:
        return HitDecision(is_hit=False, reason=f"condition is {offer.condition}, not new")
    if not offer.sold_by_shop:
        return HitDecision(is_hit=False, reason="sold by a marketplace seller")
    if offer.availability not in ORDERABLE:
        return HitDecision(is_hit=False, reason=f"not orderable ({offer.availability})")

    total, limit = offer.total_price, entry.price_limit
    if total > limit:
        return HitDecision(is_hit=False, reason=f"total price {total} € above limit {limit} €")

    preorder = offer.availability is Availability.PREORDER
    kind = "pre-order" if preorder else "in stock"
    return HitDecision(
        is_hit=True,
        reason=f"{kind} at {total} € (limit {limit} €)",
        is_preorder=preorder,
    )
