"""Database schema (REQ-103, REQ-104, REQ-105, REQ-112, REQ-114).

History is append-only: rows are inserted, never updated - the only exception is
an alert's delivery and feedback columns, which are filled in after sending.

Money is stored as integer cents and timestamps as naive UTC, so SQLite keeps
both exact and the schema moves to PostgreSQL unchanged.
"""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy import DateTime, ForeignKey, Index, Integer, MetaData, String, Text
from sqlalchemy.engine import Dialect
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy.types import TypeDecorator

from arkraider.domain.models import CENT


class Money(TypeDecorator[Decimal]):
    """Euro amount as integer cents."""

    impl = Integer
    cache_ok = True

    def process_bind_param(self, value: Decimal | None, dialect: Dialect) -> int | None:
        if value is None:
            return None
        cents = value * 100
        if cents != cents.to_integral_value():
            msg = f"{value} has more than two decimal places"
            raise ValueError(msg)
        return int(cents)

    def process_result_value(self, value: int | None, dialect: Dialect) -> Decimal | None:
        return None if value is None else (Decimal(value) * CENT).quantize(CENT)


class UtcDateTime(TypeDecorator[datetime]):
    """Aware UTC datetime in, aware UTC datetime out (stored without time zone)."""

    impl = DateTime
    cache_ok = True

    def process_bind_param(self, value: datetime | None, dialect: Dialect) -> datetime | None:
        if value is None:
            return None
        if value.tzinfo is None:
            msg = "naive datetime - store UTC-aware timestamps only"
            raise ValueError(msg)
        return value.astimezone(UTC).replace(tzinfo=None)

    def process_result_value(self, value: datetime | None, dialect: Dialect) -> datetime | None:
        return None if value is None else value.replace(tzinfo=UTC)


NAMING = {
    "ix": "ix_%(table_name)s_%(column_0_N_name)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING)


class EventRow(Base):
    """One domain event with a full copy of the offer it was observed on."""

    __tablename__ = "events"

    id: Mapped[int] = mapped_column(primary_key=True)
    occurred_at: Mapped[datetime] = mapped_column(UtcDateTime())
    kind: Mapped[str] = mapped_column(String(32))
    entry_id: Mapped[str] = mapped_column(String(64))
    reason: Mapped[str] = mapped_column(Text)

    shop: Mapped[str] = mapped_column(String(64))
    product_id: Mapped[str] = mapped_column(String(64))
    product_name: Mapped[str] = mapped_column(Text)
    url: Mapped[str] = mapped_column(Text)
    ean: Mapped[str | None] = mapped_column(String(14))
    variant: Mapped[str | None] = mapped_column(String(64))

    price: Mapped[Decimal] = mapped_column(Money())
    shipping: Mapped[Decimal | None] = mapped_column(Money())
    currency: Mapped[str] = mapped_column(String(3))
    availability: Mapped[str] = mapped_column(String(16))
    condition: Mapped[str] = mapped_column(String(16))
    sold_by_shop: Mapped[bool]
    delivery_time: Mapped[str | None] = mapped_column(String(64))
    observed_at: Mapped[datetime] = mapped_column(UtcDateTime())

    previous_total_price: Mapped[Decimal | None] = mapped_column(Money())
    previous_availability: Mapped[str | None] = mapped_column(String(16))

    __table_args__ = (
        Index(None, "entry_id", "shop", "product_id", "id"),
        Index(None, "occurred_at"),
    )


class AlertRow(Base):
    """An alert raised for an event; delivery and feedback are filled in later (E09a, M1b)."""

    __tablename__ = "alerts"

    id: Mapped[int] = mapped_column(primary_key=True)
    event_id: Mapped[int] = mapped_column(ForeignKey("events.id"))
    created_at: Mapped[datetime] = mapped_column(UtcDateTime())
    entry_id: Mapped[str] = mapped_column(String(64))
    kind: Mapped[str] = mapped_column(String(32))
    shop: Mapped[str] = mapped_column(String(64))
    product_id: Mapped[str] = mapped_column(String(64))
    channel: Mapped[str | None] = mapped_column(String(32))
    delivered_at: Mapped[datetime | None] = mapped_column(UtcDateTime())
    feedback: Mapped[str | None] = mapped_column(String(32))

    __table_args__ = (Index(None, "created_at"),)


class SystemEventRow(Base):
    """Adapter health changes: pauses, failures, recoveries (REQ-049, REQ-053)."""

    __tablename__ = "system_events"

    id: Mapped[int] = mapped_column(primary_key=True)
    occurred_at: Mapped[datetime] = mapped_column(UtcDateTime())
    shop: Mapped[str] = mapped_column(String(64))
    kind: Mapped[str] = mapped_column(String(32))
    reason: Mapped[str] = mapped_column(Text)
    until: Mapped[datetime | None] = mapped_column(UtcDateTime())


class PurchaseRow(Base):
    """A purchase the owner made after an alert (REQ-105) - entered by hand."""

    __tablename__ = "purchases"

    id: Mapped[int] = mapped_column(primary_key=True)
    purchased_at: Mapped[datetime] = mapped_column(UtcDateTime())
    entry_id: Mapped[str] = mapped_column(String(64))
    shop: Mapped[str] = mapped_column(String(64))
    product_id: Mapped[str | None] = mapped_column(String(64))
    price: Mapped[Decimal] = mapped_column(Money())
    alert_id: Mapped[int | None] = mapped_column(ForeignKey("alerts.id"))
    note: Mapped[str | None] = mapped_column(Text)
