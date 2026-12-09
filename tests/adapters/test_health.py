from datetime import timedelta

from arkraider.adapters.health import CALM_SUCCESSES, MAX_SLOWDOWN, AdapterHealth, HealthKind
from tests.domain.factories import NOW


def test_new_adapter_is_active() -> None:
    health = AdapterHealth("alternate")

    assert not health.is_paused(NOW)
    assert health.slowdown == 1


def test_bot_protection_pauses_and_slows_down() -> None:
    health = AdapterHealth("alternate")

    change = health.record_bot_protection(NOW, "HTTP 429")

    assert change.kind is HealthKind.PAUSED
    assert change.until == NOW + timedelta(minutes=30)
    assert change.reason == "bot protection: HTTP 429"
    assert health.is_paused(NOW + timedelta(minutes=29))
    assert not health.is_paused(NOW + timedelta(minutes=30))
    assert health.slowdown == 2


def test_repeated_bot_protection_doubles_the_pause_up_to_a_day() -> None:
    health = AdapterHealth("alternate")
    pauses = [health.record_bot_protection(NOW, "x").until for _ in range(8)]

    assert [p - NOW for p in pauses if p] == [
        timedelta(minutes=30),
        timedelta(hours=1),
        timedelta(hours=2),
        timedelta(hours=4),
        timedelta(hours=8),
        timedelta(hours=16),
        timedelta(hours=24),
        timedelta(hours=24),
    ]
    assert health.slowdown == MAX_SLOWDOWN


def test_parser_error_pauses_six_hours() -> None:
    change = AdapterHealth("alternate").record_parser_error(NOW, "no product boxes")

    assert change.kind is HealthKind.PAUSED
    assert change.until == NOW + timedelta(hours=6)


def test_failures_alert_once_at_the_threshold() -> None:
    health = AdapterHealth("alternate", failure_threshold=3)

    changes = [health.record_failure(NOW, "timeout") for _ in range(5)]

    assert [c.kind if c else None for c in changes] == [None, None, HealthKind.FAILING, None, None]
    assert not health.is_paused(NOW)


def test_success_after_trouble_reports_recovery_once() -> None:
    health = AdapterHealth("alternate")
    health.record_parser_error(NOW, "x")

    first = health.record_success(NOW + timedelta(hours=6))
    second = health.record_success(NOW + timedelta(hours=7))

    assert first is not None
    assert first.kind is HealthKind.RECOVERED
    assert second is None
    assert not health.is_paused(NOW + timedelta(hours=6))


def test_success_without_trouble_is_silent() -> None:
    assert AdapterHealth("alternate").record_success(NOW) is None


def test_slowdown_relaxes_after_calm_successes() -> None:
    health = AdapterHealth("alternate")
    health.record_bot_protection(NOW, "x")
    health.record_bot_protection(NOW, "x")
    assert health.slowdown == 4

    for _ in range(CALM_SUCCESSES):
        health.record_success(NOW)
    assert health.slowdown == 2

    for _ in range(CALM_SUCCESSES):
        health.record_success(NOW)
    assert health.slowdown == 1


def test_bot_strikes_reset_after_success() -> None:
    health = AdapterHealth("alternate")
    health.record_bot_protection(NOW, "x")
    health.record_success(NOW)

    change = health.record_bot_protection(NOW, "x")

    assert change.until == NOW + timedelta(minutes=30)
