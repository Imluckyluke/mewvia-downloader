from datetime import datetime, timezone
from unittest.mock import AsyncMock

import pytest
from aiogram.methods import EditMessageText, SendMessage
from aiogram.types import Chat, Message

from app.bot import build_bot
from app.config import Settings
from app.ui.progress import ProgressController
from app.ui.rich import EditRich, SendRich, edit_rich, send_rich, text_blocks


@pytest.mark.asyncio
@pytest.mark.parametrize(("chat_id", "chat_type", "owner", "rich"), [
    (7, "private", 7, True),
    (8, "private", 7, False),
    (-1007, "supergroup", 7, False),
    (7, "private", None, False),
])
async def test_only_owner_private_chat_uses_rich_methods(monkeypatch, chat_id, chat_type, owner, rich):
    bot = build_bot(Settings(bot_token="123:fake", bot_api_owner_id=owner, _env_file=None))
    invoke = AsyncMock(return_value=True)
    monkeypatch.setattr(type(bot), "__call__", invoke)
    message = Message(message_id=1, date=datetime.now(timezone.utc),
                      chat=Chat(id=chat_id, type=chat_type)).as_(bot)
    text = "<b>دانلود</b>"
    await send_rich(message, text_blocks(text), text, reply=True)
    await edit_rich(message, text_blocks(text), text)
    controller = ProgressController(bot, chat_id, 1, False, "دانلود")
    await controller.edit_progress_rich(text)
    methods = [call.args[0] for call in invoke.await_args_list]
    expected = [SendRich, EditRich, EditRich] if rich else [SendMessage, EditMessageText, EditMessageText]
    assert [type(method) for method in methods] == expected
