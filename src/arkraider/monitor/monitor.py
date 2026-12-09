"""Polling one category page end to end (ADR-0003, REQ-036, REQ-049, REQ-177).

For each product on the page that belongs to an active watch entry:

1. Unchanged since the last round (same price and availability) -> nothing to do.
2. Could it be a hit (orderable and listing price <= limit)? Only then the product
   page is fetched for the authoritative offer (seller, condition, shipping).
   Everything else is recorded from the listing alone - this keeps the first round
   of a 24-product category at one request instead of 25.
3. The offer goes through `detect_changes`; all events are published (history),
   alert-worthy ones pass the cooldown and are published as `Alert`.

Products that stay unchanged get a HEARTBEAT event once an hour, so history
shows they were still watched (REQ-106). After a restart, `restore` loads the last
known state from history, so a deploy neither repeats alerts nor loses changes.

Adapter errors never escape: they update the shop's `AdapterHealth`, and any
resulting `HealthChange` is published for a system alert.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from datetime import datetime, timedelta
from enum import StrEnum
from pathlib import Path

from arkraider.adapters.base import (
    AdapterError,
    BotProtectionError,
    ListingItem,
    ParserError,
    ShopAdapter,
)
from arkraider.adapters.health import AdapterHealth, HealthChange
from arkraider.adapters.snapshots import save_snapshot
from arkraider.config.watchlist import Watchlist
from arkraider.domain.alerts import CooldownGate, select_alerts
from arkraider.domain.clock import Clock
from arkraider.domain.events import Event, EventKind, OfferState, detect_changes
from arkraider.domain.models import Offer, WatchEntry
from arkraider.domain.rules import ORDERABLE, evaluate
from arkraider.monitor.bus import EventBus
from arkraider.monitor.messages import Alert

Page = tuple[str, str]
"""(shop, category URL)"""

_Key = tuple[str, str, str]
"""(watch entry, shop, product)"""

HEARTBEAT_INTERVAL = timedelta(hours=1)


class PollResult(StrEnum):
    OK = "ok"
    SKIPPED = "skipped"  # shop is paused
    FAILED = "failed"


class Monitor:
    def __init__(
        self,
        watchlist: Watchlist,
        adapters: Mapping[str, ShopAdapter],
        bus: EventBus,
        clock: Clock,
        *,
        cooldown: CooldownGate,
        snapshot_dir: Path | None = None,
    ) -> None:
        missing = sorted({s for e in watchlist.entries for s in e.shops} - set(adapters))
        if missing:
            msg = f"no adapter for shop(s): {', '.join(missing)}"
            raise ValueError(msg)
        self._watchlist = watchlist
        self._adapters = adapters
        self._bus = bus
        self._clock = clock
        self._cooldown = cooldown
        self._snapshot_dir = snapshot_dir
        self._health = {shop: AdapterHealth(shop) for shop in adapters}
        self._states: dict[_Key, OfferState] = {}
        self._offers: dict[_Key, Offer] = {}
        self._written_at: dict[_Key, datetime] = {}
        self._seen: dict[tuple[str, str], object] = {}

    def restore(self, latest: Iterable[Event], alerts: Iterable[Event] = ()) -> int:
        """Load the newest event per product and recent alerts from history.

        The hit flag is evaluated against the current watchlist, so an offer that
        is still a hit does not alert again after a restart. Returns how many
        states were restored; events of entries no longer watched are ignored.
        """
        now = self._clock.now()
        entries = {entry.id: entry for entry in self._watchlist.entries}
        restored = 0
        for event in latest:
            entry = entries.get(event.entry_id)
            if entry is None:
                continue
            key = (entry.id, event.shop, event.product_id)
            self._states[key] = OfferState(
                availability=event.offer.availability,
                total_price=event.offer.total_price,
                is_hit=evaluate(entry, event.offer, now).is_hit,
            )
            self._offers[key] = event.offer
            self._written_at[key] = event.occurred_at
            restored += 1
        for alert in alerts:
            self._cooldown.remember(alert)
        return restored

    def health(self, shop: str) -> AdapterHealth:
        return self._health[shop]

    def pages(self) -> list[Page]:
        """Category pages of all active entries, each once, in a stable order."""
        now = self._clock.now()
        found = {
            (shop, str(url))
            for entry in self._watchlist.active(now)
            for shop, target in entry.shops.items()
            for url in target.category_urls
        }
        return sorted(found)

    async def poll_page(self, shop: str, url: str) -> PollResult:
        health = self._health[shop]
        if health.is_paused(self._clock.now()):
            return PollResult.SKIPPED

        adapter = self._adapters[shop]
        try:
            items = await adapter.fetch_listing(url)
        except AdapterError as exc:
            await self._report(shop, exc)
            return PollResult.FAILED
        await self._publish_health(health.record_success(self._clock.now()))

        for item in items:
            entries = self._entries_for(shop, url, item)
            key = (shop, item.product.product_id)
            if not entries:
                continue
            if self._seen.get(key) == item.signature:
                for entry in entries:
                    await self._heartbeat(entry, shop, item.product.product_id)
                continue
            offer = _offer_from_listing(item)
            if any(_could_be_hit(entry, item) for entry in entries):
                try:
                    offer = await adapter.fetch_offer(str(item.product.url))
                except AdapterError as exc:
                    await self._report(shop, exc)
                    continue  # not marked as seen: try again next round
            self._seen[key] = item.signature
            for entry in entries:
                await self._apply(entry, offer)
        return PollResult.OK

    def _entries_for(self, shop: str, url: str, item: ListingItem) -> list[WatchEntry]:
        now = self._clock.now()
        return [
            entry
            for entry in self._watchlist.active(now)
            if shop in entry.shops
            and url in {str(u) for u in entry.shops[shop].category_urls}
            and entry.watches(item.product)
        ]

    async def _apply(self, entry: WatchEntry, offer: Offer) -> None:
        key = (entry.id, offer.product.shop, offer.product.product_id)
        now = self._clock.now()
        state, events = detect_changes(entry, self._states.get(key), offer, now)
        self._states[key] = state
        self._offers[key] = offer
        if not events:
            await self._heartbeat(entry, offer.product.shop, offer.product.product_id)
            return
        self._written_at[key] = now
        for event in events:
            await self._bus.publish(event)
        for event in select_alerts(events):
            if self._cooldown.allow(event):
                await self._bus.publish(Alert(entry=entry, event=event))

    async def _heartbeat(self, entry: WatchEntry, shop: str, product_id: str) -> None:
        key = (entry.id, shop, product_id)
        offer, now = self._offers.get(key), self._clock.now()
        last = self._written_at.get(key)
        if offer is None or (last is not None and now - last < HEARTBEAT_INTERVAL):
            return
        self._written_at[key] = now
        await self._bus.publish(
            Event(
                kind=EventKind.HEARTBEAT,
                entry_id=entry.id,
                offer=offer.model_copy(update={"observed_at": now}),
                occurred_at=now,
                reason="unchanged",
            )
        )

    async def _report(self, shop: str, error: AdapterError) -> None:
        health, now = self._health[shop], self._clock.now()
        if isinstance(error, BotProtectionError):
            change: HealthChange | None = health.record_bot_protection(now, str(error))
        elif isinstance(error, ParserError):
            detail = str(error)
            if self._snapshot_dir is not None:
                path = save_snapshot(self._snapshot_dir, shop, "parser-error", error.html, now)
                detail += f" - snapshot {path}"
            change = health.record_parser_error(now, detail)
        else:
            change = health.record_failure(now, str(error))
        await self._publish_health(change)

    async def _publish_health(self, change: HealthChange | None) -> None:
        if change is not None:
            await self._bus.publish(change)


def _could_be_hit(entry: WatchEntry, item: ListingItem) -> bool:
    """Listing price excludes shipping, so above the limit it can never be a hit."""
    return item.availability in ORDERABLE and item.price <= entry.price_limit


def _offer_from_listing(item: ListingItem) -> Offer:
    """Offer as far as the category page tells - good enough for non-hits."""
    return Offer(
        product=item.product,
        price=item.price,
        availability=item.availability,
        observed_at=item.observed_at,
    )
