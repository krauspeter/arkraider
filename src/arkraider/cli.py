"""Command-line interface (REQ-131)."""

import asyncio
from pathlib import Path
from typing import Annotated

import typer
from pydantic import ValidationError

from arkraider import __version__
from arkraider.adapters import registered_shops
from arkraider.app import run_monitor
from arkraider.config import Settings, Watchlist, WatchlistError, load_watchlist
from arkraider.domain.clock import SystemClock
from arkraider.notifiers.telegram import TelegramError, send_test_message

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


def _load(watchlist: Path | None) -> tuple[Settings, Path, Watchlist]:
    """Settings and watchlist, or exit with every problem listed."""
    try:
        settings = Settings()
    except ValidationError as exc:
        typer.echo("Invalid settings (environment / .env):", err=True)
        for error in exc.errors():
            field = ".".join(str(part) for part in error["loc"]) or "settings"
            message = error["msg"].removeprefix("Value error, ")
            typer.echo(f"  - {field}: {message}", err=True)
        raise typer.Exit(code=1) from None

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
    typer.echo(f"Monitoring {len(loaded.entries)} entries from {path} - Ctrl+C to stop")
    try:
        asyncio.run(run_monitor(settings, loaded, typer.echo, once=once))
    except KeyboardInterrupt:
        typer.echo("Stopped.")
