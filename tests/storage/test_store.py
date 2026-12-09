from collections.abc import Iterator
from datetime import timedelta, timezone
from decimal import Decimal
from pathlib import Path

import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import Engine, inspect, select
from sqlalchemy.orm import Session

from arkraider.adapters.health import HealthChange, HealthKind
from arkraider.domain.events import Event, EventKind
from arkraider.domain.models import Availability, Condition
from arkraider.monitor import Alert, AlertDelivered, EventBus
from arkraider.storage.db import make_engine, migrate, sqlite_url
from arkraider.storage.schema import AlertRow, Base, Money, PurchaseRow, SystemEventRow, UtcDateTime
from arkraider.storage.store import HistoryStore
from tests.domain.factories import NOW, make_entry, make_offer, make_product


@pytest.fixture
def engine(tmp_path: Path) -> Iterator[Engine]:
    engine = make_engine(sqlite_url(tmp_path / "test.db"))
    migrate(engine)
    yield engine
    engine.dispose()


@pytest.fixture
def store(engine: Engine) -> HistoryStore:
    return HistoryStore(engine)


def event(kind: EventKind = EventKind.FIRST_SEEN, minutes: int = 0, **offer: object) -> Event:
    at = NOW + timedelta(minutes=minutes)
    return Event(
        kind=kind,
        entry_id="rtx-5080",
        offer=make_offer(observed_at=at, **offer),
        occurred_at=at,
        reason="test",
    )


class TestMigrations:
    def test_migrated_schema_matches_the_models(self, engine: Engine) -> None:
        with engine.connect() as connection:
            diff = compare_metadata(MigrationContext.configure(connection), Base.metadata)

        assert diff == []

    def test_migrate_twice_is_harmless(self, engine: Engine) -> None:
        migrate(engine)

        tables = set(inspect(engine).get_table_names())
        assert {"events", "alerts", "system_events", "purchases", "alembic_version"} <= tables

    def test_sqlite_runs_in_wal_mode_with_foreign_keys(self, engine: Engine) -> None:
        with engine.connect() as connection:
            assert connection.exec_driver_sql("PRAGMA journal_mode").scalar() == "wal"
            assert connection.exec_driver_sql("PRAGMA foreign_keys").scalar() == 1


class TestRoundTrip:
    def test_event_comes_back_unchanged(self, store: HistoryStore) -> None:
        original = Event(
            kind=EventKind.PRICE_CHANGED,
            entry_id="rtx-5080",
            offer=make_offer(
                product=make_product(variant="16GB"),
                price=Decimal("1099.99"),
                shipping=Decimal("4.99"),
                availability=Availability.PREORDER,
                condition=Condition.REFURBISHED,
                sold_by_shop=False,
                delivery_time="1-2 Tage",
            ),
            occurred_at=NOW,
            reason="total price 1200.00 € -> 1104.98 €",
            previous_total_price=Decimal("1200.00"),
            previous_availability=Availability.OUT_OF_STOCK,
        )

        store.record_event(original)

        assert store.events() == [original]

    def test_money_is_exact(self, store: HistoryStore) -> None:
        store.record_event(event(price=Decimal("0.10"), shipping=Decimal("0.20")))

        [back] = store.events()
        assert back.offer.total_price == Decimal("0.30")

    def test_filter_by_kind(self, store: HistoryStore) -> None:
        store.record_event(event())
        store.record_event(event(EventKind.HEARTBEAT, 60))

        assert [e.kind for e in store.events([EventKind.HEARTBEAT])] == [EventKind.HEARTBEAT]


class TestColumnTypes:
    def test_money_rejects_fractions_of_a_cent(self) -> None:
        with pytest.raises(ValueError, match="two decimal places"):
            Money().process_bind_param(Decimal("1.005"), None)  # type: ignore[arg-type]

    def test_naive_datetimes_are_rejected(self) -> None:
        with pytest.raises(ValueError, match="UTC-aware"):
            UtcDateTime().process_bind_param(NOW.replace(tzinfo=None), None)  # type: ignore[arg-type]

    def test_other_time_zones_are_stored_as_utc(self) -> None:
        berlin = NOW.astimezone(timezone(timedelta(hours=1)))

        stored = UtcDateTime().process_bind_param(berlin, None)  # type: ignore[arg-type]

        assert stored == NOW.replace(tzinfo=None)


