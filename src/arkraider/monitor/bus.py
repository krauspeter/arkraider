"""In-process event bus (REQ-144).

Handlers subscribe to a message type and are awaited in subscription order, so
storage (subscribed first) has written an event before a notifier reports it.
A failing handler is reported through `on_error` and does not stop the others -
a broken Telegram connection must not lose history.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

Handler = Callable[[Any], Awaitable[None]]
ErrorHandler = Callable[[BaseException, object], None]


def _ignore(_error: BaseException, _message: object) -> None:
    """Default error handler; the CLI replaces it with logging."""


class EventBus:
    def __init__(self, on_error: ErrorHandler = _ignore) -> None:
        self._subscriptions: list[tuple[type[Any], Handler]] = []
        self._on_error = on_error

    def subscribe[T](self, kind: type[T], handler: Callable[[T], Awaitable[None]]) -> None:
        self._subscriptions.append((kind, handler))

    async def publish(self, message: object) -> None:
        for kind, handler in self._subscriptions:
            if isinstance(message, kind):
                try:
                    await handler(message)
                except Exception as exc:
                    self._on_error(exc, message)
