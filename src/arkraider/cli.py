"""Command-line interface (REQ-131)."""

from pathlib import Path
from typing import Annotated

import typer
from pydantic import ValidationError

from arkraider import __version__
from arkraider.config import Settings, WatchlistError, load_watchlist
from arkraider.domain.clock import SystemClock

app = typer.Typer(
    name="arkraider",
    help="Personal stock & price monitor for hard-to-get gaming hardware.",
    no_args_is_help=True,
    add_completion=False,
)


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


@app.command("validate-config")
def validate_config(
    watchlist: Annotated[
        Path | None,
        typer.Option("--watchlist", "-w", help="Watchlist file (default: from settings)."),
    ] = None,
) -> None:
    """Check settings and watchlist and show what would be monitored (REQ-065)."""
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


@app.command()
def run() -> None:
    """Start the monitor (not implemented yet - coming in M1a)."""
    typer.echo("The monitor is not implemented yet (milestone M1a).", err=True)
    raise typer.Exit(code=1)
