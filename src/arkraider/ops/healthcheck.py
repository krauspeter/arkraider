"""External uptime check (REQ-159).

After every scheduler round the Healthchecks.io URL is pinged, at most once per
minute. If the pings stop - host down, container crashed, loop stuck - Healthchecks.io
raises the alert. A failing ping is logged and never stops the monitor.
"""

from __future__ import annotations

from datetime import datetime, timedelta

import httpx

from arkraider.domain.clock import Clock
from arkraider.monitor.messages import RoundCompleted
from arkraider.ops.logs import get_logger

MIN_INTERVAL = timedelta(minutes=1)
PING_TIMEOUT = httpx.Timeout(10.0)

log = get_logger(component="healthcheck")


class HealthcheckPinger:
    def __init__(
        self,
        url: str,
        http: httpx.AsyncClient,
        clock: Clock,
        *,
        min_interval: timedelta = MIN_INTERVAL,
    ) -> None:
        self._url = url
        self._http = http
        self._clock = clock
        self._min_interval = min_interval
        self._last: datetime | None = None

    async def on_round(self, _done: RoundCompleted) -> None:
        now = self._clock.now()
        if self._last is not None and now - self._last < self._min_interval:
            return
        self._last = now
        await self.ping()

    async def ping(self) -> bool:
        """Ping once; True on success. Never raises."""
        # The URL identifies the check and is treated as a secret: it is never logged.
        try:
            response = await self._http.get(self._url, timeout=PING_TIMEOUT)
        except httpx.HTTPError as exc:
            log.warning("healthcheck_ping_failed", error=type(exc).__name__)
            return False
        if response.is_error:
            log.warning("healthcheck_ping_failed", error=f"HTTP {response.status_code}")
            return False
        return True
