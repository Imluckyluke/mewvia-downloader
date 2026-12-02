"""Minimal contract smoke tests for Settings, SQLite config and dispatcher wiring.

These intentionally stop at construction time: no bot polling, no database
connection, no Redis and no HTTP.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from aiogram import Dispatcher


def test_settings_contract(tmp_path: Path) -> None:
    from app.config import Settings

    settings = Settings(
        bot_token="111111:TEST",
        bot_username="MewviaTestBot",
        admin_ids="1, 2",
        allowed_user_ids="3,4",
        redis_url="",
        data_dir=tmp_path,
    )

    assert settings.bot_username == "MewviaTestBot"
    assert settings.admin_ids == [1, 2]
    assert settings.allowed_user_ids == [3, 4]
    assert settings.is_admin(1) is True
    assert settings.is_admin(99) is False
    assert settings.tmp_dir == tmp_path.resolve() / "tmp"
    assert settings.database_url.drivername == "sqlite+aiosqlite"
    assert "bot.sqlite3" in str(settings.database_url)


def test_create_dispatcher_contract(tmp_path: Path) -> None:
    pytest.importorskip("app.features.downloader.router")
    pytest.importorskip("app.features.music_search.router")
    from app.bot import create_dispatcher
    from app.config import Settings

    settings = Settings(
        bot_token="111111:TEST",
        redis_url="",
        data_dir=tmp_path,
    )

    def session_factory():  # only stored by the DB middleware at build time
        raise AssertionError("dispatcher construction must not open a session")

    dispatcher = create_dispatcher(settings, session_factory)

    assert isinstance(dispatcher, Dispatcher)
    assert dispatcher.sub_routers
