from decimal import Decimal

import pytest
import respx
from httpx import Response

from arkraider.adapters import ParserError, adapter_class
from arkraider.adapters.alternate import (
    AlternateAdapter,
    _availability,
    _parse_price,
    listing_url,
    parse_listing,
)
from arkraider.adapters.http import PoliteClient
from arkraider.domain.clock import FrozenClock
from arkraider.domain.models import Availability, Condition
from tests.adapters.conftest import fixture_html
from tests.domain.factories import NOW

CATEGORY = "https://www.alternate.de/Grafikkarten/NVIDIA-Grafikkarten/RTX-5080"
PRODUCT = "https://www.alternate.de/ASUS/GeForce-RTX-5060-Ti-DUAL-OC-16GB-Grafikkarte/html/product/100124310"


class TestListingUrl:
    def test_adds_price_ascending_sort(self) -> None:
        assert listing_url(CATEGORY) == f"{CATEGORY}?s=price_asc"

    def test_replaces_sort_and_drops_paging(self) -> None:
        url = f"{CATEGORY}?listing=0&page=2&s=default#top"

        assert listing_url(url) == f"{CATEGORY}?listing=0&s=price_asc"


class TestParseListing:
    def test_reads_all_product_boxes(self) -> None:
        items = parse_listing(
            fixture_html("alternate/listing-rtx5080.html"), url=CATEGORY, observed_at=NOW
        )

        assert len(items) == 24
        counts = {a: sum(i.availability is a for i in items) for a in Availability}
        assert counts[Availability.IN_STOCK] == 14
        assert counts[Availability.OUT_OF_STOCK] == 10
        assert counts[Availability.UNKNOWN] == 0

    def test_first_box_in_detail(self) -> None:
        item = parse_listing(
            fixture_html("alternate/listing-rtx5080.html"), url=CATEGORY, observed_at=NOW
        )[0]

        assert item.product.shop == "alternate"
        assert item.product.product_id == "100108203"
        assert item.product.name == "ASUS GeForce RTX 5080 PRIME OC, Grafikkarte"
        assert str(item.product.url) == (
            "https://www.alternate.de/ASUS/GeForce-RTX-5080-PRIME-OC-Grafikkarte/html/product/100108203"
        )
        assert item.price == Decimal("2195.00")
        assert item.availability is Availability.IN_STOCK
        assert item.observed_at == NOW

    def test_unavailable_consoles(self) -> None:
        items = parse_listing(
            fixture_html("alternate/listing-ps5pro.html"), url=CATEGORY, observed_at=NOW
        )

        assert len(items) == 3
        assert {i.availability for i in items} == {Availability.OUT_OF_STOCK}
        assert any(
            i.product.name.startswith("Sony Interactive Entertainment PlayStation 5 Pro")
            for i in items
        )

    def test_page_without_product_boxes_is_a_parser_error(self) -> None:
        html = "<html><body><h1>Neues Layout</h1></body></html>"

        with pytest.raises(ParserError, match="no product boxes") as caught:
            parse_listing(html, url=CATEGORY, observed_at=NOW)
        assert caught.value.html == html
        assert caught.value.url == CATEGORY

    def test_box_without_price_names_the_box(self) -> None:
        html = fixture_html("alternate/listing-ps5pro.html")
        second = html.index('class="price "', html.index('class="price "') + 1)
        html = html[:second] + 'class="preis"' + html[second + len('class="price "') :]

        with pytest.raises(ParserError, match="product box 2: no price"):
            parse_listing(html, url=CATEGORY, observed_at=NOW)

    def test_box_without_product_id(self) -> None:
        html = fixture_html("alternate/listing-ps5pro.html").replace("/html/product/", "/p/", 1)

        with pytest.raises(ParserError, match="product box 1: no product id"):
            parse_listing(html, url=CATEGORY, observed_at=NOW)

    @pytest.mark.parametrize(
        ("selector", "message"),
        [("product-name", "no product name"), ("delivery-info", "no delivery info")],
    )
    def test_box_missing_other_fields(self, selector: str, message: str) -> None:
        html = fixture_html("alternate/listing-ps5pro.html").replace(selector, "renamed")

        with pytest.raises(ParserError, match=message):
            parse_listing(html, url=CATEGORY, observed_at=NOW)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("€ 2.195,00", Decimal("2195.00")),
        ("€ 899,99", Decimal("899.99")),
        ("1.234.567,89 €", Decimal("1234567.89")),
        ("ab € 5,00*", Decimal("5.00")),
        ("Preis auf Anfrage", None),
    ],
)
def test_price_parsing(text: str, expected: Decimal | None) -> None:
    assert _parse_price(text) == expected


