"""Initial schema: events, alerts, system events, purchases

Revision ID: 7a9da4fd06ff
Revises:
Create Date: 2026-12-09 17:12:34.820717
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

import arkraider.storage.schema

revision: str = "7a9da4fd06ff"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "events",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("occurred_at", arkraider.storage.schema.UtcDateTime(), nullable=False),
        sa.Column("kind", sa.String(length=32), nullable=False),
        sa.Column("entry_id", sa.String(length=64), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("shop", sa.String(length=64), nullable=False),
        sa.Column("product_id", sa.String(length=64), nullable=False),
        sa.Column("product_name", sa.Text(), nullable=False),
        sa.Column("url", sa.Text(), nullable=False),
        sa.Column("ean", sa.String(length=14), nullable=True),
        sa.Column("variant", sa.String(length=64), nullable=True),
        sa.Column("price", arkraider.storage.schema.Money(), nullable=False),
        sa.Column("shipping", arkraider.storage.schema.Money(), nullable=True),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("availability", sa.String(length=16), nullable=False),
        sa.Column("condition", sa.String(length=16), nullable=False),
        sa.Column("sold_by_shop", sa.Boolean(), nullable=False),
        sa.Column("delivery_time", sa.String(length=64), nullable=True),
        sa.Column("observed_at", arkraider.storage.schema.UtcDateTime(), nullable=False),
        sa.Column("previous_total_price", arkraider.storage.schema.Money(), nullable=True),
        sa.Column("previous_availability", sa.String(length=16), nullable=True),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_events")),
    )
    with op.batch_alter_table("events", schema=None) as batch_op:
        batch_op.create_index(
            batch_op.f("ix_events_entry_id_shop_product_id_id"),
            ["entry_id", "shop", "product_id", "id"],
            unique=False,
        )
        batch_op.create_index(batch_op.f("ix_events_occurred_at"), ["occurred_at"], unique=False)

    op.create_table(
        "system_events",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("occurred_at", arkraider.storage.schema.UtcDateTime(), nullable=False),
        sa.Column("shop", sa.String(length=64), nullable=False),
        sa.Column("kind", sa.String(length=32), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("until", arkraider.storage.schema.UtcDateTime(), nullable=True),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_system_events")),
    )
    op.create_table(
        "alerts",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("event_id", sa.Integer(), nullable=False),
        sa.Column("created_at", arkraider.storage.schema.UtcDateTime(), nullable=False),
        sa.Column("entry_id", sa.String(length=64), nullable=False),
        sa.Column("kind", sa.String(length=32), nullable=False),
        sa.Column("shop", sa.String(length=64), nullable=False),
        sa.Column("product_id", sa.String(length=64), nullable=False),
        sa.Column("channel", sa.String(length=32), nullable=True),
        sa.Column("delivered_at", arkraider.storage.schema.UtcDateTime(), nullable=True),
        sa.Column("feedback", sa.String(length=32), nullable=True),
        sa.ForeignKeyConstraint(
            ["event_id"], ["events.id"], name=op.f("fk_alerts_event_id_events")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_alerts")),
    )
    with op.batch_alter_table("alerts", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_alerts_created_at"), ["created_at"], unique=False)

    op.create_table(
        "purchases",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("purchased_at", arkraider.storage.schema.UtcDateTime(), nullable=False),
        sa.Column("entry_id", sa.String(length=64), nullable=False),
        sa.Column("shop", sa.String(length=64), nullable=False),
        sa.Column("product_id", sa.String(length=64), nullable=True),
        sa.Column("price", arkraider.storage.schema.Money(), nullable=False),
        sa.Column("alert_id", sa.Integer(), nullable=True),
        sa.Column("note", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(
            ["alert_id"], ["alerts.id"], name=op.f("fk_purchases_alert_id_alerts")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_purchases")),
    )


def downgrade() -> None:
    op.drop_table("purchases")
    with op.batch_alter_table("alerts", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_alerts_created_at"))

    op.drop_table("alerts")
    op.drop_table("system_events")
    with op.batch_alter_table("events", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_events_occurred_at"))
        batch_op.drop_index(batch_op.f("ix_events_entry_id_shop_product_id_id"))

    op.drop_table("events")
