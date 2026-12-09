from datetime import timedelta

import pytest

from arkraider.adapters.ratelimit import HARD_CAP_PER_HOUR, RateLimiter, backoff_delay
from arkraider.domain.clock import FrozenClock
from tests.adapters.conftest import FakeSleep
from tests.domain.factories import NOW


async def test_hard_cap_holds_over_an_hour(clock: FrozenClock, sleep: FakeSleep) -> None:
    limiter = RateLimiter(clock, sleep=sleep, min_interval=timedelta(0))

    for _ in range(HARD_CAP_PER_HOUR):
        await limiter.acquire("shop.example")
    assert clock.now() == NOW  # the first 60 go through at once
    assert limiter.used("shop.example") == HARD_CAP_PER_HOUR

    await limiter.acquire("shop.example")  # the 61st waits for the window

    assert clock.now() == NOW + timedelta(hours=1)
    assert limiter.used("shop.example") == 1


async def test_minimum_interval_between_requests(clock: FrozenClock, sleep: FakeSleep) -> None:
    limiter = RateLimiter(clock, sleep=sleep, min_interval=timedelta(seconds=5))

    await limiter.acquire("shop.example")
    await limiter.acquire("shop.example")

    assert sleep.calls == [5.0]


async def test_domains_are_limited_independently(clock: FrozenClock, sleep: FakeSleep) -> None:
    limiter = RateLimiter(clock, sleep=sleep, max_per_hour=1)

    await limiter.acquire("a.example")
    await limiter.acquire("b.example")

    assert sleep.calls == []


async def test_lower_configured_limit(clock: FrozenClock, sleep: FakeSleep) -> None:
    limiter = RateLimiter(clock, sleep=sleep, max_per_hour=2, min_interval=timedelta(0))

    for _ in range(3):
        await limiter.acquire("shop.example")

    assert clock.now() == NOW + timedelta(hours=1)


@pytest.mark.parametrize("value", [0, HARD_CAP_PER_HOUR + 1])
def test_limit_cannot_exceed_the_hard_cap(clock: FrozenClock, value: int) -> None:
    with pytest.raises(ValueError, match="between 1 and 60"):
        RateLimiter(clock, max_per_hour=value)


@pytest.mark.parametrize(
    ("attempt", "seconds"), [(1, 2), (2, 4), (3, 8), (8, 256), (9, 300), (1000, 300)]
)
def test_backoff_doubles_up_to_the_cap(attempt: int, seconds: int) -> None:
    assert backoff_delay(attempt) == timedelta(seconds=seconds)


def test_backoff_attempts_count_from_one() -> None:
    with pytest.raises(ValueError, match="from 1"):
        backoff_delay(0)
