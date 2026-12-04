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
from app.core.units import fa_to_en_digits
from app.media.user_transfer import transfers

router = Router(name="bot_api_settings")
log = get_logger(__name__)
_FORM = re.compile(r"(?:API[ _-]*ID\s*[:=]\s*)?([0-9]{1,10})\s+"
                   r"(?:API[ _-]*HASH\s*[:=]\s*)?([0-9a-f]{32})", re.IGNORECASE)
_INVISIBLE = str.maketrans('', '', '\u200b\u200c\u200d\u200e\u200f\u061c\ufeff')
_WINDOW_SECONDS = 300
_CREDENTIAL_FILE = "bot-api-pending.json"
_ACTIVATE = "bot-api-activate"
_STATUS = Path("/var/lib/mewvia-api-activation/status")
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
    match = _FORM.fullmatch(fa_to_en_digits(text.translate(_INVISIBLE)).strip())
    if not match:
        return None
    api_id = int(match[1])
    if not 0 < api_id <= 2_147_483_647:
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
    state = "کلید ذخیره شده؛ هنوز روی سرویس فعال نشده." if pending else "هنوز کلیدی ثبت نکردی."
    activation = _activation_status()
    if (settings.data_dir / _ACTIVATE).exists() or activation == "working":
        state = "درخواست راه‌اندازی ثبت شده. ربات ممکنه چند لحظه قطع بشه."
    elif activation == "failed":
        state = "راه‌اندازی کامل نشد. اگه ربات جواب می‌ده دوباره امتحان کن؛ در غیر این صورت مدیر سرور باید وضعیت سرویس رو چک کنه."
    elif activation == "active" and settings.uses_local_api and not pending:
        state = "Bot API محلی فعاله."
    return f"<b>⚙️ تنظیم Bot API</b>\nAPI فعلی: {backend}\n{state}"


def _activation_status() -> str:
    try:
        return _STATUS.read_text().strip()
    except OSError:
        return ""


def _can_activate(settings: Settings) -> bool:
    activation = _activation_status()
    return ((activation == "failed" or (activation == "ready" and not settings.uses_local_api))
            and settings.data_dir == Path("/var/lib/mewvia-downloader")
            and (settings.data_dir / _CREDENTIAL_FILE).is_file()
            and not (settings.data_dir / _ACTIVATE).exists())


_MENU = InlineKeyboardMarkup(inline_keyboard=[
    [InlineKeyboardButton(text="ثبت یا تغییر کلید", callback_data="bot_api:enter")],
    [InlineKeyboardButton(text="‹ تنظیمات مالک", callback_data="access:settings")],
])


def _menu(settings: Settings) -> InlineKeyboardMarkup:
    if not _can_activate(settings):
        return _MENU
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🚀 راه‌اندازی API محلی", callback_data="bot_api:activate")],
        *_MENU.inline_keyboard,
    ])
_CANCEL = InlineKeyboardMarkup(inline_keyboard=[[
    InlineKeyboardButton(text="انصراف", callback_data="bot_api:cancel"),
]])


@router.message(Command("botapi"))
async def open_panel(message: Message, state: FSMContext, settings: Settings) -> None:
    await state.clear()
    await message.answer(_panel(settings), reply_markup=_menu(settings))


@router.callback_query(F.data == "bot_api:open")
async def open_panel_callback(query: CallbackQuery, state: FSMContext, settings: Settings) -> None:
    await query.answer()
    await state.clear()
    if isinstance(query.message, Message):
        await query.message.edit_text(_panel(settings), reply_markup=_menu(settings))


@router.callback_query(F.data == "bot_api:activate")
async def confirm_activation(query: CallbackQuery, settings: Settings) -> None:
    if not _can_activate(settings):
        await query.answer("راه‌اندازی از این پنل فعلاً در دسترس نیست.", show_alert=True)
        return
    await query.answer()
    if isinstance(query.message, Message):
        await query.message.edit_text(
            "ربات از API ابری به API محلی می‌ره و یه بار راه‌اندازی دوباره می‌شه. ادامه بدم؟",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[[
                InlineKeyboardButton(text="✅ راه‌اندازی کن", callback_data="bot_api:activate:yes"),
                InlineKeyboardButton(text="انصراف", callback_data="bot_api:open"),
            ]]),
        )


@router.callback_query(F.data == "bot_api:activate:yes")
async def request_activation(query: CallbackQuery, settings: Settings, state: FSMContext) -> None:
    async with _entry_lock:
        if not _can_activate(settings):
            await query.answer("درخواست قبلاً ثبت شده یا فعلاً قابل اجرا نیست.", show_alert=True)
            return
        if transfers:
            await query.answer("اول بذار انتقال‌های فعلی تموم بشن.", show_alert=True)
            return
        await state.clear()
        await query.answer()
        if isinstance(query.message, Message):
            await query.message.edit_text("⏳ دارم راه‌اندازی رو شروع می‌کنم. بعد از برگشت ربات، /botapi رو بزن.")
        try:
            # A fixed, empty signal only. No command, endpoint or credentials go in it.
            fd = os.open(settings.data_dir / _ACTIVATE, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW, 0o600)
            os.close(fd)
        except FileExistsError:
            pass
        except OSError:
            if isinstance(query.message, Message):
                await query.message.edit_text("نتونستم درخواست راه‌اندازی رو ثبت کنم.", reply_markup=_menu(settings))


@router.callback_query(F.data == "bot_api:enter")
async def start_entry(query: CallbackQuery, state: FSMContext) -> None:
    await query.answer()
    if not isinstance(query.message, Message):
        return
    await query.message.edit_text(
        "API ID و API Hash رو توی یه پیام بفرست؛ اول شناسه، بعد هش. با برچسب یا بدون برچسب فرقی نداره:\n"
        "<pre>API_ID=شناسه\nAPI_HASH=کلید</pre>\n"
        "۵ دقیقه وقت داری. ربات بعد از دریافت، پیامت رو پاک می‌کنه. این چت رمزنگاری سرتاسری نداره.",
        reply_markup=_CANCEL,
    )
    await state.set_state(BotAPIForm.awaiting_credentials)
    await state.set_data({"expires_at": time.time() + _WINDOW_SECONDS})


@router.callback_query(F.data == "bot_api:cancel")
async def cancel_entry(query: CallbackQuery, state: FSMContext, settings: Settings) -> None:
    await query.answer()
    await state.clear()
    if isinstance(query.message, Message):
        await query.message.edit_text(_panel(settings), reply_markup=_menu(settings))


@router.message(StateFilter(BotAPIForm.awaiting_credentials), F.text, ~F.text.startswith("/"))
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
        await message.answer("نتونستم شناسه و هش رو بخونم. دوباره از پنل شروع کن و شناسهٔ عددی و هش ۳۲ کاراکتری رو با فاصله یا توی دو خط بفرست.", reply_markup=_MENU)
        return
    try:
        await asyncio.to_thread(_stage_credentials, settings.data_dir, *credentials)
    except OSError as exc:
        log.warning("bot_api_credentials_save_failed", error_type=type(exc).__name__)
        await message.answer("کلید ذخیره نشد. دوباره امتحان کن.", reply_markup=_MENU)
        return
    prompt = ("کلید روی سرور ذخیره شد. برای جابه‌جایی، «راه‌اندازی API محلی» رو بزن."
              if _can_activate(settings) else "کلید روی سرور ذخیره شد؛ هنوز فعال نشده.")
    await message.answer(prompt, reply_markup=_menu(settings))
