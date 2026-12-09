import json
import signal
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
import structlog
from typer.testing import CliRunner

from arkraider import cli
from arkraider.config import Settings, Watchlist

EXAMPLE = Path(__file__).resolve().parents[2] / "watchlist.example.yaml"

runner = CliRunner()


@pytest.fixture(autouse=True)
def restore() -> Iterator[None]:
    handler = signal.getsignal(signal.SIGTERM)
    yield
    signal.signal(signal.SIGTERM, handler)
    structlog.reset_defaults()


def test_run_logs_json_and_stops_on_sigterm(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("ARKRAIDER_LOG_FORMAT", "json")

    async def fake_monitor(_s: Settings, _w: Watchlist, out: Any, **_: Any) -> None:
        out("2026-12-09 11:00:00 round: 1 polled, 0 skipped, 0 failed")
        handler = signal.getsignal(signal.SIGTERM)
        assert callable(handler)
        handler(signal.SIGTERM, None)  # what `docker stop` does

    monkeypatch.setattr(cli, "run_monitor", fake_monitor)

    result = runner.invoke(cli.app, ["run", "-w", str(EXAMPLE)])

    assert result.exit_code == 0, result.output
    events = [json.loads(line)["event"] for line in result.stdout.splitlines()]
    assert events == [
        f"Monitoring 4 entries from {EXAMPLE} - Ctrl+C to stop",
        "2026-12-09 11:00:00 round: 1 polled, 0 skipped, 0 failed",
        "Stopped.",
    ]
