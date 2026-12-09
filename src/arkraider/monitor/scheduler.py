"""asyncio scheduling loop (REQ-045, REQ-143).

Every category page is polled every `interval` (default 2 min). A shop that hit bot
protection is polled more slowly (`AdapterHealth.slowdown`); a paused shop is
skipped until its pause ends. Requests to one shop are spaced out by the rate
limiter, so pages run one after another rather than in parallel.
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta

from arkraider.adapters.ratelimit import Sleep
from arkraider.domain.clock import Clock
from arkraider.monitor.bus import EventBus
from arkraider.monitor.messages import RoundCompleted
from arkraider.monitor.monitor import Monitor, Page, PollResult

DEFAULT_INTERVAL = timedelta(minutes=2)
MAX_IDLE = timedelta(minutes=1)
"""Wake up at least this often, so new or expired watch entries are noticed."""


class Scheduler:
    def __init__(
        self,
        monitor: Monitor,
        bus: EventBus,
        clock: Clock,
        *,
        interval: timedelta = DEFAULT_INTERVAL,
        sleep: Sleep = asyncio.sleep,
    ) -> None:
        self._monitor = monitor
        self._bus = bus
        self._clock = clock
        self._interval = interval
        self._sleep = sleep
        self._next_due: dict[Page, datetime] = {}

    async def run_once(self) -> datetime:
        """Poll every page that is due; return when the next one is due."""
        started = self._clock.now()
        pages = self._monitor.pages()
        self._next_due = {page: self._next_due.get(page, started) for page in pages}

        counts = dict.fromkeys(PollResult, 0)
        for page in pages:
            if self._next_due[page] > started:
                continue
            shop, url = page
            result = await self._monitor.poll_page(shop, url)
            counts[result] += 1
            slowdown = self._monitor.health(shop).slowdown
            self._next_due[page] = self._clock.now() + self._interval * slowdown

        if sum(counts.values()):
            await self._bus.publish(
                RoundCompleted(
                    started_at=started,
                    finished_at=self._clock.now(),
                    polled=counts[PollResult.OK],
                    skipped=counts[PollResult.SKIPPED],
                    failed=counts[PollResult.FAILED],
                )
            )
        return min(self._next_due.values(), default=self._clock.now() + MAX_IDLE)

    async def run_forever(self, stop: asyncio.Event) -> None:
        """Run rounds until `stop` is set (checked between rounds)."""
        while not stop.is_set():
            next_due = await self.run_once()
            wait = min(max(next_due - self._clock.now(), timedelta(0)), MAX_IDLE)
            if wait and not stop.is_set():
                await self._sleep(wait.total_seconds())
