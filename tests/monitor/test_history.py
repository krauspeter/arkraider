"""Heartbeat and restart behaviour of the monitor (REQ-106)."""

from datetime import timedelta
from decimal import Decimal
from pathlib import Path

from arkraider.domain.events import Event, EventKind
from arkraider.domain.models import Availability
from arkraider.monitor import Alert
from tests.domain.factories import make_entry
from tests.monitor.test_monitor import Setup

IN, OUT = Availability.IN_STOCK, Availability.OUT_OF_STOCK


def heartbeats(s: Setup) -> list[Event]:
    return s.seen.of(Event, lambda e: e.kind is EventKind.HEARTBEAT)


async def test_unchanged_product_gets_an_hourly_heartbeat(tmp_path: Path) -> None:
    s = Setup(tmp_path)
    s.shop.show("1", "1900.00", IN)
    await s.poll()

    s.clock.advance(timedelta(minutes=59))
    await s.poll()
    assert heartbeats(s) == []

    s.clock.advance(timedelta(minutes=1))
    await s.poll()
    [beat] = heartbeats(s)
    assert beat.offer.observed_at == s.clock.now()
    assert beat.offer.price == Decimal("1900.00")

    s.clock.advance(timedelta(minutes=30))
    await s.poll()
    assert len(heartbeats(s)) == 1


async def test_change_resets_the_heartbeat_timer(tmp_path: Path) -> None:
    s = Setup(tmp_path)
    s.shop.show("1", "1900.00", IN)
    await s.poll()
    s.clock.advance(timedelta(minutes=50))
    s.shop.show("1", "1800.00", IN)
    await s.poll()

    s.clock.advance(timedelta(minutes=30))
    await s.poll()

    assert heartbeats(s) == []


async def test_heartbeat_keeps_the_product_page_details(tmp_path: Path) -> None:
    s = Setup(tmp_path)
    s.shop.show("1", "1099.00", IN, shipping=Decimal("9.99"))
    await s.poll()

    s.clock.advance(timedelta(hours=1))
    await s.poll()

    [beat] = heartbeats(s)
    assert beat.offer.shipping == Decimal("9.99")


async def test_restored_hit_does_not_alert_again(tmp_path: Path) -> None:
    first = Setup(tmp_path)
    first.shop.show("1", "1099.00", IN)
    await first.poll()
    history = first.seen.of(Event)

    restarted = Setup(tmp_path)
    restarted.shop.show("1", "1099.00", IN)
    restarted.clock.advance(timedelta(hours=2))  # cooldown long over

    assert restarted.monitor.restore([history[-1]]) == 1
    await restarted.poll()

    assert restarted.alerts() == []
    assert [e.kind for e in restarted.seen.of(Event)] == [EventKind.HEARTBEAT]


async def test_restored_state_still_detects_changes(tmp_path: Path) -> None:
    first = Setup(tmp_path)
    first.shop.show("1", "1099.00", OUT)
    await first.poll()

    restarted = Setup(tmp_path)
    restarted.monitor.restore(first.seen.of(Event))
    restarted.shop.show("1", "1099.00", IN)
    await restarted.poll()

    assert EventKind.HIT in restarted.kinds()
    assert EventKind.FIRST_SEEN not in restarted.kinds()


async def test_restored_cooldown_blocks_a_repeat(tmp_path: Path) -> None:
    first = Setup(tmp_path)
    first.shop.show("1", "1099.00", IN)
    await first.poll()
    [alert] = first.alerts()

    restarted = Setup(tmp_path)
    restarted.monitor.restore([], alerts=[alert.event])
    restarted.shop.show("1", "1099.00", IN)
    restarted.clock.advance(timedelta(minutes=10))
    await restarted.poll()

    assert EventKind.HIT in restarted.kinds()
    assert restarted.seen.of(Alert) == []


async def test_events_of_removed_entries_are_ignored(tmp_path: Path) -> None:
    first = Setup(tmp_path, make_entry(id="old-entry"))
    first.shop.show("1", "1900.00", IN)
    await first.poll()

    restarted = Setup(tmp_path)

    assert restarted.monitor.restore(first.seen.of(Event)) == 0
