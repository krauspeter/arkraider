"""Adapter health: pause, slow down, recover (REQ-036, REQ-049, REQ-177).

One `AdapterHealth` per shop. The scheduler asks `is_paused(now)` before polling
and reports every outcome. Each method returns a `HealthChange` when something
happened that the owner should hear about (system alert, ADR-0004), else `None`.

- Bot protection: pause 30 min, doubling on repeats up to 24 h, and poll more
  slowly afterwards (interval x2, up to x8). Never bypassed (ADR-0002).
- Parser error: the layout changed; pause 6 h - a human has to look.
- Other failures: alert once after 5 in a row, keep trying with backoff.
- Success: clears failures; after 30 calm successes the slowdown is halved.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum

MAX_SLOWDOWN = 8
CALM_SUCCESSES = 30


class HealthKind(StrEnum):
    PAUSED = "paused"
    FAILING = "failing"
    RECOVERED = "recovered"


@dataclass(frozen=True, slots=True)
class HealthChange:
    shop: str
    kind: HealthKind
    reason: str
    at: datetime
    until: datetime | None = None


class AdapterHealth:
    def __init__(
        self,
        shop: str,
        *,
        bot_pause: timedelta = timedelta(minutes=30),
        parser_pause: timedelta = timedelta(hours=6),
        max_pause: timedelta = timedelta(hours=24),
        failure_threshold: int = 5,
    ) -> None:
        self.shop = shop
        self._bot_pause = bot_pause
        self._parser_pause = parser_pause
        self._max_pause = max_pause
        self._failure_threshold = failure_threshold

        self.slowdown = 1
        """Multiplier for the poll interval; grows after bot protection."""
        self.paused_until: datetime | None = None
        self._bot_strikes = 0
        self._failures = 0
        self._calm = 0
        self._troubled = False  # an alert went out that a later success should resolve

    def is_paused(self, now: datetime) -> bool:
        return self.paused_until is not None and now < self.paused_until

    def record_bot_protection(self, now: datetime, detail: str) -> HealthChange:
        self._bot_strikes += 1
        pause = min(self._bot_pause * (1 << min(self._bot_strikes - 1, 10)), self._max_pause)
        self.slowdown = min(self.slowdown * 2, MAX_SLOWDOWN)
        return self._pause(now, pause, f"bot protection: {detail}")

    def record_parser_error(self, now: datetime, detail: str) -> HealthChange:
        return self._pause(now, self._parser_pause, f"parser error: {detail}")

    def record_failure(self, now: datetime, detail: str) -> HealthChange | None:
        self._failures += 1
        self._calm = 0
        if self._failures != self._failure_threshold:
            return None
        self._troubled = True
        reason = f"{self._failures} failures in a row, last: {detail}"
        return HealthChange(self.shop, HealthKind.FAILING, reason, now)

    def record_success(self, now: datetime) -> HealthChange | None:
        self._failures = 0
        self._bot_strikes = 0
        self.paused_until = None
        self._calm += 1
        if self.slowdown > 1 and self._calm >= CALM_SUCCESSES:
            self.slowdown //= 2
            self._calm = 0
        if not self._troubled:
            return None
        self._troubled = False
        return HealthChange(self.shop, HealthKind.RECOVERED, "requests succeed again", now)

    def _pause(self, now: datetime, pause: timedelta, reason: str) -> HealthChange:
        self.paused_until = now + pause
        self._calm = 0
        self._troubled = True
        return HealthChange(self.shop, HealthKind.PAUSED, reason, now, until=self.paused_until)
