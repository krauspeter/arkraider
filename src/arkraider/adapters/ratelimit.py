"""Per-domain request limits and retry delays (REQ-048, REQ-049, REQ-176).

The cap is a sliding window over the last hour. It can be configured lower than
`HARD_CAP_PER_HOUR`, never higher - the fair-use promise in the README depends on it.
"""

from __future__ import annotations

import asyncio
from collections import defaultdict, deque
from collections.abc import Awaitable, Callable
from datetime import datetime, timedelta

from arkraider.domain.clock import Clock

HARD_CAP_PER_HOUR = 60
WINDOW = timedelta(hours=1)

Sleep = Callable[[float], Awaitable[None]]


class RateLimiter:
    def __init__(
        self,
        clock: Clock,
        *,
        max_per_hour: int = HARD_CAP_PER_HOUR,
        min_interval: timedelta = timedelta(seconds=5),
        sleep: Sleep = asyncio.sleep,
    ) -> None:
        if not 1 <= max_per_hour <= HARD_CAP_PER_HOUR:
            msg = f"max_per_hour must be between 1 and {HARD_CAP_PER_HOUR}"
            raise ValueError(msg)
        self._clock = clock
        self._max = max_per_hour
        self._min_interval = min_interval
        self._sleep = sleep
        self._sent: defaultdict[str, deque[datetime]] = defaultdict(deque)
        self._locks: defaultdict[str, asyncio.Lock] = defaultdict(asyncio.Lock)

    async def acquire(self, domain: str) -> None:
        """Wait until a request to `domain` is allowed, then count it."""
        async with self._locks[domain]:
            while (wait := self._wait_time(domain)) > timedelta(0):
                await self._sleep(wait.total_seconds())
            self._sent[domain].append(self._clock.now())

    def used(self, domain: str) -> int:
        """Requests to `domain` in the last hour."""
        self._forget_old(domain)
        return len(self._sent[domain])

    def _wait_time(self, domain: str) -> timedelta:
        now = self._clock.now()
        self._forget_old(domain)
        sent = self._sent[domain]
        wait = timedelta(0)
        if len(sent) >= self._max:
            wait = sent[0] + WINDOW - now
        if sent:
            wait = max(wait, sent[-1] + self._min_interval - now)
        return wait

    def _forget_old(self, domain: str) -> None:
        sent, cutoff = self._sent[domain], self._clock.now() - WINDOW
        while sent and sent[0] <= cutoff:
            sent.popleft()


def backoff_delay(
    attempt: int,
    *,
    base: timedelta = timedelta(seconds=2),
    cap: timedelta = timedelta(minutes=5),
) -> timedelta:
    """Exponential backoff: 2 s, 4 s, 8 s, ... up to `cap` (attempt counts from 1)."""
    if attempt < 1:
        msg = "attempt counts from 1"
        raise ValueError(msg)
    return min(base * (1 << min(attempt - 1, 20)), cap)  # bounded exponent: no overflow
