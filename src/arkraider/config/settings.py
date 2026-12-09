"""Settings from environment variables and `.env` (REQ-063, REQ-146).

Every variable has the prefix `ARKRAIDER_`, e.g. `ARKRAIDER_TELEGRAM_BOT_TOKEN`.
Secrets are `SecretStr`, so they never show up in logs or reprs.
"""

from __future__ import annotations

from datetime import timedelta
from pathlib import Path

from pydantic import Field, HttpUrl, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="ARKRAIDER_",
        env_file=".env",
        env_file_encoding="utf-8",
        env_ignore_empty=True,  # `KEY=` (as in .env.example) means "not set"
        extra="ignore",
        frozen=True,
    )

    watchlist_path: Path = Path("watchlist.yaml")
    data_dir: Path = Path("data")

    telegram_bot_token: SecretStr | None = None
    telegram_chat_id: str | None = None

    healthcheck_url: HttpUrl | None = None

    alert_cooldown_minutes: int = Field(default=30, ge=0)  # REQ-076

    @model_validator(mode="after")
    def _telegram_is_complete(self) -> Settings:
        if (self.telegram_bot_token is None) != (self.telegram_chat_id is None):
            msg = "set both ARKRAIDER_TELEGRAM_BOT_TOKEN and ARKRAIDER_TELEGRAM_CHAT_ID, or neither"
            raise ValueError(msg)
        return self

    @property
    def telegram_configured(self) -> bool:
        return self.telegram_bot_token is not None

    @property
    def alert_cooldown(self) -> timedelta:
        return timedelta(minutes=self.alert_cooldown_minutes)

    @property
    def database_path(self) -> Path:
        return self.data_dir / "arkraider.db"
