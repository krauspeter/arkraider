import json
import logging
from collections.abc import AsyncIterator
from datetime import timedelta

import httpx
import pytest
import respx
from httpx import Response
from pydantic import SecretStr

from arkraider.adapters.health import HealthChange, HealthKind
from arkraider.domain.clock import FrozenClock
from arkraider.domain.events import Event, EventKind
from arkraider.monitor import Alert, AlertDelivered, EventBus
from arkraider.notifiers import TelegramError, TelegramNotifier, subscribe_notifier
from arkraider.notifiers.telegram import send_test_message
from tests.adapters.conftest import FakeSleep
from tests.domain.factories import NOW, make_entry, make_offer

TOKEN = "123456:SECRET-token"  # noqa: S105 - a fake
URL = f"https://api.telegram.org/bot{TOKEN}/sendMessage"
OK = Response(200, json={"ok": True, "result": {"message_id": 1}})


@pytest.fixture
async def notifier(sleep: FakeSleep) -> AsyncIterator[TelegramNotifier]:
    async with httpx.AsyncClient() as http:
        yield TelegramNotifier(http, SecretStr(TOKEN), "42", sleep=sleep)


def hit() -> Alert:
    event = Event(
        kind=EventKind.HIT, entry_id="rtx-5080", offer=make_offer(), occurred_at=NOW, reason="t"
    )
    return Alert(entry=make_entry(), event=event)


async def test_sends_html_message_to_the_chat(
    notifier: TelegramNotifier, respx_mock: respx.MockRouter
) -> None:
    route = respx_mock.post(URL).mock(return_value=OK)

    await notifier.notify_alert(hit())

    body = json.loads(route.calls.last.request.content)
    assert body["chat_id"] == "42"
    assert body["parse_mode"] == "HTML"
    assert body["text"].startswith("<b>🎯 HIT</b> · RTX 5080")


async def test_ops_message_has_prefix(
    notifier: TelegramNotifier, respx_mock: respx.MockRouter
) -> None:
    route = respx_mock.post(URL).mock(return_value=OK)

    await notifier.notify_ops(HealthChange("alternate", HealthKind.RECOVERED, "ok", NOW))

    assert json.loads(route.calls.last.request.content)["text"] == "[OPS] alternate recovered: ok"


async def test_429_waits_retry_after_then_succeeds(
    notifier: TelegramNotifier, respx_mock: respx.MockRouter, sleep: FakeSleep
) -> None:
    flood = Response(
        429,
        json={"ok": False, "description": "Too Many Requests", "parameters": {"retry_after": 5}},
    )
    route = respx_mock.post(URL).mock(side_effect=[flood, flood, OK])

    await notifier.send("hi")

    assert route.call_count == 3
    assert sleep.calls == [5.0, 5.0]


async def test_server_errors_and_network_errors_back_off_then_give_up(
    notifier: TelegramNotifier, respx_mock: respx.MockRouter, sleep: FakeSleep
) -> None:
    respx_mock.post(URL).mock(
        side_effect=[
            Response(502, text="Bad Gateway"),
            httpx.ConnectError(f"cannot connect to {URL}"),
            Response(429, json={"ok": False}),  # no retry_after: plain backoff
            Response(500, json={"ok": False, "description": "Internal"}),
        ]
    )

    with pytest.raises(TelegramError, match="giving up: HTTP 500: Internal") as caught:
        await notifier.send("hi")

    assert sleep.calls == [1.0, 2.0, 4.0]
    assert caught.value.__cause__ is None
    assert caught.value.__suppress_context__ or caught.value.__context__ is None


async def test_long_flood_wait_gives_up_at_once(
    notifier: TelegramNotifier, respx_mock: respx.MockRouter, sleep: FakeSleep
) -> None:
    respx_mock.post(URL).mock(
        return_value=Response(429, json={"ok": False, "parameters": {"retry_after": 3600}})
    )

    with pytest.raises(TelegramError, match="HTTP 429"):
        await notifier.send("hi")

    assert sleep.calls == []


