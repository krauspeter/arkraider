from datetime import timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

from arkraider.adapters import BotProtectionError, FetchError, ParserError
from arkraider.adapters.health import HealthChange, HealthKind
from arkraider.config import Watchlist
from arkraider.domain.alerts import CooldownGate
from arkraider.domain.clock import FrozenClock
from arkraider.domain.events import Event, EventKind
from arkraider.domain.models import Availability, WatchEntry
from arkraider.monitor import Alert, EventBus, Monitor, PollResult
from tests.domain.factories import NOW, make_entry, make_target
from tests.monitor.fakes import CATEGORY, FakeShop, Recorder

IN, OUT = Availability.IN_STOCK, Availability.OUT_OF_STOCK


class Setup:
    def __init__(self, tmp_path: Path, *entries: WatchEntry) -> None:
        self.clock = FrozenClock(NOW)
        self.shop = FakeShop(self.clock)
        self.bus = EventBus()
        self.seen = Recorder(self.bus)
        watchlist = Watchlist(version=1, entries=list(entries or [make_entry()]))
        self.snapshots = tmp_path / "snapshots"
        self.monitor = Monitor(
            watchlist,
            {"alternate": self.shop},
            self.bus,
            self.clock,
            cooldown=CooldownGate(timedelta(minutes=30)),
            snapshot_dir=self.snapshots,
        )

    async def poll(self) -> PollResult:
        return await self.monitor.poll_page("alternate", CATEGORY)

    def kinds(self) -> list[EventKind]:
        return [e.kind for e in self.seen.of(Event)]

    def alerts(self) -> list[Alert]:
        return self.seen.of(Alert)


@pytest.fixture
def s(tmp_path: Path) -> Setup:
    return Setup(tmp_path)


async def test_expensive_products_are_recorded_from_the_listing_alone(s: Setup) -> None:
    s.shop.show("1", "1900.00", IN)
    s.shop.show("2", "1000.00", OUT)

    assert await s.poll() is PollResult.OK

    assert s.shop.offer_calls == []
    assert s.kinds() == [EventKind.FIRST_SEEN, EventKind.FIRST_SEEN]
    assert s.alerts() == []


async def test_possible_hit_is_confirmed_on_the_product_page(s: Setup) -> None:
    s.shop.show("1", "1099.00", IN)

    await s.poll()

    assert s.shop.offer_calls == ["1"]
    assert EventKind.HIT in s.kinds()
    [alert] = s.alerts()
    assert alert.entry.id == "rtx-5080"
    assert alert.event.offer.price == Decimal("1099.00")


async def test_product_page_can_veto_the_hit(s: Setup) -> None:
    s.shop.show("1", "1099.00", IN, sold_by_shop=False)

    await s.poll()

    assert s.shop.offer_calls == ["1"]
    assert s.alerts() == []


async def test_unchanged_listing_is_skipped(s: Setup) -> None:
    s.shop.show("1", "1099.00", IN)
    await s.poll()
    s.seen.clear()

    await s.poll()

    assert s.shop.offer_calls == ["1"]
    assert s.seen.messages == []


async def test_price_change_is_published(s: Setup) -> None:
    s.shop.show("1", "1900.00", IN)
    await s.poll()
    s.shop.show("1", "1800.00", IN)
    s.seen.clear()

    await s.poll()

    assert s.kinds() == [EventKind.PRICE_CHANGED]


async def test_restock_alert_and_cooldown(s: Setup) -> None:
    s.shop.show("1", "1099.00", OUT)
    await s.poll()
    s.shop.show("1", "1099.00", IN)
    await s.poll()
    assert [a.event.kind for a in s.alerts()] == [EventKind.HIT]

    s.shop.show("1", "1099.00", OUT)
    await s.poll()
    s.shop.show("1", "1099.00", IN)
    s.clock.advance(timedelta(minutes=10))
    await s.poll()

    assert len(s.alerts()) == 1  # second hit inside the cooldown is not alerted


async def test_products_outside_the_entry_filters_are_ignored(tmp_path: Path) -> None:
    s = Setup(tmp_path, make_entry(shops={"alternate": make_target(include=["Founders"])}))
    s.shop.show("1", "1099.00", IN)

    await s.poll()

    assert s.seen.messages == []
    assert s.shop.offer_calls == []


