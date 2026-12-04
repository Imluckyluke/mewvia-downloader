import pytest

from app.config import Settings


@pytest.mark.parametrize("name", ["DIRECT_DOWNLOAD_TIMEOUT", "MEDIA_DOWNLOAD_TIMEOUT", "DIRECT_UPLOAD_TIMEOUT"])
def test_transfer_timeout_defaults_to_one_hour_and_caps_legacy_overrides(monkeypatch, name):
    field = name.lower()
    monkeypatch.delenv(name, raising=False)
    assert getattr(Settings(_env_file=None), field) == 3600

    monkeypatch.setenv(name, "14400")
    assert getattr(Settings(_env_file=None), field) == 3600

    monkeypatch.setenv(name, "1200")
    assert getattr(Settings(_env_file=None), field) == 1200
