import asyncio
from datetime import timedelta
from pathlib import Path

from arkraider.adapters import BotProtectionError
from arkraider.domain.models import Availability
from arkraider.monitor import RoundCompleted, Scheduler
from arkraider.monitor.scheduler import MAX_IDLE
from tests.adapters.conftest import FakeSleep
from tests.domain.factories import NOW, make_entry, make_target
from tests.monitor.fakes import CATEGORY
from tests.monitor.test_monitor import Setup

OTHER = "https://www.alternate.de/Gaming/PS5-Pro"


def scheduler(s: Setup) -> tuple[Scheduler, FakeSleep]:
    sleep = FakeSleep(s.clock)
    return Scheduler(s.monitor, s.bus, s.clock, sleep=sleep), sleep


async def test_round_polls_every_page_and_reports(tmp_path: Path) -> None:
    entry = make_entry(shops={"alternate": make_target(category_urls=[CATEGORY, OTHER])})
    s = Setup(tmp_path, entry)
    sched, _ = scheduler(s)

    next_due = await sched.run_once()

    assert s.shop.listing_calls == 2
    assert next_due == NOW + timedelta(minutes=2)
    [done] = s.seen.of(RoundCompleted)
    assert (done.polled, done.skipped, done.failed) == (2, 0, 0)


async def test_pages_are_not_polled_before_they_are_due(tmp_path: Path) -> None:
    s = Setup(tmp_path)
    sched, _ = scheduler(s)
    await sched.run_once()
    s.seen.clear()

    s.clock.advance(timedelta(minutes=1))
    await sched.run_once()
    assert s.shop.listing_calls == 1
    assert s.seen.of(RoundCompleted) == []

    s.clock.advance(timedelta(minutes=1))
    await sched.run_once()
    assert s.shop.listing_calls == 2


async def test_bot_protection_slows_the_shop_down(tmp_path: Path) -> None:
    s = Setup(tmp_path)
    sched, _ = scheduler(s)
    s.shop.listing_errors.append(BotProtectionError("429", CATEGORY))

    next_due = await sched.run_once()

    assert next_due == NOW + timedelta(minutes=4)
    [done] = s.seen.of(RoundCompleted)
    assert done.failed == 1


async def test_paused_shop_is_counted_as_skipped(tmp_path: Path) -> None:
    s = Setup(tmp_path)
    sched, _ = scheduler(s)
    s.monitor.health("alternate").record_parser_error(NOW, "x")

    await sched.run_once()

    [done] = s.seen.of(RoundCompleted)
    assert done.skipped == 1
    assert s.shop.listing_calls == 0


async def test_no_active_entries_idles(tmp_path: Path) -> None:
    s = Setup(tmp_path, make_entry(active_from=NOW + timedelta(days=1)))
    sched, _ = scheduler(s)

    assert await sched.run_once() == NOW + MAX_IDLE


async def test_run_forever_sleeps_until_due_and_stops(tmp_path: Path) -> None:
    s = Setup(tmp_path)
    s.shop.show("1", "1900.00", Availability.IN_STOCK)
    stop = asyncio.Event()
    sched, sleep = scheduler(s)

    async def stop_after_three() -> None:
        if s.shop.listing_calls >= 3:
            stop.set()

    s.bus.subscribe(RoundCompleted, lambda _: stop_after_three())

    await sched.run_forever(stop)

    assert s.shop.listing_calls == 3
    assert sum(sleep.calls) == 4 * 60  # two waits of 2 min, in 1-min steps
    assert max(sleep.calls) <= MAX_IDLE.total_seconds()
