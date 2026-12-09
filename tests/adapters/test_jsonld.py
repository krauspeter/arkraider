import json
from decimal import Decimal
from typing import Any

import pytest

from arkraider.adapters import ParserError
from arkraider.adapters.jsonld import offer_from_html
from arkraider.domain.models import Availability, Condition
from tests.domain.factories import NOW

URL = "https://shop.example/p/1"


def page(*blocks: object) -> str:
    scripts = "".join(
        f'<script type="application/ld+json">{json.dumps(b)}</script>' for b in blocks
    )
    return f"<html><head>{scripts}</head><body></body></html>"


def product(**offer: Any) -> dict[str, Any]:
    base_offer: dict[str, Any] = {
        "@type": "Offer",
        "price": "499.00",
        "priceCurrency": "EUR",
        "availability": "https://schema.org/InStock",
    }
    base_offer.update(offer)
    return {"@type": "Product", "name": "Switch 2", "sku": "42", "offers": base_offer}


def parse(html: str) -> Any:
    return offer_from_html(
        html, shop="example", url=URL, observed_at=NOW, shop_sellers=["Example GmbH"]
    )


def test_minimal_product() -> None:
    offer = parse(page(product()))

    assert offer.product.product_id == "42"
    assert str(offer.product.url) == URL
    assert offer.price == Decimal("499.00")
    assert offer.availability is Availability.IN_STOCK
    assert offer.condition is Condition.NEW
    assert offer.shipping is None
    assert offer.delivery_time is None
    assert offer.sold_by_shop


def test_product_inside_graph_and_list() -> None:
    html = page({"@graph": [{"@type": "BreadcrumbList"}, [product()]]})

    assert parse(html).product.name == "Switch 2"


def test_invalid_json_blocks_are_skipped() -> None:
    html = '<script type="application/ld+json">{broken</script>' + page(product())

    assert parse(html).price == Decimal("499.00")


def test_first_of_several_offers_is_used() -> None:
    data = product()
    data["offers"] = [data["offers"], {**data["offers"], "price": "1.00"}]

    assert parse(page(data)).price == Decimal("499.00")


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("PreOrder", Availability.PREORDER),
        ("http://schema.org/OutOfStock", Availability.OUT_OF_STOCK),
        ("https://schema.org/BackOrder/", Availability.IN_STOCK),
        ("SoldOut", Availability.OUT_OF_STOCK),
        ("SomethingNew", Availability.UNKNOWN),
    ],
)
def test_availability_terms(value: str, expected: Availability) -> None:
    assert parse(page(product(availability=value))).availability is expected


def test_used_condition() -> None:
    offer = parse(page(product(itemCondition="https://schema.org/UsedCondition")))

    assert offer.condition is Condition.USED


def test_marketplace_seller_is_detected() -> None:
    offer = parse(page(product(seller={"name": "Gadget Reseller Ltd"})))

    assert not offer.sold_by_shop


def test_shop_seller_matches_case_insensitively() -> None:
    assert parse(page(product(seller={"name": "EXAMPLE GMBH"}))).sold_by_shop


def test_shipping_rate_and_delivery_time() -> None:
    details = {
        "shippingRate": {"value": 4.99},
        "deliveryTime": {
            "handlingTime": {"minValue": 1, "maxValue": 1},
            "transitTime": {"minValue": 2, "maxValue": 2},
        },
    }
    offer = parse(page(product(shippingDetails=[details])))

    assert offer.shipping == Decimal("4.99")
    assert offer.delivery_time == "3 Tage"


def test_incomplete_delivery_time_is_ignored() -> None:
    details = {"deliveryTime": {"transitTime": {"minValue": 1, "maxValue": 2}}}

    assert parse(page(product(shippingDetails=details))).delivery_time is None


def test_invalid_gtin_is_dropped_not_fatal() -> None:
    data = product()
    data["gtin13"] = "1234567890123"  # wrong check digit

    assert parse(page(data)).product.ean is None


def test_brand_is_not_duplicated() -> None:
    data = product()
    data["name"] = "Nintendo Switch 2"
    data["brand"] = "Nintendo"

    assert parse(page(data)).product.name == "Nintendo Switch 2"


def test_page_without_product_is_a_parser_error() -> None:
    with pytest.raises(ParserError, match=r"no schema\.org Product"):
        parse(page({"@type": "BreadcrumbList"}))


def test_product_without_price_is_a_parser_error() -> None:
    data = product()
    del data["offers"]["price"]

    with pytest.raises(ParserError, match="unexpected JSON-LD: KeyError"):
        parse(page(data))
