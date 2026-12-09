"""Telegram message texts in HTML parse mode (REQ-071, REQ-081, REQ-087).

Everything a shop delivers (names, delivery times, URLs) is escaped: a product
called `RTX <5080>` must not break the message or inject markup.
"""

from __future__ import annotations

from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal
from html import escape

from arkraider.adapters.health import HealthChange, HealthKind
from arkraider.domain.events import EventKind
from arkraider.domain.models import Availability, Condition
from arkraider.monitor.messages import Alert


def format_alert(alert: Alert) -> str:
    """A short alert, readable on a phone lock screen:

    🎯 HIT · RTX 5080
    ASUS GeForce RTX 5080 (linked)
    1099.00 € · MSRP 1169.00 € (-70.00 € / -6.0 %)
    alternate · delivery: 1-3 days
    """
    entry, event = alert.entry, alert.event
    offer, product = event.offer, event.offer.product

    label = "🎯 HIT" if event.kind is EventKind.HIT else "📦 BACK IN STOCK"
    head = f"<b>{label}</b> · {escape(entry.name)}"
    if offer.availability is Availability.PREORDER:
        head += " · <b>pre-order</b>"

    price = f"<b>{_eur(offer.total_price)}</b>"
    if offer.shipping:
        price += f" (incl. {_eur(offer.shipping)} shipping)"
    price += f" · MSRP {_eur(entry.msrp)} {_difference(offer.total_price, entry.msrp)}"

    details = [escape(product.shop)]
    if offer.delivery_time:
        details.append(f"delivery: {escape(offer.delivery_time)}")
    if offer.condition is not Condition.NEW:
        details.append(str(offer.condition))
    if not offer.sold_by_shop:
        details.append("marketplace seller")

    link = f'<a href="{escape(str(product.url))}">{escape(product.name)}</a>'
    return "\n".join([head, link, price, " · ".join(details)])


def format_ops(change: HealthChange) -> str:
    text = f"[OPS] {escape(change.shop)} {change.kind}: {escape(change.reason)}"
    if change.kind is HealthKind.PAUSED and change.until is not None:
        text += f" (until {_local(change.until)})"
    return text


def _eur(amount: Decimal) -> str:
    return f"{amount:.2f} €"


def _difference(total: Decimal, msrp: Decimal) -> str:
    diff = total - msrp
    sign = "+" if diff > 0 else ""
    text = f"{sign}{diff:.2f} €"
    if msrp > 0:
        pct = (diff / msrp * 100).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
        text += f" / {sign}{pct} %"
    return f"({text})"


def _local(moment: datetime) -> str:
    """Stored in UTC, shown in local time (REQ-112)."""
    return moment.astimezone().strftime("%Y-%m-%d %H:%M")
