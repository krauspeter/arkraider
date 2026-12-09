from collections.abc import AsyncIterator
from datetime import timedelta

import httpx
import pytest
import respx
from httpx import Response
from structlog.testing import capture_logs

from arkraider.domain.clock import FrozenClock
from arkraider.monitor import RoundCompleted
from arkraider.ops.healthcheck import HealthcheckPinger
from tests.domain.factories import NOW

URL = "https://hc-ping.com/secret-uuid"


@pytest.fixture
async def http() -> AsyncIterator[httpx.AsyncClient]:
    async with httpx.AsyncClient() as client:
        yield client


def round_done() -> RoundCompleted:
    return RoundCompleted(started_at=NOW, finished_at=NOW, polled=1, skipped=0, failed=0)


async def test_pings_at_most_once_per_minute(
    http: httpx.AsyncClient, respx_mock: respx.MockRouter
) -> None:
    ping = respx_mock.get(URL).mock(return_value=Response(200, text="OK"))
    clock = FrozenClock(NOW)
    pinger = HealthcheckPinger(URL, http, clock)

    for _ in range(4):  # every 30 s
        await pinger.on_round(round_done())
        clock.advance(timedelta(seconds=30))

    assert ping.call_count == 2


@pytest.mark.parametrize(
    ("response", "error"),
    [
        (Response(500), "HTTP 500"),
        (httpx.ConnectError("no route"), "ConnectError"),
    ],
)
async def test_failure_is_logged_without_the_url(
    http: httpx.AsyncClient,
    respx_mock: respx.MockRouter,
    response: Response | Exception,
    error: str,
) -> None:
    if isinstance(response, Exception):
        respx_mock.get(URL).mock(side_effect=response)
    else:
        respx_mock.get(URL).mock(return_value=response)
    pinger = HealthcheckPinger(URL, http, FrozenClock(NOW))

    with capture_logs() as logs:
        assert await pinger.ping() is False

    assert logs == [
        {
            "event": "healthcheck_ping_failed",
            "component": "healthcheck",
            "error": error,
            "log_level": "warning",
        }
    ]
    assert "secret-uuid" not in str(logs)
