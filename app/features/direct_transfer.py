"""Private /dme command with limited concurrency and bounded upload retries."""

from __future__ import annotations

import asyncio
import errno
from html import escape
from secrets import token_urlsafe
from collections import deque
from collections.abc import AsyncGenerator
from contextlib import suppress
from tempfile import TemporaryFile
from typing import BinaryIO
from urllib.parse import urlsplit

import aiohttp
from aiogram import Bot, F, Router
from aiogram.enums import ChatType
from aiogram.exceptions import TelegramAPIError, TelegramNetworkError, TelegramRetryAfter
from aiogram.filters import Command, CommandObject
from aiogram.methods import SendDocument
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, InputFile, Message, ReplyParameters

from app.config import Settings
from app.core.logging import get_logger
from app.core.errors import ConversionError
from app.core.units import fa_digits, human_bytes
from app.media.direct_file import CHUNK_SIZE, DirectFileError, download_direct_file
from app.media.user_transfer import GroupFileSizeError, check_transfer_size, transfer_scope, upload_limit
from app.ui.progress import render_activity_bar
from app.ui.rich import edit_rich, send_rich, text_blocks
from app.ui.transfer_progress import TransferProgress

router = Router(name="direct_transfer")
log = get_logger(__name__)
ACTIVE_LIMIT = 3
QUEUE_LIMIT = 20
UPLOAD_ATTEMPTS = 3
_stoppable: dict[str, tuple[int, int, int, asyncio.Task]] = {}
_STOP = "dme_stop:"
_FILE_SUFFIXES = (".zip", ".rar", ".7z", ".tar", ".gz", ".xz", ".bz2", ".iso", ".img", ".bin",
                  ".apk", ".pdf", ".epub", ".exe", ".msi", ".deb", ".torrent",
                  ".mkv", ".mp4", ".webm", ".mov", ".avi", ".m4v", ".mp3", ".m4a", ".ogg", ".wav", ".flac")


def is_bare_file_url(url: str) -> bool:
    try:
        return urlsplit(url).path.lower().endswith(_FILE_SUFFIXES)
    except ValueError:
        return False


@router.callback_query(F.data.startswith(_STOP))
async def stop_direct_transfer(query: CallbackQuery) -> None:
    job = _stoppable.get(query.data or "")
    if (not job or not isinstance(query.message, Message)
            or query.from_user.id != job[0] or query.message.chat.id != job[1] or query.message.message_id != job[2]
            or job[3].done() or job[3].cancelling()):
        await query.answer("این انتقال دیگه قابل توقف نیست.", show_alert=True)
        return
    job[3].cancel()
    await query.answer("درخواست توقف ثبت شد.")


class TransferQueue:
    """One live or pending request per user. Admit waiting users in FIFO order."""

    def __init__(self) -> None:
        self.active: set[int] = set()
        self.waiting: deque[tuple[int, asyncio.Future[None]]] = deque()

    def join(self, user: int | str) -> tuple[asyncio.Future[None], int]:
        if user in self.active or any(uid == user for uid, _ in self.waiting):
            raise DirectFileError("اول بذار درخواست قبلی‌ات تموم بشه.")
        if len(self.waiting) >= QUEUE_LIMIT:
            raise DirectFileError("صف دانلود فعلاً پره؛ بعداً دوباره امتحان کن.")
        ready = asyncio.get_running_loop().create_future()
        self.waiting.append((user, ready))
        self._admit()
        return ready, len(self.waiting) if not ready.done() else 0

    def finish(self, user: int | str, ready: asyncio.Future[None]) -> None:
        self.active.discard(user)
        with suppress(ValueError):
            self.waiting.remove((user, ready))
        if not ready.done():
            ready.cancel()
        self._admit()

    def _admit(self) -> None:
        while self.waiting and len(self.active) < ACTIVE_LIMIT:
            user, ready = self.waiting.popleft()
            if not ready.cancelled():
                self.active.add(user)
                ready.set_result(None)