class TestRestore:
    def test_latest_event_per_product(self, store: HistoryStore) -> None:
        store.record_event(event(price=Decimal("1300.00")))
        store.record_event(event(EventKind.PRICE_CHANGED, 5, price=Decimal("1250.00")))
        other = make_product(product_id="2", url="https://www.alternate.de/html/product/2")
        store.record_event(event(product=other))

        latest = {e.product_id: e for e in store.latest_events()}

        assert latest["100124310"].offer.price == Decimal("1250.00")
        assert latest["2"].kind is EventKind.FIRST_SEEN

    def test_alerts_since(self, store: HistoryStore) -> None:
        old, recent = event(EventKind.HIT), event(EventKind.HIT, 50)
        for e in (old, recent):
            store.record_event(e)
            store.record_alert(e)

        assert store.alerts_since(NOW + timedelta(minutes=30)) == [recent]

    def test_alert_needs_its_event(self, store: HistoryStore) -> None:
        with pytest.raises(LookupError, match="not stored"):
            store.record_alert(event(EventKind.HIT))


async def test_bus_subscription_stores_everything(store: HistoryStore) -> None:
    bus = EventBus()
    store.subscribe(bus)
    hit = event(EventKind.HIT)

    await bus.publish(hit)
    await bus.publish(Alert(entry=make_entry(), event=hit))
    await bus.publish(HealthChange("alternate", HealthKind.PAUSED, "429", NOW, NOW))

    assert store.events() == [hit]
    assert store.count(AlertRow) == 1
    assert store.count(SystemEventRow) == 1


def test_purchase(store: HistoryStore) -> None:
    e = event(EventKind.HIT)
    store.record_event(e)
    alert_id = store.record_alert(e)

    store.record_purchase(
        purchased_at=NOW,
        entry_id="rtx-5080",
        shop="alternate",
        price=Decimal("1169.00"),
        product_id="100124310",
        alert_id=alert_id,
        note="finally",
    )

    assert store.count(PurchaseRow) == 1


def delivery(engine: Engine) -> list[tuple[str | None, object]]:
    with Session(engine) as session:
        rows = session.scalars(select(AlertRow).order_by(AlertRow.id)).all()
        return [(row.channel, row.delivered_at) for row in rows]


class TestDelivery:
    def test_marks_the_newest_undelivered_alert_of_the_event(
        self, store: HistoryStore, engine: Engine
    ) -> None:
        hit, other = event(EventKind.HIT), event(EventKind.HIT, minutes=5)
        for e in (hit, other):
            store.record_event(e)
        store.record_alert(hit)
        store.record_alert(other)
        sent = NOW + timedelta(seconds=3)

        assert store.mark_alert_delivered(hit, "telegram", sent)

        assert delivery(engine) == [("telegram", sent), (None, None)]

    def test_nothing_left_to_mark(self, store: HistoryStore) -> None:
        hit = event(EventKind.HIT)
        store.record_event(hit)
        store.record_alert(hit)

        assert store.mark_alert_delivered(hit, "telegram", NOW)
        assert not store.mark_alert_delivered(hit, "other", NOW)
        assert not store.mark_alert_delivered(event(EventKind.BACK_IN_STOCK), "telegram", NOW)

    async def test_delivered_message_on_the_bus(self, store: HistoryStore, engine: Engine) -> None:
        bus = EventBus()
        store.subscribe(bus)
        hit = event(EventKind.HIT)

        await bus.publish(hit)
        await bus.publish(Alert(entry=make_entry(), event=hit))
        await bus.publish(AlertDelivered(hit, "telegram", NOW))

        assert delivery(engine) == [("telegram", NOW)]
