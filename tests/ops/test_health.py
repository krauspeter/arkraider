import asyncio
import json
from collections.abc import AsyncIterator
from datetime import timedelta

import pytest

from arkraider.domain.clock import FrozenClock
from arkraider.monitor import RoundCompleted
from arkraider.ops.health import HealthState, start_health_server
from tests.domain.factories import NOW

MAX_AGE = timedelta(minutes=15)


@pytest.fixture
def clock() -> FrozenClock:
    return FrozenClock(NOW)


@pytest.fixture
def state(clock: FrozenClock) -> HealthState:
    return HealthState(clock, MAX_AGE)


@pytest.fixture
async def port(state: HealthState) -> AsyncIterator[int]:
    server = await start_health_server(state, "127.0.0.1", 0)
    yield server.sockets[0].getsockname()[1]
    server.close()
    await server.wait_closed()


async def request(port: int, raw: bytes) -> tuple[int, dict[str, object]]:
    reader, writer = await asyncio.open_connection("127.0.0.1", port)
    writer.write(raw)
    await writer.drain()
    response = await reader.read()
    writer.close()
    await writer.wait_closed()
    head, _, body = response.partition(b"\r\n\r\n")
    status = int(head.split()[1])
    return status, json.loads(body)


def get(path: str) -> bytes:
    return f"GET {path} HTTP/1.1\r\nHost: localhost\r\n\r\n".encode()


def done_at(clock: FrozenClock) -> RoundCompleted:
    now = clock.now()
    return RoundCompleted(started_at=now, finished_at=now, polled=1, skipped=0, failed=0)


class TestHealthState:
    def test_ok_during_start_up(self, state: HealthState, clock: FrozenClock) -> None:
        clock.advance(MAX_AGE)
        assert state.report()[0]

    def test_stale_without_any_round(self, state: HealthState, clock: FrozenClock) -> None:
        clock.advance(MAX_AGE + timedelta(seconds=1))
        ok, body = state.report()
        assert not ok
        assert body["status"] == "stale"
        assert body["last_round"] is None

    async def test_rounds_keep_it_healthy(self, state: HealthState, clock: FrozenClock) -> None:
        clock.advance(timedelta(hours=1))
        await state.on_round(done_at(clock))
        clock.advance(timedelta(minutes=10))

        ok, body = state.report()

        assert ok
        assert body["last_round"] == "2026-12-09T11:00:00+00:00"


class TestServer:
    async def test_health_ok(self, port: int) -> None:
        status, body = await request(port, get("/health"))

        assert status == 200
        assert body["status"] == "ok"
        assert body["max_age_seconds"] == 900

    async def test_stale_is_503(self, port: int, clock: FrozenClock) -> None:
        clock.advance(timedelta(hours=1))

        status, body = await request(port, get("/health?verbose=1"))

        assert status == 503
        assert body["status"] == "stale"

    async def test_unknown_path_and_method(self, port: int) -> None:
        assert (await request(port, get("/metrics")))[0] == 404
        assert (await request(port, b"POST /health HTTP/1.1\r\n\r\n"))[0] == 405
        assert (await request(port, b"\r\n"))[0] == 400

    async def test_client_that_hangs_up_does_not_break_the_server(self, port: int) -> None:
        _, writer = await asyncio.open_connection("127.0.0.1", port)
        writer.close()
        await writer.wait_closed()

        assert (await request(port, get("/health")))[0] == 200
