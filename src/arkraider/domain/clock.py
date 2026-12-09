"""Injectable time source (REQ-202).

Domain functions take `now` as a parameter. Services that need the current time
(scheduler, cooldowns) receive a `Clock`, so tests can use `FrozenClock` and move
time forward explicitly instead of sleeping.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Protocol


class Clock(Protocol):
    def now(self) -> datetime:
        """Current time, timezone-aware, in UTC."""
        ...


class SystemClock:
    def now(self) -> datetime:
        return datetime.now(UTC)


class FrozenClock:
    """A clock that only moves when told to - for tests and demo mode."""

    def __init__(self, start: datetime) -> None:
        if start.tzinfo is None:
            msg = "start must be timezone-aware"
            raise ValueError(msg)
        self._now = start.astimezone(UTC)

    def now(self) -> datetime:
        return self._now

    def advance(self, delta: timedelta) -> None:
        if delta < timedelta(0):
            msg = "time cannot move backwards"
            raise ValueError(msg)
        self._now += delta
