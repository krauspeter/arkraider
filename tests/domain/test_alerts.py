from datetime import datetime, timedelta

import pytest

from arkraider.domain.alerts import DEFAULT_COOLDOWN, CooldownGate, select_alerts
from arkraider.domain.events import Event, EventKind
from tests.domain.factories import NOW, make_offer, make_product


def make_event(
    kind: EventKind = EventKind.HIT,
    at: datetime = NOW,
    product_id: str = "100124310",
    entry_id: str = "rtx-5080",
) -> Event:
    offer = make_offer(product=make_product(product_id=product_id), observed_at=at)
    return Event(kind=kind, entry_id=entry_id, offer=offer, occurred_at=at, reason="test")


class TestSelectAlerts:
    def test_only_hits_and_restocks_become_alerts(self) -> None:
        events = [make_event(kind) for kind in EventKind]
        alerts = select_alerts(events)

        assert [e.kind for e in alerts] == [EventKind.HIT]

    def test_restock_without_hit_is_an_alert(self) -> None:
        events = [make_event(EventKind.AVAILABILITY_CHANGED), make_event(EventKind.BACK_IN_STOCK)]

        assert [e.kind for e in select_alerts(events)] == [EventKind.BACK_IN_STOCK]

    def test_restock_of_another_product_is_kept_next_to_a_hit(self) -> None:
        events = [
            make_event(EventKind.HIT, product_id="1"),
            make_event(EventKind.BACK_IN_STOCK, product_id="2"),
        ]

        assert [e.product_id for e in select_alerts(events)] == ["1", "2"]


class TestCooldownGate:
    def test_default_cooldown_is_30_minutes(self) -> None:
        assert timedelta(minutes=30) == DEFAULT_COOLDOWN

    def test_first_alert_passes(self) -> None:
        assert CooldownGate().allow(make_event())

    def test_repeat_within_cooldown_is_dropped(self) -> None:
        gate = CooldownGate()
        gate.allow(make_event(at=NOW))

        assert not gate.allow(make_event(at=NOW + timedelta(minutes=29, seconds=59)))

    def test_repeat_after_cooldown_passes(self) -> None:
        gate = CooldownGate()
        gate.allow(make_event(at=NOW))

        assert gate.allow(make_event(at=NOW + timedelta(minutes=30)))

    def test_dropped_alert_does_not_extend_the_cooldown(self) -> None:
        gate = CooldownGate()
        gate.allow(make_event(at=NOW))
        gate.allow(make_event(at=NOW + timedelta(minutes=20)))  # dropped

        assert gate.allow(make_event(at=NOW + timedelta(minutes=30)))

    @pytest.mark.parametrize(
        "other",
        [
            {"product_id": "other"},
            {"entry_id": "ps5-pro"},
            {"kind": EventKind.BACK_IN_STOCK},
        ],
    )
    def test_cooldown_is_per_entry_product_and_kind(self, other: dict[str, str]) -> None:
        gate = CooldownGate()
        gate.allow(make_event())

        assert gate.allow(make_event(**other))  # type: ignore[arg-type]

    def test_custom_cooldown(self) -> None:
        gate = CooldownGate(cooldown=timedelta(minutes=5))
        gate.allow(make_event(at=NOW))

        assert gate.allow(make_event(at=NOW + timedelta(minutes=5)))

    def test_negative_cooldown_is_rejected(self) -> None:
        with pytest.raises(ValueError, match="negative"):
            CooldownGate(cooldown=timedelta(minutes=-1))

    def test_remembered_alert_blocks_repeat_after_restart(self) -> None:
        gate = CooldownGate()
        gate.remember(make_event(at=NOW))

        assert not gate.allow(make_event(at=NOW + timedelta(minutes=10)))

    def test_remember_keeps_the_latest_timestamp(self) -> None:
        gate = CooldownGate()
        gate.remember(make_event(at=NOW))
        gate.remember(make_event(at=NOW - timedelta(hours=1)))

        assert not gate.allow(make_event(at=NOW + timedelta(minutes=10)))
