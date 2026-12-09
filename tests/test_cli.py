from typer.testing import CliRunner

from arkraider import __version__
from arkraider.cli import app

runner = CliRunner()


def test_version_prints_package_version() -> None:
    result = runner.invoke(app, ["--version"])

    assert result.exit_code == 0
    assert result.stdout.strip() == f"arkraider {__version__}"


def test_no_arguments_shows_help() -> None:
    result = runner.invoke(app, [])

    assert "Usage" in result.output


def test_run_is_not_implemented_yet() -> None:
    result = runner.invoke(app, ["run"])

    assert result.exit_code == 1
