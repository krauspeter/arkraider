import sqlite3
from collections.abc import Iterator
from contextlib import closing
from datetime import date, timedelta
from pathlib import Path

import pytest
from sqlalchemy import Engine
from structlog.testing import capture_logs
from typer.testing import CliRunner

from arkraider.cli import app
from arkraider.domain.clock import FrozenClock
from arkraider.domain.events import Event, EventKind
from arkraider.monitor import RoundCompleted
from arkraider.ops.backup import (
    NightlyBackup,
    backup_database,
    backup_name,
    list_backups,
    prune_backups,
)
from arkraider.storage.db import make_engine, migrate, sqlite_url
from arkraider.storage.store import HistoryStore
from tests.domain.factories import NOW, make_offer

runner = CliRunner()


@pytest.fixture
def db_path(tmp_path: Path) -> Path:
    return tmp_path / "data" / "arkraider.db"


@pytest.fixture
def engine(db_path: Path) -> Iterator[Engine]:
    db_path.parent.mkdir(parents=True)
    engine = make_engine(sqlite_url(db_path))
    migrate(engine)
    yield engine
    engine.dispose()


def record(store: HistoryStore, minutes: int) -> Event:
    at = NOW + timedelta(minutes=minutes)
    event = Event(
        kind=EventKind.FIRST_SEEN,
        entry_id="rtx-5080",
        offer=make_offer(observed_at=at),
        occurred_at=at,
        reason="test",
    )
    store.record_event(event)
    return event


def round_done() -> RoundCompleted:
    return RoundCompleted(started_at=NOW, finished_at=NOW, polled=1, skipped=0, failed=0)


def test_restore_from_backup_reads_the_events_back(
    engine: Engine, db_path: Path, tmp_path: Path
) -> None:
    store = HistoryStore(engine)
    written = [record(store, minutes) for minutes in range(3)]
    backups = tmp_path / "backups"

    target = backup_database(db_path, backups, NOW)
    record(store, 10)  # after the backup: must not be in it

    # Restore as described in the README: copy the backup over the database.
    restored_path = tmp_path / "restored" / "arkraider.db"
    restored_path.parent.mkdir()
    restored_path.write_bytes(target.read_bytes())
    restored = make_engine(sqlite_url(restored_path))
    try:
        migrate(restored)  # what the app does on start
        assert HistoryStore(restored).events() == written
    finally:
        restored.dispose()


def test_backup_is_a_single_file_named_by_day(
    engine: Engine, db_path: Path, tmp_path: Path
) -> None:
    target = backup_database(db_path, tmp_path / "backups", NOW)

    assert target.name == "arkraider-2026-12-09.db"
    assert sorted(p.name for p in target.parent.iterdir()) == [target.name]
    with closing(sqlite3.connect(target)) as check:
        assert check.execute("PRAGMA journal_mode").fetchone() == ("delete",)
        assert check.execute("PRAGMA integrity_check").fetchone() == ("ok",)


def test_missing_database_is_an_error(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        backup_database(tmp_path / "none.db", tmp_path / "backups", NOW)


def test_prune_keeps_the_newest(tmp_path: Path) -> None:
    for day in range(1, 6):
        (tmp_path / backup_name(date(2026, 12, day))).write_bytes(b"")
    (tmp_path / "arkraider-notes.db").write_bytes(b"")  # not a backup: left alone

    removed = prune_backups(tmp_path, keep=2)

    assert [p.name for p in removed] == [backup_name(date(2026, 12, d)) for d in (1, 2, 3)]
    assert [p.name for p in list_backups(tmp_path)] == [
        "arkraider-2026-12-04.db",
        "arkraider-2026-12-05.db",
    ]
    assert (tmp_path / "arkraider-notes.db").exists()
    with pytest.raises(ValueError, match="keep at least one"):
        prune_backups(tmp_path, keep=0)


def test_no_backup_dir_means_no_backups(tmp_path: Path) -> None:
    assert list_backups(tmp_path / "missing") == []


class TestNightlyBackup:
    @pytest.mark.usefixtures("engine")
    async def test_once_per_day(self, db_path: Path, tmp_path: Path) -> None:
        clock = FrozenClock(NOW)
        backups = tmp_path / "backups"
        nightly = NightlyBackup(db_path, backups, clock, keep=2)

        for _ in range(3):
            for _ in range(5):
                await nightly.on_round(round_done())
                clock.advance(timedelta(minutes=2))
            clock.advance(timedelta(days=1))

        assert [p.name for p in list_backups(backups)] == [
            "arkraider-2026-12-10.db",
            "arkraider-2026-12-11.db",
        ]

    @pytest.mark.usefixtures("engine")
    async def test_existing_backup_of_today_is_kept(self, db_path: Path, tmp_path: Path) -> None:
        backups = tmp_path / "backups"
        backups.mkdir()
        (backups / backup_name(NOW.date())).write_bytes(b"manual")

        await NightlyBackup(db_path, backups, FrozenClock(NOW), keep=2).on_round(round_done())

        assert (backups / backup_name(NOW.date())).read_bytes() == b"manual"

    async def test_failure_is_logged_and_retried_an_hour_later(
        self, db_path: Path, tmp_path: Path
    ) -> None:
        clock = FrozenClock(NOW)
        nightly = NightlyBackup(db_path, tmp_path / "backups", clock, keep=2)

        with capture_logs() as logs:
            await nightly.on_round(round_done())  # no database yet
            clock.advance(timedelta(minutes=30))
            await nightly.on_round(round_done())  # too early for a retry

        assert [log["event"] for log in logs] == ["backup_failed"]
        assert logs[0]["log_level"] == "error"

        db_path.parent.mkdir()
        sqlite3.connect(db_path).close()  # the database exists now
        clock.advance(timedelta(minutes=31))
        with capture_logs() as logs:
            await nightly.on_round(round_done())

        assert [log["event"] for log in logs] == ["backup_written"]


class TestBackupCommand:
    def test_writes_a_backup(
        self,
        engine: Engine,
        db_path: Path,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        monkeypatch.chdir(tmp_path)
        monkeypatch.setenv("ARKRAIDER_DATA_DIR", str(db_path.parent))
        monkeypatch.setenv("ARKRAIDER_BACKUP_KEEP", "1")
        old = db_path.parent / "backups" / "arkraider-2020-01-01.db"
        old.parent.mkdir()
        old.write_bytes(b"")

        result = runner.invoke(app, ["backup"])

        assert result.exit_code == 0, result.output
        assert "Backup written:" in result.stdout
        assert "Removed 1 old backup(s): arkraider-2020-01-01.db" in result.stdout
        assert len(list_backups(db_path.parent / "backups")) == 1

    def test_fails_without_database(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.chdir(tmp_path)
        monkeypatch.setenv("ARKRAIDER_DATA_DIR", str(tmp_path / "empty"))

        result = runner.invoke(app, ["backup"])

        assert result.exit_code == 1
        assert "Backup failed: no database at" in result.stderr
