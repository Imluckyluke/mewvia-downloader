"""Configuration for the standalone downloader."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Annotated

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict
from sqlalchemy import URL


PUBLIC_API_DOWNLOAD_LIMIT = 20 * 1024 * 1024
PUBLIC_API_UPLOAD_LIMIT = 50 * 1024 * 1024
LOCAL_API_FILE_LIMIT = 2_000_000_000


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore", case_sensitive=False
    )

    bot_token: str = Field(default="", repr=False)
    bot_username: str = ""
    admin_ids: Annotated[list[int], NoDecode] = Field(default_factory=list)
    allowed_user_ids: Annotated[list[int], NoDecode] = Field(default_factory=list)
    allow_groups: bool = False
    telegram_api_url: str = ""
    redis_url: str = Field(default="", repr=False)
    media_proxy: str = Field(default="", repr=False)
    data_dir: Path = Path("data")
    log_level: str = "INFO"
    log_json: bool = False
    max_concurrent_jobs: int = Field(default=3, ge=1, le=32)
    job_timeout: int = Field(default=180, ge=1, le=1800)
    daily_quota: int = Field(default=0, ge=0)
    throttle_seconds: int = Field(default=2, ge=0)
    premium_emoji_enabled: bool = False

    @field_validator("admin_ids", "allowed_user_ids", mode="before")
    @classmethod
    def split_ids(cls, value: object) -> object:
        if isinstance(value, str):
            return [part.strip() for part in value.split(",") if part.strip()]
        return value

    @property
    def tmp_dir(self) -> Path:
        return self.data_dir.resolve() / "tmp"

    @property
    def cookie_dir(self) -> Path:
        return self.data_dir.resolve() / "cookies"

    @property
    def database_url(self) -> URL:
        return URL.create("sqlite+aiosqlite", database=str(self.data_dir.resolve() / "bot.sqlite3"))

    @property
    def uses_local_api(self) -> bool:
        return bool(self.telegram_api_url)

    @property
    def download_limit(self) -> int:
        return LOCAL_API_FILE_LIMIT if self.uses_local_api else PUBLIC_API_DOWNLOAD_LIMIT

    @property
    def upload_limit(self) -> int:
        return LOCAL_API_FILE_LIMIT if self.uses_local_api else PUBLIC_API_UPLOAD_LIMIT

    def is_admin(self, user_id: int | None) -> bool:
        return user_id is not None and user_id in self.admin_ids


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