async def test_two_entries_on_one_page_each_get_events(tmp_path: Path) -> None:
    s = Setup(tmp_path, make_entry(), make_entry(id="rtx-5080-cheap", msrp=Decimal("999.00")))
    s.shop.show("1", "1099.00", IN)

    await s.poll()

    assert s.shop.offer_calls == ["1"]
    assert {a.entry.id for a in s.alerts()} == {"rtx-5080"}
    assert len(s.seen.of(Event, lambda e: e.kind is EventKind.FIRST_SEEN)) == 2


async def test_pages_lists_each_category_once(tmp_path: Path) -> None:
    s = Setup(tmp_path, make_entry(), make_entry(id="other"))

    assert s.monitor.pages() == [("alternate", CATEGORY)]


async def test_inactive_entries_have_no_pages(tmp_path: Path) -> None:
    s = Setup(tmp_path, make_entry(active_from=NOW + timedelta(days=1)))

    assert s.monitor.pages() == []


def test_missing_adapter_is_rejected() -> None:
    entry = make_entry(shops={"elsewhere": make_target()})

    with pytest.raises(ValueError, match="no adapter for shop"):
        Monitor(
            Watchlist(version=1, entries=[entry]),
            {},
            EventBus(),
            FrozenClock(NOW),
            cooldown=CooldownGate(timedelta(0)),
        )


class TestErrors:
    async def test_bot_protection_pauses_the_shop(self, s: Setup) -> None:
        s.shop.listing_errors.append(BotProtectionError("HTTP 429", CATEGORY))

        assert await s.poll() is PollResult.FAILED
        [change] = s.seen.of(HealthChange)
        assert change.kind is HealthKind.PAUSED

        assert await s.poll() is PollResult.SKIPPED
        assert s.shop.listing_calls == 1
        assert s.monitor.health("alternate").slowdown == 2

    async def test_parser_error_saves_a_snapshot(self, s: Setup) -> None:
        s.shop.listing_errors.append(ParserError("no product boxes", CATEGORY, "<html/>"))

        await s.poll()

        [change] = s.seen.of(HealthChange)
        assert "snapshot" in change.reason
        [snapshot] = (s.snapshots / "alternate").iterdir()
        assert snapshot.read_text(encoding="utf-8") == "<html/>"

    async def test_parser_error_without_snapshot_dir(self, s: Setup) -> None:
        s.monitor._snapshot_dir = None
        s.shop.listing_errors.append(ParserError("broken", CATEGORY, "<html/>"))

        await s.poll()

        [change] = s.seen.of(HealthChange)
        assert "snapshot" not in change.reason

    async def test_recovery_is_published(self, s: Setup) -> None:
        s.shop.listing_errors.append(ParserError("broken", CATEGORY, "<html/>"))
        await s.poll()
        s.clock.advance(timedelta(hours=6))

        assert await s.poll() is PollResult.OK

        kinds = [c.kind for c in s.seen.of(HealthChange)]
        assert kinds == [HealthKind.PAUSED, HealthKind.RECOVERED]

    async def test_failed_product_page_is_retried_next_round(self, s: Setup) -> None:
        s.shop.show("1", "1099.00", IN)
        s.shop.offer_errors.append(FetchError("timeout", "u"))

        await s.poll()
        assert s.alerts() == []

        await s.poll()
        assert s.shop.offer_calls == ["1", "1"]
        assert len(s.alerts()) == 1

    async def test_failures_alert_after_the_threshold(self, s: Setup) -> None:
        s.shop.listing_errors.extend(FetchError("timeout", CATEGORY) for _ in range(5))

        for _ in range(5):
            await s.poll()

        [change] = s.seen.of(HealthChange)
        assert change.kind is HealthKind.FAILING


async def test_failing_subscriber_does_not_stop_others() -> None:
    errors: list[tuple[BaseException, object]] = []
    bus = EventBus(on_error=lambda exc, msg: errors.append((exc, msg)))
    received: list[Any] = []

    async def broken(_: object) -> None:
        raise RuntimeError("telegram down")

    async def keep(message: object) -> None:
        received.append(message)

    bus.subscribe(str, broken)
    bus.subscribe(str, keep)
    bus.subscribe(int, keep)

    await bus.publish("hello")

    assert received == ["hello"]
    assert [str(e) for e, _ in errors] == ["telegram down"]