@pytest.mark.parametrize(
    ("status", "description"),
    [(400, "Bad Request: can't parse entities"), (401, "Unauthorized")],
)
async def test_client_errors_raise_without_retry(
    notifier: TelegramNotifier,
    respx_mock: respx.MockRouter,
    sleep: FakeSleep,
    status: int,
    description: str,
) -> None:
    route = respx_mock.post(URL).mock(
        return_value=Response(status, json={"ok": False, "description": description})
    )

    with pytest.raises(TelegramError, match=f"rejected the message: HTTP {status}"):
        await notifier.send("hi")

    assert route.call_count == 1
    assert sleep.calls == []


async def test_ok_false_with_200_is_an_error(
    notifier: TelegramNotifier, respx_mock: respx.MockRouter
) -> None:
    respx_mock.post(URL).mock(return_value=Response(200, text="not json"))

    with pytest.raises(TelegramError, match="no description"):
        await notifier.send("hi")


async def test_token_never_appears_in_errors(
    notifier: TelegramNotifier, respx_mock: respx.MockRouter
) -> None:
    respx_mock.post(URL).mock(
        side_effect=[
            httpx.ConnectError(f"cannot connect to {URL}"),
            Response(403, json={"ok": False, "description": f"bad token {TOKEN}"}),
        ]
    )

    with pytest.raises(TelegramError) as caught:
        await notifier.send("hi")

    assert TOKEN not in str(caught.value)
    assert TOKEN not in repr(caught.value)
    assert "bad token ***" in str(caught.value)


async def test_token_is_masked_in_the_httpx_request_log(
    notifier: TelegramNotifier, respx_mock: respx.MockRouter, caplog: pytest.LogCaptureFixture
) -> None:
    respx_mock.post(URL).mock(return_value=OK)

    with caplog.at_level(logging.INFO, logger="httpx"):
        logging.getLogger("httpx").info("HTTP Request: POST %s", URL)
        await notifier.send("hi")

    assert caplog.records
    assert all(TOKEN not in record.getMessage() for record in caplog.records)
    assert "/bot***/sendMessage" in caplog.text


async def test_send_test_message(respx_mock: respx.MockRouter) -> None:
    route = respx_mock.post(URL).mock(return_value=OK)

    await send_test_message(SecretStr(TOKEN), "42")

    assert "test message" in json.loads(route.calls.last.request.content)["text"]


class TestSubscribe:
    async def test_delivery_is_published_after_sending(
        self, notifier: TelegramNotifier, respx_mock: respx.MockRouter
    ) -> None:
        respx_mock.post(URL).mock(return_value=OK)
        clock = FrozenClock(NOW + timedelta(seconds=2))
        bus = EventBus()
        delivered: list[AlertDelivered] = []

        async def keep(message: AlertDelivered) -> None:
            delivered.append(message)

        bus.subscribe(AlertDelivered, keep)
        subscribe_notifier(bus, notifier, clock)
        alert = hit()
        await bus.publish(alert)
        await bus.publish(HealthChange("alternate", HealthKind.FAILING, "x", NOW))

        assert delivered == [AlertDelivered(alert.event, "telegram", clock.now())]
        assert respx_mock.calls.call_count == 2

    async def test_failure_is_reported_and_not_marked_delivered(
        self, notifier: TelegramNotifier, respx_mock: respx.MockRouter
    ) -> None:
        respx_mock.post(URL).mock(return_value=Response(401, json={"ok": False}))
        errors: list[BaseException] = []
        bus = EventBus(on_error=lambda exc, _msg: errors.append(exc))
        delivered: list[AlertDelivered] = []

        async def keep(message: AlertDelivered) -> None:
            delivered.append(message)

        bus.subscribe(AlertDelivered, keep)
        subscribe_notifier(bus, notifier, FrozenClock(NOW))
        await bus.publish(hit())

        assert delivered == []
        assert len(errors) == 1
        assert isinstance(errors[0], TelegramError)
