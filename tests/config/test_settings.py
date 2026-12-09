from datetime import timedelta
from pathlib import Path

import pytest
from pydantic import ValidationError

from arkraider.config import Settings


@pytest.fixture(autouse=True)
def isolated_env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """No real .env or ARKRAIDER_* variables leak into these tests."""
    monkeypatch.chdir(tmp_path)
    for name in [
        "ARKRAIDER_TELEGRAM_BOT_TOKEN",
        "ARKRAIDER_TELEGRAM_CHAT_ID",
        "ARKRAIDER_WATCHLIST_PATH",
        "ARKRAIDER_ALERT_COOLDOWN_MINUTES",
        "ARKRAIDER_HEALTHCHECK_URL",
    ]:
        monkeypatch.delenv(name, raising=False)


def test_defaults() -> None:
    settings = Settings()

    assert settings.watchlist_path == Path("watchlist.yaml")
    assert settings.alert_cooldown == timedelta(minutes=30)
    assert not settings.telegram_configured


def test_values_come_from_prefixed_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ARKRAIDER_WATCHLIST_PATH", "config/my.yaml")
    monkeypatch.setenv("ARKRAIDER_ALERT_COOLDOWN_MINUTES", "10")

    settings = Settings()

    assert settings.watchlist_path == Path("config/my.yaml")
    assert settings.alert_cooldown == timedelta(minutes=10)


def test_values_come_from_dotenv_file(tmp_path: Path) -> None:
    (tmp_path / ".env").write_text(
        "ARKRAIDER_TELEGRAM_BOT_TOKEN=123:abc\nARKRAIDER_TELEGRAM_CHAT_ID=42\n", encoding="utf-8"
    )

    settings = Settings()

    assert settings.telegram_configured
    assert settings.telegram_chat_id == "42"


def test_unchanged_example_dotenv_is_valid(tmp_path: Path) -> None:
    example = Path(__file__).resolve().parents[2] / ".env.example"
    (tmp_path / ".env").write_text(example.read_text(encoding="utf-8"), encoding="utf-8")

    settings = Settings()

    assert not settings.telegram_configured
    assert settings.healthcheck_url is None


def test_token_never_shows_in_repr(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ARKRAIDER_TELEGRAM_BOT_TOKEN", "123:secret")
    monkeypatch.setenv("ARKRAIDER_TELEGRAM_CHAT_ID", "42")

    assert "secret" not in repr(Settings())


def test_token_without_chat_id_is_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ARKRAIDER_TELEGRAM_BOT_TOKEN", "123:abc")

    with pytest.raises(ValidationError, match="set both"):
        Settings()


def test_negative_cooldown_is_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ARKRAIDER_ALERT_COOLDOWN_MINUTES", "-5")

    with pytest.raises(ValidationError):
        Settings()
