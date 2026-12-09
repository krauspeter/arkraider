from datetime import timedelta

import httpx
import pytest
import respx
from httpx import Response

from arkraider.adapters import BotProtectionError, FetchError, RobotsDisallowedError
from arkraider.adapters.http import USER_AGENT, PoliteClient
from tests.adapters.conftest import FakeSleep

SITE = "https://shop.example"
ROBOTS = f"{SITE}/robots.txt"
PAGE = f"{SITE}/category/gpus"


@pytest.fixture
def allow_all(respx_mock: respx.MockRouter) -> respx.Route:
    return respx_mock.get(ROBOTS).mock(return_value=Response(200, text="User-agent: *\nAllow: /\n"))


@pytest.mark.usefixtures("allow_all")
async def test_sends_honest_user_agent(client: PoliteClient, respx_mock: respx.MockRouter) -> None:
    route = respx_mock.get(PAGE).mock(return_value=Response(200, text="ok"))

    assert await client.get_text(PAGE) == "ok"
    assert route.calls.last.request.headers["User-Agent"] == USER_AGENT
    assert "github.com/krauspeter/arkraider" in USER_AGENT


async def test_robots_disallow_is_respected(
    client: PoliteClient, respx_mock: respx.MockRouter
) -> None:
    respx_mock.get(ROBOTS).mock(
        return_value=Response(200, text="User-agent: *\nDisallow: /category/\n")
    )
    page = respx_mock.get(PAGE)

    with pytest.raises(RobotsDisallowedError):
        await client.get_text(PAGE)
    assert not page.called


async def test_missing_robots_allows_everything(
    client: PoliteClient, respx_mock: respx.MockRouter
) -> None:
    respx_mock.get(ROBOTS).mock(return_value=Response(404))
    respx_mock.get(PAGE).mock(return_value=Response(200, text="ok"))

    assert await client.get_text(PAGE) == "ok"


async def test_unreachable_robots_blocks_the_request(
    client: PoliteClient, respx_mock: respx.MockRouter
) -> None:
    respx_mock.get(ROBOTS).mock(return_value=Response(503))
    page = respx_mock.get(PAGE)

    with pytest.raises(FetchError, match=r"robots\.txt"):
        await client.get_text(PAGE)
    assert not page.called


async def test_robots_is_cached_for_a_day(
    client: PoliteClient, allow_all: respx.Route, respx_mock: respx.MockRouter, sleep: FakeSleep
) -> None:
    respx_mock.get(PAGE).mock(return_value=Response(200, text="ok"))

    await client.get_text(PAGE)
    await client.get_text(PAGE)
    assert allow_all.call_count == 1

    sleep.clock.advance(timedelta(hours=24))
    await client.get_text(PAGE)
    assert allow_all.call_count == 2


@pytest.mark.usefixtures("allow_all")
async def test_server_errors_are_retried_with_backoff(
    client: PoliteClient, respx_mock: respx.MockRouter, sleep: FakeSleep
) -> None:
    respx_mock.get(PAGE).mock(
        side_effect=[Response(502), httpx.ConnectTimeout("slow"), Response(200, text="ok")]
    )

    assert await client.get_text(PAGE) == "ok"
    assert [s for s in sleep.calls if s in (2.0, 4.0)] == [2.0, 4.0]


@pytest.mark.usefixtures("allow_all")
async def test_gives_up_after_max_attempts(
    client: PoliteClient, respx_mock: respx.MockRouter
) -> None:
    route = respx_mock.get(PAGE).mock(return_value=Response(500))

    with pytest.raises(FetchError, match="gave up after 3 attempts: HTTP 500"):
        await client.get_text(PAGE)
    assert route.call_count == 3


@pytest.mark.usefixtures("allow_all")
async def test_retry_after_header_is_honoured(
    client: PoliteClient, respx_mock: respx.MockRouter, sleep: FakeSleep
) -> None:
    respx_mock.get(PAGE).mock(
        side_effect=[Response(503, headers={"Retry-After": "120"}), Response(200, text="ok")]
    )

    await client.get_text(PAGE)

    assert 120.0 in sleep.calls


@pytest.mark.usefixtures("allow_all")
async def test_retry_after_as_http_date(
    client: PoliteClient, respx_mock: respx.MockRouter, sleep: FakeSleep
) -> None:
    respx_mock.get(PAGE).mock(
        side_effect=[
            Response(503, headers={"Retry-After": "Wed, 09 Dec 2026 10:10:00 GMT"}),
            Response(503, headers={"Retry-After": "not a date"}),
            Response(200, text="ok"),
        ]
    )

    await client.get_text(PAGE)

    assert any(s >= 500 for s in sleep.calls)  # ~10 minutes until the given time


@pytest.mark.usefixtures("allow_all")
async def test_client_errors_are_not_retried(
    client: PoliteClient, respx_mock: respx.MockRouter
) -> None:
    route = respx_mock.get(PAGE).mock(return_value=Response(404))

    with pytest.raises(FetchError, match="HTTP 404"):
        await client.get_text(PAGE)
    assert route.call_count == 1


@pytest.mark.usefixtures("allow_all")
@pytest.mark.parametrize(
    "response",
    [
        Response(403, text="<html><title>Just a moment...</title><div id=challenge-platform>"),
        Response(503, text="<script src='/cdn-cgi/challenge-platform/h/b'></script>"),
        Response(200, headers={"cf-mitigated": "challenge"}, text="<html></html>"),
        Response(429, text="Too Many Requests"),
        Response(403, text="<div class='g-recaptcha'></div>"),
    ],
)
async def test_bot_protection_stops_immediately(
    client: PoliteClient, respx_mock: respx.MockRouter, response: Response
) -> None:
    route = respx_mock.get(PAGE).mock(return_value=response)

    with pytest.raises(BotProtectionError):
        await client.get_text(PAGE)
    assert route.call_count == 1


@pytest.mark.usefixtures("allow_all")
async def test_plain_403_is_a_fetch_error_not_bot_protection(
    client: PoliteClient, respx_mock: respx.MockRouter
) -> None:
    respx_mock.get(PAGE).mock(return_value=Response(403, text="Forbidden"))

    with pytest.raises(FetchError, match="HTTP 403"):
        await client.get_text(PAGE)


@pytest.mark.usefixtures("allow_all")
async def test_requests_wait_for_the_rate_limiter(
    client: PoliteClient, respx_mock: respx.MockRouter, sleep: FakeSleep
) -> None:
    respx_mock.get(PAGE).mock(return_value=Response(200, text="ok"))

    await client.get_text(PAGE)
    await client.get_text(PAGE)

    assert sleep.calls  # min interval between requests to the same domain
