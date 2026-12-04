from datetime import datetime, timezone
from unittest.mock import AsyncMock

import pytest
from aiogram.types import Chat, Message, Update, User
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.bot import AccessMiddleware
from app.config import Settings
from app.db import access
from app.db.base import Base
from app.features.owner_access import screen


@pytest.mark.asyncio
async def test_usage_names_profile_links_and_owner_access(tmp_path):
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'access.sqlite'}")
    factory = async_sessionmaker(engine)
    settings = Settings(bot_api_owner_id=7, allow_groups=True, _env_file=None)
    middleware = AccessMiddleware(settings, factory)
    handler = AsyncMock()
    owner = User(id=7, is_bot=False, first_name="Owner")
    user = User(id=8, is_bot=False, first_name="A < B", username="tester_user")
    dm = Chat(id=8, type="private")
    group = Chat(id=-10, title="Group & Team", type="supergroup")

    async def feed(who, chat, text):
        msg = Message(message_id=2, date=datetime.now(timezone.utc), from_user=who, chat=chat, text=text)
        await middleware(handler, Update(update_id=2, message=msg), {"event_from_user": who, "event_chat": chat})

    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        await feed(user, dm, "/start")
        await feed(user, dm, "/start")
        await feed(user, dm, "/music")
        await feed(user, group, "/dl")
        async with factory.begin() as session:
            assert await access.overview(session) == (1, 1, 1, 1)
            assert tuple(await access.usage_totals(session)) == (1, 1)
            user_screen, _, rich = await screen(session, settings, "user", rich=True)
            assert 'href="https://t.me/tester_user"' in user_screen and "A &lt; B" in user_screen
            assert rich[1]["type"] == "table" and rich[1]["is_bordered"]
            assert rich[1]["cells"][1][0]["text"]["url"] == "https://t.me/tester_user"
            assert [cell["text"] for cell in rich[1]["cells"][1][1:3]] == ["۱", "۱"]
            group_screen, _ = await screen(session, settings, "group")
            assert "Group &amp; Team" in group_screen
            assert await access.usage_for(session, "group", [-10]) == {-10: (1, 1)}
            await access.set_block(session, "group", -10, True)
        await feed(user, group, "/dl")
        assert handler.await_count == 4
        async with factory.begin() as session:
            await access.set_block(session, "user", 0, True)
        await feed(user, dm, "/start")
        assert handler.await_count == 4
        await feed(owner, Chat(id=7, type="private"), "/access")
        assert handler.await_count == 5
        async with factory.begin() as session:
            await access.set_block(session, "user", 0, False)
            await access.set_block(session, "user", 8, True)
            assert await access.denied(session, 8, 8, False)
            await access.record_group(session, group, False)
            assert (await access.overview(session))[0] == 0
    finally:
        await engine.dispose()
