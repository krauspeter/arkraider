"""Reading and writing history (REQ-105, REQ-106, REQ-114).

`HistoryStore` is synchronous: SQLite writes of a few rows take well under a
millisecond, so they run directly in the event loop. If that ever changes
(PostgreSQL over the network), the calls move into `asyncio.to_thread`.
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import datetime
from decimal import Decimal

from sqlalchemy import Engine, func, select, update
from sqlalchemy.orm import Session

from arkraider.adapters.health import HealthChange
from arkraider.domain.events import Event, EventKind
from arkraider.domain.models import Availability, Condition, Offer, Product
from arkraider.monitor.bus import EventBus
from arkraider.monitor.messages import Alert, AlertDelivered
from arkraider.storage.schema import AlertRow, EventRow, PurchaseRow, SystemEventRow


class HistoryStore:
    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def subscribe(self, bus: EventBus) -> None:
        """Subscribe before any notifier, so everything is stored before it is sent."""

        async def on_event(event: Event) -> None:
            self.record_event(event)

        async def on_alert(alert: Alert) -> None:
            self.record_alert(alert.event)

        async def on_delivered(delivered: AlertDelivered) -> None:
            self.mark_alert_delivered(delivered.event, delivered.channel, delivered.delivered_at)

        async def on_health(change: HealthChange) -> None:
            self.record_health(change)

        bus.subscribe(Event, on_event)
        bus.subscribe(Alert, on_alert)
        bus.subscribe(AlertDelivered, on_delivered)
        bus.subscribe(HealthChange, on_health)

    # -- writing -------------------------------------------------------------

    def record_event(self, event: Event) -> int:
        offer, product = event.offer, event.offer.product
        row = EventRow(
            occurred_at=event.occurred_at,
            kind=event.kind,
            entry_id=event.entry_id,
            reason=event.reason,
            shop=product.shop,
            product_id=product.product_id,
            product_name=product.name,
            url=str(product.url),
            ean=product.ean,
            variant=product.variant,
            price=offer.price,
            shipping=offer.shipping,
            currency=offer.currency,
            availability=offer.availability,
            condition=offer.condition,
            sold_by_shop=offer.sold_by_shop,
            delivery_time=offer.delivery_time,
            observed_at=offer.observed_at,
            previous_total_price=event.previous_total_price,
            previous_availability=event.previous_availability,
        )
        return self._add(row)

    def record_alert(self, event: Event) -> int:
        """Store an alert; the event it belongs to must have been recorded already."""
        with Session(self._engine) as session:
            event_id = session.scalars(
                select(EventRow.id)
                .where(
                    EventRow.entry_id == event.entry_id,
                    EventRow.shop == event.shop,
                    EventRow.product_id == event.product_id,
                    EventRow.kind == event.kind,
                    EventRow.occurred_at == event.occurred_at,
                )
                .order_by(EventRow.id.desc())
            ).first()
        if event_id is None:
            msg = f"alert for an event that was not stored: {event.kind} {event.product_id}"
            raise LookupError(msg)
        return self._add(
            AlertRow(
                event_id=event_id,
                created_at=event.occurred_at,
                entry_id=event.entry_id,
                kind=event.kind,
                shop=event.shop,
                product_id=event.product_id,
            )
        )

    def mark_alert_delivered(self, event: Event, channel: str, delivered_at: datetime) -> bool:
        """Fill in delivery for the newest undelivered alert of `event`.

        Returns False if there is none - e.g. a second channel delivered it already.
        """
        with Session(self._engine) as session, session.begin():
            alert_id = session.scalars(
                select(AlertRow.id)
                .where(
                    AlertRow.entry_id == event.entry_id,
                    AlertRow.shop == event.shop,
                    AlertRow.product_id == event.product_id,
                    AlertRow.kind == event.kind,
                    AlertRow.created_at == event.occurred_at,
                    AlertRow.delivered_at.is_(None),
                )
                .order_by(AlertRow.id.desc())
            ).first()
            if alert_id is None:
                return False
            session.execute(
                update(AlertRow)
                .where(AlertRow.id == alert_id)
                .values(channel=channel, delivered_at=delivered_at)
            )
            return True

    def record_health(self, change: HealthChange) -> int:
        return self._add(
            SystemEventRow(
                occurred_at=change.at,
                shop=change.shop,
                kind=change.kind,
                reason=change.reason,
                until=change.until,
            )
        )

    def record_purchase(
        self,
        *,
        purchased_at: datetime,
        entry_id: str,
        shop: str,
        price: Decimal,
        product_id: str | None = None,
        alert_id: int | None = None,
        note: str | None = None,
    ) -> int:
        return self._add(
            PurchaseRow(
                purchased_at=purchased_at,
                entry_id=entry_id,
                shop=shop,
                product_id=product_id,
                price=price,
                alert_id=alert_id,
                note=note,
            )
        )

    def _add(self, row: EventRow | AlertRow | SystemEventRow | PurchaseRow) -> int:
        with Session(self._engine) as session, session.begin():
            session.add(row)
            session.flush()
            return row.id

    # -- reading (restart) ---------------------------------------------------

    def latest_events(self) -> list[Event]:
        """The newest event per (entry, shop, product) - the state before a restart."""
        newest = (
            select(func.max(EventRow.id))
            .group_by(EventRow.entry_id, EventRow.shop, EventRow.product_id)
            .scalar_subquery()
        )
        with Session(self._engine) as session:
            rows = session.scalars(select(EventRow).where(EventRow.id.in_(newest))).all()
            return [_to_event(row) for row in rows]

    def alerts_since(self, since: datetime) -> list[Event]:
        """Events that raised an alert at or after `since` - to restore the cooldown."""
        with Session(self._engine) as session:
            rows = session.scalars(
                select(EventRow)
                .join(AlertRow, AlertRow.event_id == EventRow.id)
                .where(AlertRow.created_at >= since)
                .order_by(AlertRow.id)
            ).all()
            return [_to_event(row) for row in rows]

    def count(self, table: type[EventRow | AlertRow | SystemEventRow | PurchaseRow]) -> int:
        with Session(self._engine) as session:
            return session.scalar(select(func.count()).select_from(table)) or 0

    def events(self, kinds: Iterable[EventKind] = ()) -> list[Event]:
        """All events in order, optionally of some kinds - for tests and exports."""
        query = select(EventRow).order_by(EventRow.id)
        kinds = list(kinds)
        if kinds:
            query = query.where(EventRow.kind.in_(kinds))
        with Session(self._engine) as session:
            return [_to_event(row) for row in session.scalars(query)]


def _to_event(row: EventRow) -> Event:
    product = Product(
        shop=row.shop,
        product_id=row.product_id,
        name=row.product_name,
        url=row.url,  # type: ignore[arg-type]  # validated into HttpUrl
        ean=row.ean,
        variant=row.variant,
    )
    offer = Offer(
        product=product,
        price=row.price,
        shipping=row.shipping,
        availability=Availability(row.availability),
        condition=Condition(row.condition),
        sold_by_shop=row.sold_by_shop,
        delivery_time=row.delivery_time,
        observed_at=row.observed_at,
    )
    return Event(
        kind=EventKind(row.kind),
        entry_id=row.entry_id,
        offer=offer,
        occurred_at=row.occurred_at,
        reason=row.reason,
        previous_total_price=row.previous_total_price,
        previous_availability=(
            Availability(row.previous_availability) if row.previous_availability else None
        ),
    )
