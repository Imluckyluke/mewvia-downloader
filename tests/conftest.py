"""Offline test setup for the standalone Mewvia downloader.

No test in this suite is allowed to touch the network, Telegram, Redis or a
real database.  Settings are supplied through the environment / explicit
constructor arguments and every external boundary is monkeypatched.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

# Keep import-time Settings() calls (if any) happy without a .env file.
os.environ.setdefault("BOT_TOKEN", "111111:TEST-TOKEN-FOR-PYTEST")
os.environ.setdefault("BOT_USERNAME", "MewviaTestBot")
os.environ.setdefault("ADMIN_IDS", "1,2")
os.environ.setdefault("REDIS_URL", "")
os.environ.setdefault("LOG_LEVEL", "WARNING")


@pytest.fixture
def settings(tmp_path: Path):
    """Standalone Settings pointed at an isolated temporary data directory."""
    from app.config import Settings, get_settings

    get_settings.cache_clear()
    value = Settings(
        bot_token="111111:TEST-TOKEN-FOR-PYTEST",
        bot_username="MewviaTestBot",
        admin_ids=[1, 2],
        redis_url="",
        data_dir=tmp_path,
    )
    yield value
    get_settings.cache_clear()
