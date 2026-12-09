"""Health endpoint (REQ-150, REQ-158, REQ-182).

A tiny HTTP server on asyncio streams - no web framework for one route.
`GET /health` answers 200 while the scheduler loop completes rounds, and 503 when
the last round is older than `max_age` (or none came within `max_age` of the start).
Docker's healthcheck and, later, the heimserver Grafana read it. It is bound to
localhost by default; Compose publishes it on the LAN only, never on all interfaces.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
from datetime import datetime, timedelta

from arkraider.domain.clock import Clock
from arkraider.monitor.messages import RoundCompleted

READ_TIMEOUT = 5.0
MAX_HEADER_LINES = 100


class HealthState:
    def __init__(self, clock: Clock, max_age: timedelta) -> None:
        self._clock = clock
        self._max_age = max_age
        self.started_at = clock.now()
        self.last_round: datetime | None = None

    async def on_round(self, done: RoundCompleted) -> None:
        self.last_round = done.finished_at

    def report(self) -> tuple[bool, dict[str, object]]:
        now = self._clock.now()
        since = self.last_round or self.started_at
        ok = now - since <= self._max_age
        return ok, {
            "status": "ok" if ok else "stale",
            "last_round": self.last_round.isoformat() if self.last_round else None,
            "started_at": self.started_at.isoformat(),
            "max_age_seconds": int(self._max_age.total_seconds()),
        }


async def start_health_server(state: HealthState, host: str, port: int) -> asyncio.Server:
    """Start serving; close the returned server to stop."""

    async def handle(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            status, body = await _respond(state, reader)
            payload = json.dumps(body).encode()
            writer.write(
                f"HTTP/1.1 {status}\r\nContent-Type: application/json\r\n"
                f"Content-Length: {len(payload)}\r\nConnection: close\r\n\r\n".encode()
                + payload
            )
            await writer.drain()
        except (TimeoutError, ConnectionError, ValueError):
            pass  # a broken or slow client is not our problem
        finally:
            writer.close()
            with contextlib.suppress(ConnectionError):
                await writer.wait_closed()

    return await asyncio.start_server(handle, host, port)


async def _respond(state: HealthState, reader: asyncio.StreamReader) -> tuple[str, object]:
    request = await asyncio.wait_for(reader.readline(), READ_TIMEOUT)
    parts = request.decode("latin-1").split()
    if len(parts) < 2:
        return "400 Bad Request", {"error": "bad request"}
    for _ in range(MAX_HEADER_LINES):  # skip the headers
        line = await asyncio.wait_for(reader.readline(), READ_TIMEOUT)
        if line in (b"\r\n", b"\n", b""):
            break
    if parts[0] != "GET":
        return "405 Method Not Allowed", {"error": "method not allowed"}
    if parts[1].split("?", 1)[0] != "/health":
        return "404 Not Found", {"error": "not found"}
    ok, body = state.report()
    return ("200 OK" if ok else "503 Service Unavailable"), body
