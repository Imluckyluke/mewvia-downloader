import runpy
from io import StringIO
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.config import Settings
from app.features import bot_api_settings as panel


def test_ssh_credentials_allow_valid_id_and_reject_extra_input():
    script = Path(__file__).resolve().parents[1] / "deploy/activate-local-api.py"
    read = runpy.run_path(str(script))["read_ssh_credentials"]
    fake_hash = "a" * 32
    assert read(StringIO(f"2040\n{fake_hash}\n")) == (2040, fake_hash)
    for invalid in (f"2147483648\n{fake_hash}\n", f"2040\n{fake_hash}\nextra", "2040\ninvalid\n"):
        with pytest.raises(ValueError):
            read(StringIO(invalid))


@pytest.mark.asyncio
async def test_activation_button_sends_only_one_empty_signal(tmp_path, monkeypatch):
    settings = Settings(data_dir=tmp_path, _env_file=None)
    monkeypatch.setattr(panel, "_can_activate", lambda _: not (tmp_path / panel._ACTIVATE).exists())
    query = SimpleNamespace(message=None, answer=AsyncMock())
    state = SimpleNamespace(clear=AsyncMock())
    await panel.request_activation(query, settings, state)
    await panel.request_activation(query, settings, state)
    marker = tmp_path / panel._ACTIVATE
    assert marker.read_bytes() == b""
    assert marker.stat().st_mode & 0o777 == 0o600
    assert state.clear.await_count == 1
    assert query.answer.await_args.kwargs["show_alert"]


@pytest.mark.parametrize("failure", [None, "cloud", "local", "ssh-input"])
@pytest.mark.parametrize("newline", ["", "\n"])
def test_migration_order_and_no_cloud_rollback_after_logout(tmp_path, failure, newline):
    script = Path(__file__).resolve().parents[1] / "deploy/activate-local-api.py"
    migrate = runpy.run_path(str(script))["migrate"]
    ctx = migrate.__globals__
    paths = {key: tmp_path / key for key in ("DATA", "STATE", "CONFIG", "ENV", "DROPIN")}
    ctx.update(paths)
    for key in ("DATA", "STATE", "CONFIG"):
        paths[key].mkdir()
    token = "123:" + "a" * 30
    paths["ENV"].write_text(f"BOT_TOKEN={token}\nTELEGRAM_API_URL={newline}")
    events = []
    def staged():
        assert failure != "ssh-input"
        return 123, "b" * 32

    ctx.update(
        ctl=lambda *args: events.append(args),
        read_pending=staged,
        listener_ready=lambda: events.append(("listen",)),
        atomic=lambda path, text, *args: path.write_text(text),
    )
    class RootOwnedPath(type(paths["ENV"])):
        def lstat(self):
            real = super().lstat()
            return SimpleNamespace(st_mode=real.st_mode, st_uid=0, st_gid=0)

    ctx["ENV"] = RootOwnedPath(paths["ENV"])

    def call(endpoint, sent_token, method):
        assert sent_token == token
        events.append((method,))
        if failure == ("cloud" if method == "logOut" else "local"):
            raise RuntimeError("simulated failure")
        return True if method == "logOut" else {"id": 123}

    ctx["call"] = call
    if failure in {"cloud", "local"}:
        with pytest.raises(RuntimeError):
            migrate()
    elif failure == "ssh-input":
        migrate((2040, "c" * 32))
        assert paths["CONFIG"].joinpath("local-api.env").read_text().startswith("TELEGRAM_API_ID=2040\n")
    else:
        migrate()
    assert events[:4] == [("stop", ctx["BOT"]), ("start", ctx["API"]), ("listen",), ("logOut",)]
    assert events[-1] == ("start", ctx["BOT"])
    assert (f'TELEGRAM_API_URL={ctx["LOCAL"]}' in paths["ENV"].read_text()) == (failure != "cloud")
    assert ("stop", ctx["API"]) in events if failure == "cloud" else ("stop", ctx["API"]) not in events
