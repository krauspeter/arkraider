from pathlib import Path

import pytest
from typer.testing import CliRunner

from arkraider import __version__
from arkraider.cli import app

REPO_ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = REPO_ROOT / "watchlist.example.yaml"

runner = CliRunner()


@pytest.fixture
def clean_env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    """Run in an empty folder without ARKRAIDER_* variables."""
    monkeypatch.chdir(tmp_path)
    for name in ["ARKRAIDER_TELEGRAM_BOT_TOKEN", "ARKRAIDER_TELEGRAM_CHAT_ID"]:
        monkeypatch.delenv(name, raising=False)
    return tmp_path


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


class TestValidateConfig:
    @pytest.mark.usefixtures("clean_env")
    def test_valid_watchlist_is_summarised(self) -> None:
        result = runner.invoke(app, ["validate-config", "--watchlist", str(EXAMPLE)])

        assert result.exit_code == 0
        assert "4 entries OK" in result.stdout
        assert "rtx-5080     limit  1204.07 €  high    alternate (1 page)" in result.stdout
        assert "Telegram: not configured" in result.stdout

    def test_watchlist_path_comes_from_settings(self, clean_env: Path) -> None:
        (clean_env / "watchlist.yaml").write_text(EXAMPLE.read_text(encoding="utf-8"), "utf-8")

        result = runner.invoke(app, ["validate-config"])

        assert result.exit_code == 0
        assert "watchlist.yaml: 4 entries OK" in result.stdout

    def test_inactive_entries_are_marked(self, clean_env: Path) -> None:
        text = EXAMPLE.read_text(encoding="utf-8").replace(
            "    # expires_at: 2027-03-31T23:59:59+02:00",
            "    expires_at: 2020-01-01T00:00:00+00:00",
        )
        (clean_env / "watchlist.yaml").write_text(text, encoding="utf-8")

        result = runner.invoke(app, ["validate-config"])

        assert "switch-2" in result.stdout
        assert "(inactive)" in result.stdout

    def test_broken_watchlist_fails_with_reasons(self, clean_env: Path) -> None:
        (clean_env / "watchlist.yaml").write_text("entries: []\n", encoding="utf-8")

        result = runner.invoke(app, ["validate-config"])

        assert result.exit_code == 1
        assert "invalid watchlist" in result.stderr
        assert "at least 1 item" in result.stderr

    def test_invalid_settings_fail_with_reasons(
        self, clean_env: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("ARKRAIDER_TELEGRAM_BOT_TOKEN", "123:abc")

        result = runner.invoke(app, ["validate-config", "--watchlist", str(EXAMPLE)])

        assert result.exit_code == 1
        assert "Invalid settings" in result.stderr
        assert "set both ARKRAIDER_TELEGRAM_BOT_TOKEN" in result.stderr

    def test_configured_telegram_is_reported(
        self, clean_env: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("ARKRAIDER_TELEGRAM_BOT_TOKEN", "123:abc")
        monkeypatch.setenv("ARKRAIDER_TELEGRAM_CHAT_ID", "42")

        result = runner.invoke(app, ["validate-config", "--watchlist", str(EXAMPLE)])

        assert "Telegram: configured" in result.stdout
