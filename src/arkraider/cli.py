"""Command-line interface (REQ-131)."""

import asyncio
import signal
import sqlite3
from pathlib import Path
from typing import Annotated

import typer
from pydantic import ValidationError

from arkraider import __version__
from arkraider.adapters import (
    AdapterError,
    BotProtectionError,
    FetchError,
    ParserError,
    RobotsDisallowedError,
    registered_shops,
)
from arkraider.app import run_monitor
from arkraider.check import check_page
from arkraider.config import Settings, Watchlist, WatchlistError, load_watchlist
from arkraider.domain.clock import SystemClock
from arkraider.notifiers.telegram import TelegramError, send_test_message
from arkraider.ops import backup_database, configure_logging, get_logger, prune_backups

app = typer.Typer(
    name="arkraider",
    help="Personal stock & price monitor for hard-to-get gaming hardware.",
    no_args_is_help=True,
    add_completion=False,
)

WatchlistOption = Annotated[
    Path | None,
    typer.Option("--watchlist", "-w", help="Watchlist file (default: from settings)."),
]


def _version_callback(value: bool) -> None:
    if value:
        typer.echo(f"arkraider {__version__}")
        raise typer.Exit


@app.callback()
def main(
    version: Annotated[
        bool,
        typer.Option(
            "--version",
            "-V",
            help="Show the version and exit.",
            callback=_version_callback,
            is_eager=True,
        ),
    ] = False,
) -> None:
    """ArkRaider notifies - the purchase is always completed manually."""


def _settings() -> Settings:
    """Settings, or exit with every problem listed."""
    try:
        return Settings()
    except ValidationError as exc:
        typer.echo("Invalid settings (environment / .env):", err=True)
        for error in exc.errors():
            field = ".".join(str(part) for part in error["loc"]) or "settings"
            message = error["msg"].removeprefix("Value error, ")
            typer.echo(f"  - {field}: {message}", err=True)
        raise typer.Exit(code=1) from None


def _load(watchlist: Path | None) -> tuple[Settings, Path, Watchlist]:
    """Settings and watchlist, or exit with every problem listed."""
    settings = _settings()
    path = watchlist or settings.watchlist_path
    try:
        loaded = load_watchlist(path)
    except WatchlistError as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(code=1) from None

    unknown = sorted({s for e in loaded.entries for s in e.shops} - set(registered_shops()))
    if unknown:
        known = ", ".join(registered_shops())
        typer.echo(
            f"{path}: no adapter for shop(s) {', '.join(unknown)} (known: {known})", err=True
        )
        raise typer.Exit(code=1)
    return settings, path, loaded


@app.command("validate-config")
def validate_config(watchlist: WatchlistOption = None) -> None:
    """Check settings and watchlist and show what would be monitored (REQ-065)."""
    settings, path, loaded = _load(watchlist)

    now = SystemClock().now()
    typer.echo(f"{path}: {len(loaded.entries)} entries OK")
    for entry in loaded.entries:
        state = "" if entry.is_active(now) else "  (inactive)"
        pages = sum(len(target.category_urls) for target in entry.shops.values())
        typer.echo(
            f"  {entry.id:<12} limit {entry.price_limit:>8} €  {entry.priority:<6}  "
            f"{', '.join(entry.shops)} ({pages} page{'s' if pages != 1 else ''}){state}"
        )

    telegram = "configured" if settings.telegram_configured else "not configured - no alerts"
    typer.echo(f"Telegram: {telegram}")


@app.command("notify-test")
def notify_test(watchlist: WatchlistOption = None) -> None:
    """Send one test message to the configured Telegram chat (REQ-080)."""
    settings, _, _ = _load(watchlist)
    if settings.telegram_bot_token is None or settings.telegram_chat_id is None:
        typer.echo("Telegram is not configured - set ARKRAIDER_TELEGRAM_BOT_TOKEN and _CHAT_ID.")
        raise typer.Exit(code=1)
    try:
        asyncio.run(send_test_message(settings.telegram_bot_token, settings.telegram_chat_id))
    except TelegramError as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(code=1) from None
    typer.echo("Test message sent.")


@app.command()
def run(
    watchlist: WatchlistOption = None,
    once: Annotated[bool, typer.Option("--once", help="Poll every page once, then exit.")] = False,
) -> None:
    """Start the monitor. Alerts are printed to the console until Telegram is set up (E09a)."""
    settings, path, loaded = _load(watchlist)
    configure_logging(settings.log_format)
    log = get_logger()
    log.info(f"Monitoring {len(loaded.entries)} entries from {path} - Ctrl+C to stop")
    _stop_on_sigterm()
    try:
        asyncio.run(run_monitor(settings, loaded, log.info, once=once))
    except KeyboardInterrupt:
        log.info("Stopped.")


def _stop_on_sigterm() -> None:
    """`docker stop` sends SIGTERM: shut down like Ctrl+C (close the database cleanly)."""

    def interrupt(_signum: int, _frame: object) -> None:
        raise KeyboardInterrupt

    signal.signal(signal.SIGTERM, interrupt)


@app.command()
def check(
    shop: Annotated[str, typer.Argument(help="Shop key as in the watchlist, e.g. alternate.")],
    url: Annotated[str, typer.Argument(help="Category or product page URL.")],
) -> None:
    """Fetch one page and show what the adapter parses from it (REQ-131)."""
    try:
        lines = asyncio.run(check_page(shop, url))
    except KeyError as exc:
        typer.echo(exc.args[0], err=True)
        raise typer.Exit(code=1) from None
    except AdapterError as exc:
        typer.echo(f"{_ERROR_LABELS.get(type(exc), 'Error')}: {exc}", err=True)
        raise typer.Exit(code=1) from None
    for line in lines:
        typer.echo(line)


_ERROR_LABELS: dict[type[AdapterError], str] = {
    RobotsDisallowedError: "Not allowed by robots.txt - never requested",
    BotProtectionError: "Bot protection - stopped, not bypassed; try again later",
    ParserError: "Parser error - the page layout may have changed",
    FetchError: "Could not load the page",
}


@app.command()
def backup() -> None:
    """Back up the history database now (also done daily by `run`, REQ-108)."""
    settings = _settings()
    configure_logging(settings.log_format)
    now = SystemClock().now()
    try:
        target = backup_database(settings.database_path, settings.backup_path, now)
    except (OSError, sqlite3.Error) as exc:
        typer.echo(f"Backup failed: {exc}", err=True)
        raise typer.Exit(code=1) from None
    removed = prune_backups(settings.backup_path, settings.backup_keep)
    typer.echo(f"Backup written: {target}")
    if removed:
        typer.echo(f"Removed {len(removed)} old backup(s): {', '.join(p.name for p in removed)}")
