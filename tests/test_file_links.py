import os
import time
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from aiohttp.test_utils import TestClient, TestServer

from app.config import Settings
from app.features.file_links import receive_file
from app.file_links import TTL, create_app, prune


@pytest.mark.asyncio
async def test_mirror_rejects_over_two_gigabytes_before_fetching():
    settings = Settings(file_link_base_url="http://test.invalid:2526",
                        telegram_api_url="http://127.0.0.1:8081", _env_file=None)
    message = SimpleNamespace(chat=SimpleNamespace(id=10, type="private"), video=None,
                              document=SimpleNamespace(file_size=2_000_000_001), reply=AsyncMock())
    bot = SimpleNamespace(get_file=AsyncMock())
    await receive_file(message, bot, settings)
    bot.get_file.assert_not_awaited()
    assert "۲ گیگابایت" in message.reply.await_args.args[0]


@pytest.mark.asyncio
@pytest.mark.parametrize("kind", ["document", "video"])
async def test_only_private_attachment_becomes_downloadable(tmp_path, kind):
    data = b"fake attachment"
    attachment = SimpleNamespace(file_id="abc", file_size=len(data), file_name="test.bin")
    edit = AsyncMock()
    message = SimpleNamespace(chat=SimpleNamespace(id=-10, type="supergroup"),
                              document=attachment if kind == "document" else None,
                              video=attachment if kind == "video" else None,
                              reply=AsyncMock(return_value=SimpleNamespace(edit_text=edit)))
    bot = SimpleNamespace(get_file=AsyncMock(return_value=SimpleNamespace(file_path="remote-path")))

    async def copy(_path, *, destination, **_kwargs):
        destination.write(data)

    bot.download_file = copy
    settings = Settings(file_link_base_url="http://test.invalid:2526", file_link_dir=tmp_path, _env_file=None)
    await receive_file(message, bot, settings)
    message.reply.assert_not_awaited()
    bot.get_file.assert_not_awaited()

    message.chat = SimpleNamespace(id=10, type="private")
    await receive_file(message, bot, settings)
    [published] = list(tmp_path.iterdir())
    url = f"/f/{published.name}/test.bin"
    assert url in edit.await_args.args[0]

    async with TestClient(TestServer(create_app(tmp_path))) as client:
        async with client.get(url) as response:
            assert response.status == 200
            assert await response.read() == data
            assert response.headers["Content-Disposition"].startswith("attachment")
            assert "no-store" in response.headers["Cache-Control"]
        async with client.get(url, headers={"Range": "bytes=2-4"}) as response:
            assert response.status == 206
            assert await response.read() == data[2:5]
        expired = time.time() - TTL - 1
        os.utime(published, (expired, expired))
        async with client.get(url) as response:
            assert response.status == 404
        prune(tmp_path)
        assert not published.exists()


@pytest.mark.asyncio
async def test_partial_attachment_is_not_published(tmp_path):
    edit = AsyncMock()
    message = SimpleNamespace(chat=SimpleNamespace(id=5, type="private"), video=None,
                              document=SimpleNamespace(file_id="abc", file_size=10, file_name="demo"),
                              reply=AsyncMock(return_value=SimpleNamespace(edit_text=edit)))
    bot = SimpleNamespace(get_file=AsyncMock(return_value=SimpleNamespace(file_path="path")),
                          download_file=AsyncMock())
    settings = Settings(file_link_base_url="http://test.invalid:2526", file_link_dir=tmp_path, _env_file=None)
    await receive_file(message, bot, settings)
    bot.download_file.assert_awaited_once()
    assert not list(tmp_path.iterdir())
    assert "لینک ساخته نشد" in edit.await_args.args[0]
    assert "فایل کامل از تلگرام دریافت نشد" in edit.await_args.args[0]
