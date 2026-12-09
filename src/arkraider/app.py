"""Composition root: wires settings, watchlist, adapters, monitor and scheduler.

Until the Telegram notifier exists (E09a), alerts and system messages are written
to the console through `out`.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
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

Output = Callable[[str], None]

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
    bus = EventBus(on_error=lambda exc, msg: out(f"[ERROR] {type(msg).__name__}: {exc!r}"))
    _subscribe_console(bus, out)

    async with httpx.AsyncClient(timeout=HTTP_TIMEOUT) as http:
        client = PoliteClient(http, RateLimiter(clock, sleep=sleep), clock, sleep=sleep)
        shops = sorted({shop for entry in watchlist.entries for shop in entry.shops})
        adapters = {shop: adapter_class(shop)(client, clock) for shop in shops}
        monitor = Monitor(
            watchlist,
            adapters,
            bus,
            clock,
            cooldown=CooldownGate(settings.alert_cooldown),
            snapshot_dir=settings.data_dir / "snapshots",
        )
        scheduler = Scheduler(monitor, bus, clock, sleep=sleep)
        if once:
            await scheduler.run_once()
        else:
            await scheduler.run_forever(stop or asyncio.Event())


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
