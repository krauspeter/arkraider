from datetime import timedelta
from decimal import Decimal

from arkraider.adapters.health import HealthChange, HealthKind
from arkraider.domain.events import Event, EventKind
from arkraider.domain.models import Availability, Condition
from arkraider.monitor import Alert
from arkraider.notifiers.format import format_alert, format_ops
from tests.domain.factories import NOW, make_entry, make_offer, make_product


def alert(kind: EventKind = EventKind.HIT, entry_name: str = "RTX 5080", **offer: object) -> Alert:
    event = Event(
        kind=kind, entry_id="rtx-5080", offer=make_offer(**offer), occurred_at=NOW, reason="t"
    )
    return Alert(entry=make_entry(name=entry_name), event=event)


def test_hit_shows_price_vs_msrp_shop_and_link() -> None:
    text = format_alert(alert(price=Decimal("1099.00")))

    assert text.splitlines() == [
        "<b>🎯 HIT</b> · RTX 5080",
        '<a href="https://www.alternate.de/html/product/100124310">ASUS GeForce RTX 5080</a>',
        "<b>1099.00 €</b> · MSRP 1169.00 € (-70.00 € / -6.0 %)",
        "alternate",
    ]


def test_above_msrp_with_shipping_and_delivery_time() -> None:
    text = format_alert(
        alert(
            kind=EventKind.BACK_IN_STOCK,
            price=Decimal("1200.00"),
            shipping=Decimal("6.99"),
            delivery_time="1-3 Werktage",
        )
    )

    assert text.startswith("<b>📦 BACK IN STOCK</b> · RTX 5080\n")
    assert "<b>1206.99 €</b> (incl. 6.99 € shipping) · MSRP 1169.00 € (+37.99 € / +3.2 %)" in text
    assert text.endswith("alternate · delivery: 1-3 Werktage")


def test_preorder_used_and_marketplace_are_marked() -> None:
    text = format_alert(
        alert(
            availability=Availability.PREORDER,
            condition=Condition.REFURBISHED,
            sold_by_shop=False,
        )
    )

    assert text.splitlines()[0].endswith(" · <b>pre-order</b>")
    assert text.endswith("alternate · refurbished · marketplace seller")


def test_shop_text_is_escaped() -> None:
    product = make_product(name='RTX <b>5080</b> & "Co"', url="https://example.com/p?a=1&b=<x>")
    text = format_alert(
        alert(entry_name="A<B", product=product, delivery_time="<script>soon</script>")
    )

    assert "<script>" not in text
    assert "&lt;script&gt;soon&lt;/script&gt;" in text
    assert "RTX &lt;b&gt;5080&lt;/b&gt; &amp; &quot;Co&quot;</a>" in text
    assert 'href="https://example.com/p?a=1&amp;b=%3Cx%3E"' in text
    assert "· A&lt;B" in text


def test_free_item_has_no_percentage() -> None:
    text = format_alert(
        Alert(
            entry=make_entry(msrp=Decimal(0)),
            event=Event(
                kind=EventKind.HIT,
                entry_id="rtx-5080",
                offer=make_offer(price=Decimal(0)),
                occurred_at=NOW,
                reason="t",
            ),
        )
    )

    assert "MSRP 0.00 € (0.00 €)" in text


def test_ops_messages() -> None:
    paused = HealthChange("alternate", HealthKind.PAUSED, "bot <x>", NOW, NOW + timedelta(hours=1))
    failing = HealthChange("alternate", HealthKind.FAILING, "5 failures", NOW)

    assert format_ops(paused).startswith("[OPS] alternate paused: bot &lt;x&gt; (until ")
    assert format_ops(failing) == "[OPS] alternate failing: 5 failures"
