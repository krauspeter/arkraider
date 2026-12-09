"""Command-line interface (REQ-131)."""

from typing import Annotated

import typer

from arkraider import __version__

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


@app.command()
def run() -> None:
    """Start the monitor (not implemented yet - coming in M1a)."""
    typer.echo("The monitor is not implemented yet (milestone M1a).", err=True)
    raise typer.Exit(code=1)
