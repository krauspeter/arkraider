import pytest

from arkraider.domain.clock import FrozenClock
from tests.adapters.conftest import FakeSleep
from tests.domain.factories import NOW


@pytest.fixture
def sleep() -> FakeSleep:
    return FakeSleep(FrozenClock(NOW))