@pytest.mark.parametrize(
    ("text", "style", "expected"),
    [
        ("Sofort verfügbar", "color:var(--availability-GREEN);", Availability.IN_STOCK),
        ("Auf Lager", "", Availability.IN_STOCK),
        ("In 3 Tagen versandfertig", "", Availability.IN_STOCK),
        ("Artikel kann derzeit nicht gekauft werden", "", Availability.OUT_OF_STOCK),
        ("Derzeit nicht verfügbar", "", Availability.OUT_OF_STOCK),
        ("Vorbestellbar", "", Availability.PREORDER),
        ("Erscheint am 01.02.2027", "", Availability.PREORDER),
        ("Liefertermin unbekannt", "", Availability.UNKNOWN),
    ],
)
def test_availability_texts(text: str, style: str, expected: Availability) -> None:
    assert _availability(text, style) is expected


def test_adapter_is_registered() -> None:
    assert adapter_class("alternate") is AlternateAdapter


class TestAdapterOverHttp:
    async def test_fetch_listing_requests_sorted_first_page(
        self, client: PoliteClient, clock: FrozenClock, respx_mock: respx.MockRouter
    ) -> None:
        respx_mock.get("https://www.alternate.de/robots.txt").mock(
            return_value=Response(200, text="User-agent: *\nDisallow: /rest/\n")
        )
        route = respx_mock.get(f"{CATEGORY}?s=price_asc").mock(
            return_value=Response(200, text=fixture_html("alternate/listing-rtx5080.html"))
        )

        items = await AlternateAdapter(client, clock).fetch_listing(CATEGORY)

        assert route.called
        assert len(items) == 24

    async def test_fetch_offer_reads_json_ld(
        self, client: PoliteClient, clock: FrozenClock, respx_mock: respx.MockRouter
    ) -> None:
        respx_mock.get("https://www.alternate.de/robots.txt").mock(return_value=Response(404))
        respx_mock.get(PRODUCT).mock(
            return_value=Response(200, text=fixture_html("alternate/product-in-stock.html"))
        )

        offer = await AlternateAdapter(client, clock).fetch_offer(PRODUCT)

        assert offer.product.name == "ASUS GeForce RTX 5060 Ti DUAL OC 16GB, Grafikkarte"
        assert offer.product.product_id == "100124310"
        assert offer.product.ean == "4711387994306"  # Alternate puts it into gtin8
        assert offer.price == Decimal("882.00")
        assert offer.shipping == Decimal("0.00")
        assert offer.availability is Availability.IN_STOCK
        assert offer.condition is Condition.NEW
        assert offer.sold_by_shop
        assert offer.delivery_time == "1-2 Tage"
        assert offer.observed_at == clock.now()  # after waiting for the rate limiter

    async def test_out_of_stock_product(
        self, client: PoliteClient, clock: FrozenClock, respx_mock: respx.MockRouter
    ) -> None:
        url = "https://www.alternate.de/Sony-Interactive-Entertainment/PlayStation-5-Pro-2-TB-E-Chassis-Spielkonsole/html/product/100160951"
        respx_mock.get("https://www.alternate.de/robots.txt").mock(return_value=Response(404))
        respx_mock.get(url).mock(
            return_value=Response(200, text=fixture_html("alternate/product-out-of-stock.html"))
        )

        offer = await AlternateAdapter(client, clock).fetch_offer(url)

        assert offer.availability is Availability.OUT_OF_STOCK
        assert offer.price == Decimal("899.99")
        assert offer.product.ean == "0711719024040"
