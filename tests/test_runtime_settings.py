from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.config import Settings
from app.features.owner_access import change_settings
from app.media.user_transfer import GroupFileSizeError, check_transfer_size, transfer_scope, upload_limit
from app.runtime_settings import load_runtime_settings, save_runtime_settings


@pytest.mark.asyncio
async def test_owner_limit_command_persists_separate_effective_caps(tmp_path):
    settings = Settings(data_dir=tmp_path, _env_file=None)
    message = SimpleNamespace(answer=AsyncMock())
    await change_settings(message, SimpleNamespace(command="limits", args="۱۰۰۰ ۲۰ ۵۰۰"), settings)
    message.answer.assert_awaited_once()
    assert "ذخیره شد" in message.answer.await_args.args[0]
    restarted = Settings(data_dir=tmp_path, _env_file=None)
    load_runtime_settings(restarted)
    assert upload_limit(restarted, 1) == 50 * 1024 * 1024
    assert upload_limit(restarted, -1) == 20_000_000
    assert restarted.mirror_limit == 500_000_000

    @transfer_scope
    async def group_download(message, settings):
        check_transfer_size(20_000_001)

    group = SimpleNamespace(chat=SimpleNamespace(type="supergroup"), from_user=SimpleNamespace(id=8))
    with pytest.raises(GroupFileSizeError, match="20 MB"):
        await group_download(group, restarted)


def test_mirror_address_rejects_credentials_and_cannot_enable_listener(tmp_path):
    settings = Settings(data_dir=tmp_path, _env_file=None)
    with pytest.raises(ValueError):
        save_runtime_settings(settings, file_link_base_url="https://files.example.org")
    settings.file_link_base_url = "https://original.example.org"
    with pytest.raises(ValueError):
        save_runtime_settings(settings, file_link_base_url="https://user:pass@files.example.org")
    save_runtime_settings(settings, file_link_base_url="https://files.example.org:8443")
    assert settings.file_link_base_url == "https://files.example.org:8443"
    restarted = Settings(data_dir=tmp_path, _env_file=None)
    load_runtime_settings(restarted)
    assert restarted.file_link_base_url == ""
