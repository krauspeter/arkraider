from collections.abc import AsyncIterator
from datetime import timedelta
from pathlib import Path

import httpx
import pytest

from arkraider.adapters.http import PoliteClient
from arkraider.adapters.ratelimit import RateLimiter
from arkraider.domain.clock import FrozenClock
from tests.domain.factories import NOW

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"


def fixture_html(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


class FakeSleep:
    """Records sleeps and moves the frozen clock instead of waiting."""

    def __init__(self, clock: FrozenClock) -> None:
        self.clock = clock
        self.calls: list[float] = []

    async def __call__(self, seconds: float) -> None:
        self.calls.append(seconds)
        self.clock.advance(timedelta(seconds=seconds))


@pytest.fixture
def clock() -> FrozenClock:
    return FrozenClock(NOW)


@pytest.fixture
def sleep(clock: FrozenClock) -> FakeSleep:
    return FakeSleep(clock)


@pytest.fixture
def limiter(clock: FrozenClock, sleep: FakeSleep) -> RateLimiter:
    return RateLimiter(clock, sleep=sleep)


@pytest.fixture
async def client(
    limiter: RateLimiter, clock: FrozenClock, sleep: FakeSleep
) -> AsyncIterator[PoliteClient]:
    async with httpx.AsyncClient() as http:
        yield PoliteClient(http, limiter, clock, sleep=sleep)
