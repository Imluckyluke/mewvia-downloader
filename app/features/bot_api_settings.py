"""Owner-only staging of application credentials for a future Bot API migration."""

from __future__ import annotations

import asyncio
import json
import os
import re
import tempfile
import time
from pathlib import Path

from aiogram import F, Router
from aiogram.enums import ChatType
from aiogram.exceptions import TelegramAPIError
from aiogram.filters import BaseFilter, Command, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from app.config import Settings
from app.core.logging import get_logger

router = Router(name="bot_api_settings")
log = get_logger(__name__)
_KNOWN_SHARED_IDS = frozenset({4, 5, 6, 8, 9, 2040, 2496, 2834, 10840, 17349, 21724})
_FORM = re.compile(r"API_ID\s*=\s*([0-9]{1,10})\s+API_HASH\s*=\s*([0-9a-f]{32})", re.IGNORECASE)
_WINDOW_SECONDS = 300
_CREDENTIAL_FILE = "bot-api-pending.json"
_entry_lock = asyncio.Lock()


class BotAPIForm(StatesGroup):
    awaiting_credentials = State()


class BotAPIOwner(BaseFilter):
    async def __call__(self, event: CallbackQuery | Message, settings: Settings) -> bool:
        message = event.message if isinstance(event, CallbackQuery) else event
        return bool(
            isinstance(message, Message) and message.chat.type == ChatType.PRIVATE
            and event.from_user and event.from_user.id == settings.bot_api_owner_id
        )


router.message.filter(BotAPIOwner())
router.callback_query.filter(BotAPIOwner())


def _parse_credentials(text: str) -> tuple[int, str] | None:
    match = _FORM.fullmatch(text.strip())
    if not match:
        return None
    api_id = int(match[1])
    if not 0 < api_id <= 2_147_483_647 or api_id in _KNOWN_SHARED_IDS:
        return None
    return api_id, match[2].lower()


def _stage_credentials(directory: Path, api_id: int, api_hash: str) -> None:
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd, temporary = tempfile.mkstemp(prefix=".bot-api-", dir=directory)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as output:
            json.dump({"api_id": api_id, "api_hash": api_hash}, output)
            output.flush()
            os.fsync(output.fileno())
        os.replace(temporary, directory / _CREDENTIAL_FILE)
    finally:
        Path(temporary).unlink(missing_ok=True)


def _panel(settings: Settings) -> str:
    backend = "محلی" if settings.uses_local_api else "ابری"
    pending = (settings.data_dir / _CREDENTIAL_FILE).is_file()
    state = "کلید ثبت شده و منتظر راه‌اندازی است." if pending else "کلیدی ثبت نشده."
    return f"<b>⚙️ تنظیم Bot API</b>\nAPI فعلی: {backend}\n{state}"


_MENU = InlineKeyboardMarkup(inline_keyboard=[[
    InlineKeyboardButton(text="ثبت یا تغییر کلید", callback_data="bot_api:enter"),
]])
_CANCEL = InlineKeyboardMarkup(inline_keyboard=[[
    InlineKeyboardButton(text="انصراف", callback_data="bot_api:cancel"),
]])


@router.message(Command("botapi"))
async def open_panel(message: Message, state: FSMContext, settings: Settings) -> None:
    await state.clear()
    await message.answer(_panel(settings), reply_markup=_MENU)


@router.callback_query(F.data == "bot_api:open")
async def open_panel_callback(query: CallbackQuery, state: FSMContext, settings: Settings) -> None:
    await query.answer()
    await state.clear()
    if isinstance(query.message, Message):
        await query.message.edit_text(_panel(settings), reply_markup=_MENU)


@router.callback_query(F.data == "bot_api:enter")
async def start_entry(query: CallbackQuery, state: FSMContext) -> None:
    await query.answer()
    if not isinstance(query.message, Message):
        return
    await query.message.edit_text(
        "کلیدهای برنامهٔ خودت از my.telegram.org رو در یک پیام، با این قالب بفرست:\n"
        "<pre>API_ID=شناسه\nAPI_HASH=کلید</pre>\n"
        "۵ دقیقه فرصت داری. پیام بعد از دریافت حذف می‌شه. پی‌وی ربات رمزنگاری سرتاسری نداره.",
        reply_markup=_CANCEL,
    )
    await state.set_state(BotAPIForm.awaiting_credentials)
    await state.set_data({"expires_at": time.time() + _WINDOW_SECONDS})


@router.callback_query(F.data == "bot_api:cancel")
async def cancel_entry(query: CallbackQuery, state: FSMContext, settings: Settings) -> None:
    await query.answer()
    await state.clear()
    if isinstance(query.message, Message):
        await query.message.edit_text(_panel(settings), reply_markup=_MENU)


@router.message(StateFilter(BotAPIForm.awaiting_credentials), F.text.regexp(r"(?i)^\s*API_(ID|HASH)\s*="))
async def receive_credentials(message: Message, state: FSMContext, settings: Settings) -> None:
    async with _entry_lock:
        data = await state.get_data()
        await state.clear()
        await _receive(message, settings, data.get("expires_at", 0))


async def _receive(message: Message, settings: Settings, expires_at: float) -> None:
    try:
        await message.delete()
    except TelegramAPIError:
        await message.answer("پیام حذف نشد و کلید هم ذخیره نشد. خودت پاکش کن و دوباره از پنل شروع کن.")
        return
    if time.time() >= expires_at:
        await message.answer("زمان ثبت تموم شد. دوباره از پنل شروع کن.", reply_markup=_MENU)
        return
    credentials = _parse_credentials(message.text or "")
    if credentials is None:
        await message.answer("قالب یا شناسه معتبر نیست. فقط کلید اختصاصی برنامهٔ خودت رو به قالب گفته‌شده بفرست.", reply_markup=_MENU)
        return
    try:
        await asyncio.to_thread(_stage_credentials, settings.data_dir, *credentials)
    except OSError as exc:
        log.warning("bot_api_credentials_save_failed", error_type=type(exc).__name__)
        await message.answer("کلید ذخیره نشد. دوباره امتحان کن.", reply_markup=_MENU)
        return
    await message.answer("کلید خصوصی روی سرور ثبت شد؛ هنوز فعال نشده. ربات فعلاً با API فعلی کار می‌کنه.", reply_markup=_MENU)
