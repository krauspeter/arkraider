from datetime import UTC, datetime, timedelta, timezone

import pytest

from arkraider.domain.clock import Clock, FrozenClock, SystemClock
from tests.domain.factories import NOW


def test_system_clock_returns_aware_utc_time() -> None:
    clock: Clock = SystemClock()

    assert clock.now().tzinfo is UTC


def test_frozen_clock_only_moves_when_advanced() -> None:
    clock = FrozenClock(NOW)
    assert clock.now() == NOW

    clock.advance(timedelta(minutes=2))

    assert clock.now() == NOW + timedelta(minutes=2)


def test_frozen_clock_normalises_to_utc() -> None:
    clock = FrozenClock(datetime(2026, 12, 9, 11, 0, tzinfo=timezone(timedelta(hours=1))))

    assert clock.now() == NOW
    assert clock.now().tzinfo is UTC


def test_frozen_clock_rejects_naive_start() -> None:
    with pytest.raises(ValueError, match="timezone-aware"):
        FrozenClock(datetime(2026, 12, 9))


def test_frozen_clock_cannot_go_backwards() -> None:
    with pytest.raises(ValueError, match="backwards"):
        FrozenClock(NOW).advance(timedelta(seconds=-1))
