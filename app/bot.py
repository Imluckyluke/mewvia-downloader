"""Wire the standalone Telegram routes without importing other Mewvia features."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

from aiogram import BaseMiddleware, Bot, Dispatcher, F, Router
from aiogram.client.default import DefaultBotProperties
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.client.telegram import TelegramAPIServer
from aiogram.enums import ChatType, ParseMode
from aiogram.filters import Command, CommandObject
from aiogram.fsm.context import FSMContext
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.fsm.storage.redis import RedisStorage
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.config import Settings
from app.core.logging import get_logger

log = get_logger(__name__)

HOME = (
    "<b>🎬 دانلودر</b>\n\n"
    "لینک ویدیو، آهنگ، پلی‌لیست یا پست رو بفرست، یا از /dl استفاده کن.\n"
    "زیر فایل دانلودشده، دکمه‌های آهنگ و متن آهنگ رو بزن.\n"
    "🎵 /music — جست‌وجوی آهنگ\n"
    "📝 /lyrics — متن آهنگ\n"
    "🎙 /shazam — تشخیص آهنگ (در پاسخ به فایل صوتی یا ویدیو)"
)
LYRICS_HELP = "برای دریافت متن آهنگ: <code>/lyrics نام خواننده | نام آهنگ</code>"


class AccessMiddleware(BaseMiddleware):
    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    async def __call__(self, handler: Callable[..., Awaitable[Any]], event: Any, data: dict) -> Any:
        user = data.get("event_from_user")
        chat = data.get("event_chat")
        if chat is None or user is None:
            return None
        if chat.type != ChatType.PRIVATE and (
            not self.settings.allow_groups or chat.type not in (ChatType.GROUP, ChatType.SUPERGROUP)
        ):
            return None
        if self.settings.allowed_user_ids and (
            user.id not in self.settings.allowed_user_ids and not self.settings.is_admin(user.id)
        ):
            return None
        return await handler(event, data)


class DatabaseMiddleware(BaseMiddleware):
    def __init__(self, factory: async_sessionmaker[AsyncSession]) -> None:
        self.factory = factory

    async def __call__(self, handler: Callable[..., Awaitable[Any]], event: Any, data: dict) -> Any:
        async with self.factory() as session:
            data["session"] = session
            result = await handler(event, data)
            await session.commit()
            return result


def build_bot(settings: Settings) -> Bot:
    if settings.uses_local_api:
        api = TelegramAPIServer.from_base(settings.telegram_api_url.rstrip("/"), is_local=True)
        session = AiohttpSession(api=api, timeout=300)
    else:
        session = AiohttpSession(timeout=300)
    return Bot(settings.bot_token, session=session, default=DefaultBotProperties(parse_mode=ParseMode.HTML))


def _home_keyboard(admin: bool) -> InlineKeyboardMarkup:
    rows = [[InlineKeyboardButton(text="🎵 جست‌وجوی آهنگ", callback_data="msearch:prompt")]]
    if admin:
        rows.append([InlineKeyboardButton(text="مدیریت کوکی اینستاگرام", callback_data="igc:list")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def _home_router() -> Router:
    from app.callbacks.nav import MenuCB
    from app.media.lyrics import build_full_lyrics_message, fetch_lyrics
    from app.ui.emoji import EmojiRegistry

    router = Router(name="standalone_home")

    @router.message(Command("start", "help"), F.chat.type == ChatType.PRIVATE)
    async def home(message: Message, state: FSMContext, settings: Settings) -> None:
        await state.clear()
        admin = settings.is_admin(message.from_user.id if message.from_user else None)
        await message.answer(HOME, reply_markup=_home_keyboard(admin))

    @router.callback_query(MenuCB.filter(F.target.in_({"root", "home", "main", "admin"})))
    async def home_callback(query: CallbackQuery, state: FSMContext, settings: Settings) -> None:
        await query.answer()
        await state.clear()
        if isinstance(query.message, Message) and query.message.chat.type == ChatType.PRIVATE:
            await query.message.edit_text(HOME, reply_markup=_home_keyboard(settings.is_admin(query.from_user.id)))

    @router.message(Command("lyrics"), F.chat.type == ChatType.PRIVATE)
    async def lyrics(message: Message, command: CommandObject) -> None:
        artist, separator, title = (command.args or "").partition("|")
        if not separator or not artist.strip() or not title.strip() or len(artist) + len(title) > 300:
            await message.reply(LYRICS_HELP)
            return
        artist, title = artist.strip(), title.strip()
        text = await fetch_lyrics(title, artist)
        if text:
            await message.reply(build_full_lyrics_message(title, artist, text, EmojiRegistry()))
        else:
            await message.reply("متن این آهنگ پیدا نشد.")

    return router


def create_dispatcher(
    settings: Settings, session_factory: async_sessionmaker[AsyncSession] | None = None
) -> Dispatcher:
    from app.admin.cookies_router import router as cookies_router
    from app.features.downloader.music_buttons import router as music_buttons_router
    from app.features.downloader.router import router as downloader_router
    from app.features.music_search.router import router as music_router
    from app.features.shazam.router import router as shazam_router
    from app.middlewares.group_guard import GroupPanelGuardMiddleware

    storage = RedisStorage.from_url(settings.redis_url, state_ttl=86400, data_ttl=86400) if settings.redis_url else MemoryStorage()
    dispatcher = Dispatcher(storage=storage, settings=settings)
    dispatcher.update.outer_middleware(AccessMiddleware(settings))
    if session_factory is not None:
        dispatcher.update.outer_middleware(DatabaseMiddleware(session_factory))
    dispatcher.callback_query.outer_middleware(GroupPanelGuardMiddleware())
    # Specific commands and FSM inputs take precedence over URL auto-detection.
    dispatcher.include_routers(
        _home_router(), cookies_router, music_router, shazam_router, music_buttons_router, downloader_router,
    )
    return dispatcher
