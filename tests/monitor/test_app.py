import asyncio
from datetime import timedelta
from pathlib import Path

import respx
from httpx import Response
from typer.testing import CliRunner

from arkraider.adapters.health import HealthChange, HealthKind
from arkraider.app import format_alert, format_health, run_monitor
from arkraider.cli import app
from arkraider.config import Settings, Watchlist
from arkraider.domain.clock import FrozenClock
from arkraider.domain.events import Event, EventKind
from arkraider.domain.models import Availability
from arkraider.monitor import Alert
from arkraider.storage.db import make_engine, sqlite_url
from arkraider.storage.store import HistoryStore
from tests.adapters.conftest import FakeSleep, fixture_html
from tests.domain.factories import NOW, make_entry, make_offer
from tests.monitor.fakes import CATEGORY

runner = CliRunner()


def settings(tmp_path: Path) -> Settings:
    return Settings(_env_file=None, data_dir=tmp_path)


async def test_one_round_against_mocked_alternate(
    tmp_path: Path, respx_mock: respx.MockRouter
) -> None:
    respx_mock.get("https://www.alternate.de/robots.txt").mock(return_value=Response(404))
    respx_mock.get(f"{CATEGORY}?s=price_asc").mock(
        return_value=Response(200, text=fixture_html("alternate/listing-rtx5080.html"))
    )
    clock = FrozenClock(NOW)
    lines: list[str] = []

    await run_monitor(
        settings(tmp_path),
        Watchlist(version=1, entries=[make_entry()]),
        lines.append,
        once=True,
        clock=clock,
        sleep=FakeSleep(clock),
    )

    assert len(lines) == 1
    assert "round: 1 polled, 0 skipped, 0 failed" in lines[0]


async def test_second_start_restores_from_history(
    tmp_path: Path, respx_mock: respx.MockRouter
) -> None:
    respx_mock.get("https://www.alternate.de/robots.txt").mock(return_value=Response(404))
    respx_mock.get(f"{CATEGORY}?s=price_asc").mock(
        return_value=Response(200, text=fixture_html("alternate/listing-rtx5080.html"))
    )
    clock = FrozenClock(NOW)
    watchlist = Watchlist(version=1, entries=[make_entry()])
    lines: list[str] = []

    for _ in range(2):
        await run_monitor(
            settings(tmp_path),
            watchlist,
            lines.append,
            once=True,
            clock=clock,
            sleep=FakeSleep(clock),
        )

    assert lines[1].startswith("Restored the last state of 24 offers")
    engine = make_engine(sqlite_url(tmp_path / "arkraider.db"))
    try:
        assert len(HistoryStore(engine).events()) == 24  # nothing written twice
    finally:
        engine.dispose()


async def test_run_forever_stops_on_event(tmp_path: Path, respx_mock: respx.MockRouter) -> None:
    respx_mock.get("https://www.alternate.de/robots.txt").mock(return_value=Response(404))
    respx_mock.get(f"{CATEGORY}?s=price_asc").mock(return_value=Response(200, text="<html/>"))
    clock = FrozenClock(NOW)
    stop = asyncio.Event()
    lines: list[str] = []

    def out(line: str) -> None:
        lines.append(line)
        stop.set()

    await run_monitor(
        settings(tmp_path),
        Watchlist(version=1, entries=[make_entry()]),
        out,
        clock=clock,
        sleep=FakeSleep(clock),
        stop=stop,
    )

    assert lines[0].startswith("[OPS] alternate paused: parser error")
    assert any((tmp_path / "snapshots" / "alternate").iterdir())


def test_alert_format() -> None:
    offer = make_offer(price=1099, shipping=0)
    event = Event(
        kind=EventKind.HIT, entry_id="rtx-5080", offer=offer, occurred_at=NOW, reason="hit"
    )

    text = format_alert(Alert(entry=make_entry(), event=event))

    assert text.startswith("[ALERT] HIT rtx-5080: ASUS GeForce RTX 5080 - 1099.00 €")
    assert "(MSRP 1169.00 €) at alternate" in text


def test_preorder_restock_format() -> None:
    offer = make_offer(availability=Availability.PREORDER)
    event = Event(
        kind=EventKind.BACK_IN_STOCK, entry_id="x", offer=offer, occurred_at=NOW, reason="back"
    )

    assert "[ALERT] BACK IN STOCK (pre-order) x" in format_alert(
        Alert(entry=make_entry(id="x"), event=event)
    )


def test_health_format() -> None:
    paused = HealthChange("alternate", HealthKind.PAUSED, "bot", NOW, NOW + timedelta(hours=1))
    recovered = HealthChange("alternate", HealthKind.RECOVERED, "ok", NOW, None)

    assert format_health(paused).startswith("[OPS] alternate paused: bot (until ")
    assert format_health(recovered) == "[OPS] alternate recovered: ok"


def test_cli_rejects_unknown_shop(tmp_path: Path) -> None:
    watchlist = tmp_path / "w.yaml"
    watchlist.write_text(
        "version: 1\nentries:\n  - id: x\n    name: X\n    msrp: 10\n    shops:\n"
        "      nope:\n        category_urls: [https://nope.example/c]\n",
        encoding="utf-8",
    )

    result = runner.invoke(app, ["run", "-w", str(watchlist)])

    assert result.exit_code == 1
    assert "no adapter for shop(s) nope (known: alternate" in result.output
