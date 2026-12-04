from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest

from app.features.downloader.router import _gallery_downloaded_bytes
from app.media import downloader
from app.ui.progress import ProgressController


def test_gallery_uses_configured_timeout_and_counts_partial_bytes(monkeypatch, tmp_path):
    gallery = tmp_path / "gallery"

    def run(*args, **kwargs):
        assert kwargs["timeout"] == 1770
        (gallery / "photo.jpg").write_bytes(b"photo")
        (gallery / "next.jpg.part").write_bytes(b"part")
        return SimpleNamespace(stderr=b"")

    monkeypatch.setattr(downloader.subprocess, "run", run)
    monkeypatch.setattr(downloader, "find_cookie_file", Mock(return_value=None))
    paths = downloader._download_gallery_sync("https://example.org/gallery", tmp_path, timeout=1770)
    assert paths == [gallery / "photo.jpg"]
    assert _gallery_downloaded_bytes(gallery) == 9


@pytest.mark.asyncio
async def test_progress_reuses_existing_message():
    message = SimpleNamespace(message_id=23, edit_text=AsyncMock(), delete=AsyncMock())
    bot = SimpleNamespace(send_message=AsyncMock())
    progress = await ProgressController.start(bot, 2, replace_msg=message, initial_stage="دانلود گالری")
    assert progress.message_id == 23
    message.edit_text.assert_awaited_once()
    message.delete.assert_not_awaited()
    bot.send_message.assert_not_awaited()