class OpenFileUpload(InputFile):
    """Read the open anonymous file again from the start on each upload."""

    def __init__(self, source: BinaryIO, name: str, *, progress: TransferProgress | None = None,
                 size: int | None = None) -> None:
        super().__init__(filename=name, chunk_size=CHUNK_SIZE)
        self.source = source
        self.progress = progress
        self.size = size

    async def read(self, bot: Bot) -> AsyncGenerator[bytes, None]:
        offset = 0
        while True:
            self.source.seek(offset)
            chunk = self.source.read(self.chunk_size)
            if not chunk:
                break
            offset += len(chunk)
            yield chunk
            if self.progress:
                self.progress.update(offset, self.size)


_queue = TransferQueue()


async def _note(status: Message, text: str, *, markup: InlineKeyboardMarkup | None = None) -> None:
    with suppress(TelegramAPIError, TimeoutError):
        async with asyncio.timeout(5):
            if isinstance(status, Message):
                await edit_rich(status, text_blocks(text), text, markup=markup)
            else:
                await status.edit_text(text, reply_markup=markup)


async def _send_with_retries(
    bot: Bot, message: Message, status: Message, source: BinaryIO, filename: str, size: int, timeout: int,
    markup: InlineKeyboardMarkup,
) -> str | None:
    for attempt in range(1, UPLOAD_ATTEMPTS + 1):
        title = f"⬆️ ارسال فایل · تلاش {fa_digits(str(attempt))} از ۳"
        delay = 2 ** attempt
        try:
            progress = TransferProgress(status, title, upload=True, reply_markup=markup)
            progress.update(0, size)
            await _note(status, progress.render(0), markup=markup)
            async with progress:
                await bot(
                    SendDocument(
                        chat_id=message.chat.id,
                        document=OpenFileUpload(source, filename, progress=progress, size=size),
                        caption=f"حجم کل: <code>{human_bytes(size)}</code>",
                        reply_parameters=ReplyParameters(message_id=message.message_id, allow_sending_without_reply=True),
                        disable_content_type_detection=True,
                    ),
                    request_timeout=timeout,
                )
            return None
        except TelegramRetryAfter as exc:
            delay = max(delay, exc.retry_after)
            reason = "تلگرام موقتاً ارسال‌ها رو محدود کرده."
        except (TelegramAPIError, TimeoutError, aiohttp.ClientError, OSError) as exc:
            original = getattr(exc, "original", None) if isinstance(exc, TelegramNetworkError) else exc
            log.warning("direct_upload_attempt_failed", attempt=attempt, error_type=type(exc).__name__,
                        transport_error=type(original).__name__ if original is not None else None)
            if isinstance(original, TimeoutError):
                reason = "ارسال در مهلت این تلاش تأیید نشد."
            elif isinstance(original, aiohttp.ServerDisconnectedError):
                reason = "Bot API اتصال رو پیش از تأیید ارسال بست."
            elif isinstance(exc, (TelegramNetworkError, aiohttp.ClientError)):
                reason = "ارتباط با سرویس ارسال تلگرام برقرار نموند."
            elif isinstance(exc, OSError):
                reason = "خواندن فایل موقت برای ارسال ممکن نبود."
            else:
                reason = "تلگرام درخواست ارسال فایل رو نپذیرفت."
        if attempt < UPLOAD_ATTEMPTS:
            await _note(status, f"<b>↻ ارسال دوباره</b>\n{reason}\nهمون فایل دوباره ارسال می‌شه؛ دانلود تکرار نمی‌شه.", markup=markup)
            await asyncio.sleep(delay)
    return reason


@router.message(Command("dme", ignore_case=True), F.chat.type == ChatType.PRIVATE)
async def direct_transfer(message: Message, command: CommandObject, bot: Bot, settings: Settings) -> None:
    url = (command.args or "").strip()
    await transfer_file(message, url, bot, settings)


