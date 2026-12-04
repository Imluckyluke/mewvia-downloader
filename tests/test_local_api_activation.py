import runpy
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.config import Settings
from app.features import bot_api_settings as panel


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


@pytest.mark.parametrize("failure", [None, "cloud", "local"])
def test_migration_order_and_no_cloud_rollback_after_logout(tmp_path, failure):
    script = Path(__file__).resolve().parents[1] / "deploy/activate-local-api.py"
    migrate = runpy.run_path(str(script))["migrate"]
    ctx = migrate.__globals__
    paths = {key: tmp_path / key for key in ("DATA", "STATE", "CONFIG", "ENV", "DROPIN")}
    ctx.update(paths)
    for key in ("DATA", "STATE", "CONFIG"):
        paths[key].mkdir()
    token = "123:" + "a" * 30
    paths["ENV"].write_text(f"BOT_TOKEN={token}\nTELEGRAM_API_URL=\n")
    events = []
    ctx.update(
        ctl=lambda *args: events.append(args),
        read_pending=lambda: (123, "b" * 32),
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
    if failure:
        with pytest.raises(RuntimeError):
            migrate()
    else:
        migrate()
    assert events[:4] == [("stop", ctx["BOT"]), ("start", ctx["API"]), ("listen",), ("logOut",)]
    assert events[-1] == ("start", ctx["BOT"])
    assert (f'TELEGRAM_API_URL={ctx["LOCAL"]}' in paths["ENV"].read_text()) == (failure != "cloud")
    assert ("stop", ctx["API"]) in events if failure == "cloud" else ("stop", ctx["API"]) not in events
