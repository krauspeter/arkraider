"""Composition root: wires settings, watchlist, adapters, monitor and scheduler.

Alerts and system messages are written to the console through `out` and, when
configured, sent to Telegram (E09a).
"""

from __future__ import annotations

import asyncio
import contextlib
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from datetime import datetime

import httpx

from arkraider.adapters import adapter_class
from arkraider.adapters.health import HealthChange, HealthKind
from arkraider.adapters.http import PoliteClient
from arkraider.adapters.ratelimit import RateLimiter, Sleep
from arkraider.config import Settings, Watchlist
from arkraider.domain.alerts import CooldownGate
from arkraider.domain.clock import Clock, SystemClock
from arkraider.domain.events import EventKind
from arkraider.monitor import Alert, EventBus, Monitor, RoundCompleted, Scheduler
from arkraider.notifiers import TelegramNotifier, subscribe_notifier
from arkraider.ops import (
    HealthcheckPinger,
    HealthState,
    NightlyBackup,
    get_logger,
    start_health_server,
)
from arkraider.storage.db import make_engine, migrate, sqlite_url
from arkraider.storage.store import HistoryStore

Output = Callable[[str], None]

log = get_logger()

HTTP_TIMEOUT = httpx.Timeout(30.0)


async def run_monitor(
    settings: Settings,
    watchlist: Watchlist,
    out: Output,
    *,
    once: bool = False,
    clock: Clock | None = None,
    sleep: Sleep = asyncio.sleep,
    stop: asyncio.Event | None = None,
) -> None:
    clock = clock or SystemClock()
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    engine = make_engine(sqlite_url(settings.database_path))
    try:
        migrate(engine)
        store = HistoryStore(engine)
        bus = EventBus(on_error=_log_handler_error)
        store.subscribe(bus)  # first: stored before anyone is notified
        _subscribe_console(bus, out)
        async with contextlib.AsyncExitStack() as ops:
            await _start_ops(ops, settings, bus, clock, once=once)
            await ops.enter_async_context(_telegram(settings, bus, clock, sleep))
            await _run(settings, watchlist, out, bus, store, clock, sleep, once=once, stop=stop)
    finally:
        engine.dispose()


def _log_handler_error(exc: BaseException, message: object) -> None:
    log.error("handler_failed", message=type(message).__name__, exc_info=exc)


async def _start_ops(
    stack: contextlib.AsyncExitStack, settings: Settings, bus: EventBus, clock: Clock, *, once: bool
) -> None:
    """Backup, uptime ping and health endpoint (E10a); all driven by `RoundCompleted`."""
    backup = NightlyBackup(
        settings.database_path, settings.backup_path, clock, keep=settings.backup_keep
    )
    bus.subscribe(RoundCompleted, backup.on_round)

    if settings.healthcheck_url is not None:
        http = await stack.enter_async_context(httpx.AsyncClient())
        pinger = HealthcheckPinger(str(settings.healthcheck_url), http, clock)
        bus.subscribe(RoundCompleted, pinger.on_round)

    if not once and settings.health_port is not None:
        state = HealthState(clock, settings.health_max_age)
        bus.subscribe(RoundCompleted, state.on_round)
        server = await start_health_server(state, settings.health_host, settings.health_port)
        stack.push_async_callback(_close_server, server)
        log.info("health_endpoint_started", host=settings.health_host, port=settings.health_port)


async def _close_server(server: asyncio.Server) -> None:
    server.close()
    await server.wait_closed()


async def _run(
    settings: Settings,
    watchlist: Watchlist,
    out: Output,
    bus: EventBus,
    store: HistoryStore,
    clock: Clock,
    sleep: Sleep,
    *,
    once: bool,
    stop: asyncio.Event | None,
) -> None:
    cooldown = CooldownGate(settings.alert_cooldown)

    async with httpx.AsyncClient(timeout=HTTP_TIMEOUT) as http:
        client = PoliteClient(http, RateLimiter(clock, sleep=sleep), clock, sleep=sleep)
        shops = sorted({shop for entry in watchlist.entries for shop in entry.shops})
        adapters = {shop: adapter_class(shop)(client, clock) for shop in shops}
        monitor = Monitor(
            watchlist,
            adapters,
            bus,
            clock,
            cooldown=cooldown,
            snapshot_dir=settings.data_dir / "snapshots",
        )
        restored = monitor.restore(
            store.latest_events(), store.alerts_since(clock.now() - settings.alert_cooldown)
        )
        if restored:
            out(f"Restored the last state of {restored} offers from {settings.database_path}")
        scheduler = Scheduler(monitor, bus, clock, sleep=sleep)
        if once:
            await scheduler.run_once()
        else:
            await scheduler.run_forever(stop or asyncio.Event())


@asynccontextmanager
async def _telegram(
    settings: Settings, bus: EventBus, clock: Clock, sleep: Sleep
) -> AsyncIterator[None]:
    """Send alerts and ops messages to Telegram while monitoring, if configured (E09a)."""
    if settings.telegram_bot_token is None or settings.telegram_chat_id is None:
        yield
        return
    async with httpx.AsyncClient() as http:
        notifier = TelegramNotifier(
            http, settings.telegram_bot_token, settings.telegram_chat_id, sleep=sleep
        )
        subscribe_notifier(bus, notifier, clock)
        yield


def _subscribe_console(bus: EventBus, out: Output) -> None:
    async def on_alert(alert: Alert) -> None:
        out(format_alert(alert))

    async def on_health(change: HealthChange) -> None:
        out(format_health(change))

    async def on_round(done: RoundCompleted) -> None:
        out(
            f"{_local(done.finished_at)} round: {done.polled} polled, "
            f"{done.skipped} skipped, {done.failed} failed"
        )

    bus.subscribe(Alert, on_alert)
    bus.subscribe(HealthChange, on_health)
    bus.subscribe(RoundCompleted, on_round)


def format_alert(alert: Alert) -> str:
    event, entry, offer = alert.event, alert.entry, alert.event.offer
    label = "HIT" if event.kind is EventKind.HIT else "BACK IN STOCK"
    preorder = " (pre-order)" if offer.availability == "preorder" else ""
    return (
        f"[ALERT] {label}{preorder} {entry.id}: {offer.product.name} - "
        f"{offer.total_price:.2f} € (MSRP {entry.msrp:.2f} €) at {offer.product.shop} - "
        f"{offer.product.url}"
    )


def format_health(change: HealthChange) -> str:
    text = f"[OPS] {change.shop} {change.kind}: {change.reason}"
    if change.kind is HealthKind.PAUSED and change.until is not None:
        text += f" (until {_local(change.until)})"
    return text


def _local(moment: datetime) -> str:
    """Stored in UTC, shown in local time (REQ-112)."""
    return moment.astimezone().strftime("%Y-%m-%d %H:%M:%S")
