"""The operation pieces wired into `run_monitor` (E10a)."""

import asyncio
from pathlib import Path
from typing import Any

import pytest
import respx
from httpx import Response
from structlog.testing import capture_logs

from arkraider.app import _log_handler_error, run_monitor
from arkraider.config import Settings, Watchlist
from arkraider.domain.clock import FrozenClock
from arkraider.monitor import RoundCompleted
from arkraider.ops.backup import list_backups
from tests.adapters.conftest import FakeSleep, fixture_html
from tests.domain.factories import NOW, make_entry
from tests.monitor.fakes import CATEGORY

PING = "https://hc-ping.com/check-id"


@pytest.fixture
def shop(respx_mock: respx.MockRouter) -> respx.MockRouter:
    respx_mock.get("https://www.alternate.de/robots.txt").mock(return_value=Response(404))
    respx_mock.get(f"{CATEGORY}?s=price_asc").mock(
        return_value=Response(200, text=fixture_html("alternate/listing-rtx5080.html"))
    )
    return respx_mock


async def run(tmp_path: Path, *, once: bool = True, **settings: Any) -> list[str]:
    clock = FrozenClock(NOW)
    lines: list[str] = []
    stop = asyncio.Event()

    def out(line: str) -> None:
        lines.append(line)
        stop.set()  # one round is enough

    await run_monitor(
        Settings(_env_file=None, data_dir=tmp_path, **settings),
        Watchlist(version=1, entries=[make_entry()]),
        out,
        once=once,
        clock=clock,
        sleep=FakeSleep(clock),
        stop=stop,
    )
    return lines


async def test_round_pings_healthchecks_and_writes_the_backup(
    tmp_path: Path, shop: respx.MockRouter
) -> None:
    ping = shop.get(PING).mock(return_value=Response(200))

    with capture_logs() as logs:
        await run(tmp_path, healthcheck_url=PING)

    assert ping.call_count == 1
    assert [p.name for p in list_backups(tmp_path / "backups")] == ["arkraider-2026-12-09.db"]
    assert [log["event"] for log in logs] == ["backup_written"]


async def test_failing_ping_does_not_stop_the_monitor(
    tmp_path: Path, shop: respx.MockRouter
) -> None:
    shop.get(PING).mock(return_value=Response(503))

    lines = await run(tmp_path, healthcheck_url=PING, backup_dir=tmp_path / "elsewhere")

    assert "round: 1 polled" in lines[0]
    assert list_backups(tmp_path / "elsewhere")


@pytest.mark.usefixtures("shop")
async def test_health_endpoint_runs_with_the_loop(tmp_path: Path) -> None:
    with capture_logs() as logs:
        await run(tmp_path, once=False, health_port=0)

    started = [log for log in logs if log["event"] == "health_endpoint_started"]
    assert started == [
        {
            "event": "health_endpoint_started",
            "host": "127.0.0.1",
            "port": 0,
            "log_level": "info",
        }
    ]


@pytest.mark.usefixtures("shop")
async def test_no_health_endpoint_for_a_single_round(tmp_path: Path) -> None:
    with capture_logs() as logs:
        await run(tmp_path, health_port=0)

    assert "health_endpoint_started" not in [log["event"] for log in logs]


def test_handler_errors_are_logged() -> None:
    done = RoundCompleted(started_at=NOW, finished_at=NOW, polled=1, skipped=0, failed=0)

    with capture_logs() as logs:
        _log_handler_error(RuntimeError("boom"), done)

    assert logs[0]["event"] == "handler_failed"
    assert logs[0]["message"] == "RoundCompleted"
    assert logs[0]["log_level"] == "error"