@transfer_scope
async def transfer_file(message: Message, url: str, bot: Bot, settings: Settings) -> None:
    limit = upload_limit(settings, message.chat.id)
    current_limit = "۲۰۰۰ مگابایت" if limit > 50 * 1024 * 1024 else "۵۰ مگابایت"
    if not url or any(ch.isspace() for ch in url):
        await message.reply(f"یک لینک مستقیم بفرست:\n<code>/Dme https://example.com/file.zip</code>\nسقف فعلی: {current_limit}.")
        return
    if message.from_user is None:
        return
    user = message.from_user.id
    nonce = _STOP + token_urlsafe(9)
    try:
        ready, position = _queue.join(nonce)
    except DirectFileError as exc:
        await message.reply(str(exc))
        return
    markup = InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="⏹ توقف", callback_data=nonce),
    ]])
    status = None
    try:
        downloading = f"<b>⬇️ دانلود فایل</b>\n<code>{render_activity_bar()}</code>\nدر حال اتصال به سرور لینک…"
        text = (f"<b>⏳ در صف انتقال</b>\nجایگاه هنگام ورود: {fa_digits(str(position))}"
                if position else downloading)
        status = await send_rich(message, text_blocks(text), text, markup=markup, reply=True)
        task = asyncio.current_task()
        assert task is not None
        _stoppable[nonce] = (user, message.chat.id, status.message_id, task)
        await ready
        if position:
            await _note(status, downloading, markup=markup)
        try:
            with TemporaryFile(mode="w+b", dir=settings.tmp_dir) as file:
                async with TransferProgress(status, "⬇️ دانلود فایل", reply_markup=markup) as progress:
                    def on_progress(done: int, total: int | None) -> None:
                        check_transfer_size(total if total is not None else done)
                        progress.update(done, total)

                    filename, size = await download_direct_file(
                        url, file, settings.tmp_dir, limit,
                        blocked_ips=settings.leech_blocked_ips,
                        timeout=settings.direct_download_timeout,
                        progress=on_progress,
                    )
                check_transfer_size(size)
                upload_timeout = settings.direct_upload_timeout
                try:
                    async with asyncio.timeout(upload_timeout):
                        upload_error = await _send_with_retries(
                            bot, message, status, file, filename, size, upload_timeout, markup,
                        )
                except TimeoutError:
                    upload_error = ""
            if upload_error == "":
                await _note(status, "<b>⌛ مهلت ارسال تمام شد</b>\nفایل موقت ربات پاک شد. اگر تلگرام فایل رو قبلاً گرفته باشه، ممکنه پیام هنوز برسه.")
            elif upload_error is None:
                with suppress(TelegramAPIError, TimeoutError):
                    await status.delete()
            else:
                await _note(status, f"<b>❌ ارسال ناموفق</b>\nآخرین تلاش: {upload_error}\nبعد از ۳ تلاش، فایل موقت پاک شد.")
        except GroupFileSizeError as exc:
            await _note(status, escape(str(exc)))
        except (DirectFileError, ConversionError) as exc:
            await _note(status, f"<b>❌ دانلود ناموفق</b>\n{escape(str(exc))}\nسقف فعلی: {current_limit}.")
        except (aiohttp.ClientError, TimeoutError, OSError, ValueError) as exc:
            log.warning("direct_file_download_failed", error_type=type(exc).__name__)
            if isinstance(exc, aiohttp.SocketTimeoutError):
                reason = "سرور لینک برای مدتی داده‌ای نفرستاد."
            elif isinstance(exc, aiohttp.ConnectionTimeoutError):
                reason = "اتصال به سرور لینک به‌موقع برقرار نشد."
            elif isinstance(exc, TimeoutError):
                reason = "مهلت دانلود تمام شد و فایل کامل دریافت نشد."
            elif isinstance(exc, aiohttp.ClientPayloadError):
                reason = "سرور لینک فایل رو ناقص فرستاد."
            elif isinstance(exc, aiohttp.InvalidURL | ValueError):
                reason = "آدرس لینک معتبر نیست."
            elif isinstance(exc, aiohttp.ClientError):
                reason = "ارتباط با سرور لینک برقرار نشد یا قطع شد."
            elif exc.errno in (errno.ENOSPC, errno.EDQUOT):
                reason = "فضای موقت سرور برای ادامهٔ دانلود کافی نیست."
            else:
                reason = "نوشتن یا خواندن فایل موقت روی سرور ممکن نبود."
            await _note(status, f"<b>❌ دانلود ناموفق</b>\n{reason}")
    except asyncio.CancelledError:
        if status is not None:
            await _note(status, "<b>⏹ انتقال متوقف شد</b>\nاگر تلگرام فایل رو قبلاً دریافت کرده باشه، ممکنه پیام ارسال بشه.")
        raise
    finally:
        _stoppable.pop(nonce, None)
        _queue.finish(nonce, ready)
