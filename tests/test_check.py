from collections.abc import Callable
from typing import Any

import pytest
import respx
from httpx import Response
from typer.testing import CliRunner

from arkraider import cli
from arkraider.adapters import BotProtectionError, ParserError, RobotsDisallowedError
from arkraider.adapters.alternate import AlternateAdapter
from arkraider.check import check_page
from arkraider.domain.clock import FrozenClock
from tests.adapters.conftest import FakeSleep, fixture_html
from tests.domain.factories import NOW
from tests.monitor.fakes import CATEGORY

ROBOTS = "https://www.alternate.de/robots.txt"
PRODUCT = "https://www.alternate.de/html/product/100124310"

runner = CliRunner()


@pytest.fixture
def no_wait(monkeypatch: pytest.MonkeyPatch) -> None:
    """Let the CLI use a frozen clock and fake sleep instead of waiting for the rate limiter."""
    clock = FrozenClock(NOW)
    original: Callable[..., Any] = check_page

    async def fast(shop: str, url: str) -> list[str]:
        result: list[str] = await original(shop, url, clock=clock, sleep=FakeSleep(clock))
        return result

    monkeypatch.setattr(cli, "check_page", fast)


def test_alternate_tells_product_from_category_pages() -> None:
    assert AlternateAdapter.is_product_url(PRODUCT)
    assert AlternateAdapter.is_product_url(PRODUCT + "?campaign=x")
    assert not AlternateAdapter.is_product_url(CATEGORY)
    assert not AlternateAdapter.is_product_url("https://www.alternate.de/?q=/html/product/1")


class TestCheckPage:
    async def test_category_page_lists_the_cheapest(self, respx_mock: respx.MockRouter) -> None:
        respx_mock.get(ROBOTS).mock(return_value=Response(404))
        respx_mock.get(f"{CATEGORY}?s=price_asc").mock(
            return_value=Response(200, text=fixture_html("alternate/listing-rtx5080.html"))
        )
        clock = FrozenClock(NOW)

        lines = await check_page("alternate", CATEGORY, clock=clock, sleep=FakeSleep(clock))

        assert lines[0] == "Category page: 24 products, the 10 cheapest:"
        assert len(lines) == 11
        prices = [float(line.split("€")[0]) for line in lines[1:]]
        assert prices == sorted(prices)
        assert "out_of_stock  PNY GeForce RTX 5080 OC" in lines[1]

    async def test_product_page_shows_the_full_offer(self, respx_mock: respx.MockRouter) -> None:
        respx_mock.get(ROBOTS).mock(return_value=Response(404))
        respx_mock.get(PRODUCT).mock(
            return_value=Response(200, text=fixture_html("alternate/product-in-stock.html"))
        )
        clock = FrozenClock(NOW)

        lines = await check_page("alternate", PRODUCT, clock=clock, sleep=FakeSleep(clock))

        text = "\n".join(lines)
        assert lines[0] == "Product page:"
        assert "ASUS GeForce RTX 5060 Ti DUAL OC 16GB, Grafikkarte" in text
        assert "Price:        882.00 €" in text
        assert "EAN:          4711387994306" in text
        assert "Sold by shop: yes" in text

    async def test_robots_disallow_is_never_requested(self, respx_mock: respx.MockRouter) -> None:
        respx_mock.get(ROBOTS).mock(return_value=Response(200, text="User-agent: *\nDisallow: /"))
        page = respx_mock.get(PRODUCT)
        clock = FrozenClock(NOW)

        with pytest.raises(RobotsDisallowedError):
            await check_page("alternate", PRODUCT, clock=clock, sleep=FakeSleep(clock))

        assert not page.called


class TestCheckCommand:
    @pytest.mark.usefixtures("no_wait")
    def test_prints_the_parsed_page(self, respx_mock: respx.MockRouter) -> None:
        respx_mock.get(ROBOTS).mock(return_value=Response(404))
        respx_mock.get(PRODUCT).mock(
            return_value=Response(200, text=fixture_html("alternate/product-in-stock.html"))
        )

        result = runner.invoke(cli.app, ["check", "alternate", PRODUCT])

        assert result.exit_code == 0
        assert "Total:        882.00 €" in result.stdout

    @pytest.mark.usefixtures("no_wait")
    @pytest.mark.parametrize(
        ("robots", "page", "expected"),
        [
            ("User-agent: *\nDisallow: /", Response(200), "Not allowed by robots.txt"),
            ("", Response(429), "Bot protection - stopped, not bypassed"),
            ("", Response(200, text="<html></html>"), "Parser error"),
            ("", Response(404), "Could not load the page: HTTP 404"),
        ],
    )
    def test_errors_are_explained(
        self, respx_mock: respx.MockRouter, robots: str, page: Response, expected: str
    ) -> None:
        respx_mock.get(ROBOTS).mock(return_value=Response(200, text=robots))
        respx_mock.get(f"{CATEGORY}?s=price_asc").mock(return_value=page)

        result = runner.invoke(cli.app, ["check", "alternate", CATEGORY])

        assert result.exit_code == 1
        assert expected in result.stderr

    def test_unknown_shop(self) -> None:
        result = runner.invoke(cli.app, ["check", "nope", CATEGORY])

        assert result.exit_code == 1
        assert "no adapter for shop 'nope'" in result.stderr


def test_error_labels_cover_the_adapter_errors() -> None:
    for error in (RobotsDisallowedError, BotProtectionError, ParserError):
        assert error in cli._ERROR_LABELS
