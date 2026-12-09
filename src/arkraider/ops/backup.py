"""Daily SQLite backup (REQ-108, REQ-203).

Uses SQLite's online backup API, which copies a consistent snapshot while the
monitor keeps writing (WAL mode). One file per day, `arkraider-YYYY-MM-DD.db`,
the newest `keep` files are kept. The heimserver backup later mounts its target
into the backup directory and takes the files from there (ADR-0004).

The running monitor makes the backup itself after the first scheduler round of each
UTC day (shortly after 01:00 in Germany) - no cron needed. `arkraider backup` runs
one by hand.
"""

from __future__ import annotations

import asyncio
import sqlite3
from contextlib import closing
from datetime import date, datetime, timedelta
from pathlib import Path

from arkraider.domain.clock import Clock
from arkraider.monitor.messages import RoundCompleted
from arkraider.ops.logs import get_logger

PREFIX = "arkraider-"
SUFFIX = ".db"
RETRY_AFTER = timedelta(hours=1)

log = get_logger(component="backup")


def backup_name(day: date) -> str:
    return f"{PREFIX}{day.isoformat()}{SUFFIX}"


def backup_database(db_path: Path, backup_dir: Path, now: datetime) -> Path:
    """Copy the database into `backup_dir` as today's file (replacing an older one of today).

    The copy is written to a temporary file first, so a crash never leaves a broken
    backup under the final name. It is a self-contained single file (no WAL).
    """
    if not db_path.is_file():
        msg = f"no database at {db_path}"
        raise FileNotFoundError(msg)
    backup_dir.mkdir(parents=True, exist_ok=True)
    target = backup_dir / backup_name(now.date())
    partial = target.with_name(target.name + ".partial")
    partial.unlink(missing_ok=True)
    with closing(sqlite3.connect(db_path)) as source, closing(sqlite3.connect(partial)) as copy:
        source.backup(copy)
        copy.execute("PRAGMA journal_mode=DELETE")
    partial.replace(target)
    return target


def list_backups(backup_dir: Path) -> list[Path]:
    """Backup files, oldest first."""
    if not backup_dir.is_dir():
        return []
    return sorted(
        path
        for path in backup_dir.glob(f"{PREFIX}*{SUFFIX}")
        if _day(path) is not None and path.is_file()
    )


def prune_backups(backup_dir: Path, keep: int) -> list[Path]:
    """Delete all but the newest `keep` backups; returns the deleted files."""
    if keep < 1:
        msg = "keep at least one backup"
        raise ValueError(msg)
    old = list_backups(backup_dir)[:-keep]
    for path in old:
        path.unlink()
    return old


def _day(path: Path) -> date | None:
    try:
        return date.fromisoformat(path.name.removeprefix(PREFIX).removesuffix(SUFFIX))
    except ValueError:
        return None


class NightlyBackup:
    """Subscribes to `RoundCompleted`; backs up once per UTC day."""

    def __init__(self, db_path: Path, backup_dir: Path, clock: Clock, *, keep: int) -> None:
        self._db_path = db_path
        self._backup_dir = backup_dir
        self._clock = clock
        self._keep = keep
        self._done: date | None = None
        self._retry_at: datetime | None = None

    async def on_round(self, _done: RoundCompleted) -> None:
        now = self._clock.now()
        today = now.date()
        if self._done == today or (self._retry_at is not None and now < self._retry_at):
            return
        if (self._backup_dir / backup_name(today)).exists():
            self._done = today
            return
        try:
            await asyncio.to_thread(self.run, now)
        except (OSError, sqlite3.Error) as exc:
            self._retry_at = now + RETRY_AFTER
            log.error("backup_failed", error=f"{type(exc).__name__}: {exc}")
        else:
            self._done = today
            self._retry_at = None

    def run(self, now: datetime) -> Path:
        target = backup_database(self._db_path, self._backup_dir, now)
        removed = prune_backups(self._backup_dir, self._keep)
        log.info(
            "backup_written",
            path=str(target),
            size_bytes=target.stat().st_size,
            pruned=[path.name for path in removed],
        )
        return target
