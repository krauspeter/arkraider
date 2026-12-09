"""Telegram notifier: one plain Bot API `sendMessage` call via httpx (REQ-080, REQ-201).

The bot token is part of every request URL, so it must never reach a log line or
an error message: httpx errors (which carry the request URL) are replaced by a
`TelegramError` with our own text, and the `httpx` logger gets a filter that
masks the token in its request log.

Rate limits (HTTP 429) are honoured with Telegram's `retry_after`; server errors
and network problems are retried with exponential backoff. Anything else raises
at once - the event bus reports it and monitoring carries on.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any

import httpx
from pydantic import SecretStr

from arkraider.adapters.health import HealthChange
from arkraider.adapters.ratelimit import Sleep
from arkraider.monitor.messages import Alert
from arkraider.notifiers.format import format_alert, format_ops

API_URL = "https://api.telegram.org"
TIMEOUT = httpx.Timeout(10.0)  # REQ-089: detection to push in under 10 s
MAX_ATTEMPTS = 4
BACKOFF_SECONDS = 1.0
MAX_RETRY_AFTER = 60.0
"""A longer flood wait makes the alert stale anyway - give up and report it."""

MASK = "***"


class TelegramError(Exception):
    """Sending failed. The message never contains the bot token."""


class TelegramNotifier:
    channel = "telegram"

    def __init__(
        self,
        http: httpx.AsyncClient,
        token: SecretStr,
        chat_id: str,
        *,
        sleep: Sleep = asyncio.sleep,
        api_url: str = API_URL,
    ) -> None:
        self._http = http
        self._token = token.get_secret_value()
        self._url = f"{api_url}/bot{self._token}/sendMessage"
        self._chat_id = chat_id
        self._sleep = sleep
        _mask_in_httpx_log(self._token)

    async def notify_alert(self, alert: Alert) -> None:
        await self.send(format_alert(alert))

    async def notify_ops(self, change: HealthChange) -> None:
        await self.send(format_ops(change))

    async def send(self, text: str) -> None:
        """Send an HTML message to the configured chat."""
        payload = {
            "chat_id": self._chat_id,
            "text": text,
            "parse_mode": "HTML",
            "link_preview_options": {"is_disabled": True},
        }
        problem = "not attempted"
        wait = 0.0
        for attempt in range(MAX_ATTEMPTS):
            if attempt:
                await self._sleep(wait)
            wait = BACKOFF_SECONDS * 2**attempt
            try:
                response = await self._http.post(self._url, json=payload, timeout=TIMEOUT)
            except httpx.HTTPError as exc:  # the text may contain the URL - drop it
                problem = f"network error: {type(exc).__name__}"
                continue
            body = _json(response)
            if response.is_success and body.get("ok") is True:
                return
            problem = f"HTTP {response.status_code}: {body.get('description', 'no description')}"
            if response.status_code == httpx.codes.TOO_MANY_REQUESTS:
                retry_after = _retry_after(body)
                if retry_after > MAX_RETRY_AFTER:
                    break
                wait = max(wait, retry_after)
            elif response.status_code < httpx.codes.INTERNAL_SERVER_ERROR:
                raise TelegramError(self._redact(f"Telegram rejected the message: {problem}"))
        raise TelegramError(self._redact(f"Telegram send failed, giving up: {problem}"))

    def _redact(self, text: str) -> str:
        return text.replace(self._token, MASK)


def _json(response: httpx.Response) -> dict[str, Any]:
    try:
        body = response.json()
    except ValueError:
        return {}
    return body if isinstance(body, dict) else {}


def _retry_after(body: dict[str, Any]) -> float:
    parameters = body.get("parameters")
    value = parameters.get("retry_after") if isinstance(parameters, dict) else None
    return float(value) if isinstance(value, int | float) else BACKOFF_SECONDS


class _MaskToken(logging.Filter):
    def __init__(self, token: str) -> None:
        super().__init__()
        self.token = token

    def filter(self, record: logging.LogRecord) -> bool:
        message = record.getMessage()
        if self.token in message:
            record.msg = message.replace(self.token, MASK)
            record.args = None
        return True


def _mask_in_httpx_log(token: str) -> None:
    """httpx logs every request URL at INFO - including the token."""
    logger = logging.getLogger("httpx")
    if not any(isinstance(f, _MaskToken) and f.token == token for f in logger.filters):
        logger.addFilter(_MaskToken(token))


async def send_test_message(token: SecretStr, chat_id: str) -> None:
    """For `arkraider notify-test`: check token and chat id with one message."""
    async with httpx.AsyncClient() as http:
        await TelegramNotifier(http, token, chat_id).send(
            "✅ <b>ArkRaider</b> test message - Telegram alerts are set up."
        )
