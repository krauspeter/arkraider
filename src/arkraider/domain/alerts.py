"""Which events become alerts, and how often (REQ-070, REQ-075, REQ-076).

Duplicate suppression has two halves:
1. `detect_changes` only emits HIT / BACK_IN_STOCK on a *state change*.
2. `CooldownGate` drops a repeat of the same alert for the same product within the
   cooldown - this catches flapping offers (in stock, out, in again a minute later).
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import datetime, timedelta

from arkraider.domain.events import Event, EventKind

DEFAULT_COOLDOWN = timedelta(minutes=30)

ALERT_KINDS = frozenset({EventKind.HIT, EventKind.BACK_IN_STOCK})

_Key = tuple[str, str, str, EventKind]


def select_alerts(events: Iterable[Event]) -> list[Event]:
    """Keep the events worth a notification.

    If a product is back in stock *and* a hit, only the HIT is kept - one message,
    not two, for the same moment.
    """
    candidates = [e for e in events if e.kind in ALERT_KINDS]
    hits = {(e.entry_id, e.shop, e.product_id) for e in candidates if e.kind is EventKind.HIT}
    return [
        e
        for e in candidates
        if e.kind is EventKind.HIT or (e.entry_id, e.shop, e.product_id) not in hits
    ]


class CooldownGate:
    """Remembers when an alert was last sent per (entry, shop, product, kind)."""

    def __init__(self, cooldown: timedelta = DEFAULT_COOLDOWN) -> None:
        if cooldown < timedelta(0):
            msg = "cooldown must not be negative"
            raise ValueError(msg)
        self._cooldown = cooldown
        self._last_sent: dict[_Key, datetime] = {}

    def allow(self, event: Event) -> bool:
        """True if the alert may be sent now; records it as sent in that case."""
        key = (event.entry_id, event.shop, event.product_id, event.kind)
        last = self._last_sent.get(key)
        if last is not None and event.occurred_at - last < self._cooldown:
            return False
        self._last_sent[key] = event.occurred_at
        return True

    def remember(self, event: Event) -> None:
        """Record an alert sent earlier, e.g. restored from history after a restart."""
        key = (event.entry_id, event.shop, event.product_id, event.kind)
        self._last_sent[key] = max(event.occurred_at, self._last_sent.get(key, event.occurred_at))
