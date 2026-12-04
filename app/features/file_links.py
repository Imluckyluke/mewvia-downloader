"""Receive Telegram attachments only in private chats and publish temporary links."""

import asyncio
import errno
import os
import shutil
from collections import OrderedDict
from contextlib import suppress
from pathlib import Path
from secrets import token_urlsafe
from time import monotonic
from urllib.parse import quote

import aiohttp
from aiogram import Bot, F, Router, html
from aiogram.enums import ChatType
from aiogram.exceptions import TelegramAPIError, TelegramNetworkError, TelegramRetryAfter
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, LinkPreviewOptions, Message

from app.config import Settings
from app.core.units import human_bytes
from app.file_links import TOKEN
from app.features.direct_transfer import transfer_file
from app.media.direct_file import DirectFileError, download_direct_file
from app.ui.transfer_progress import TransferProgress

router = Router(name="file_links")
router.message.filter(F.chat.type == ChatType.PRIVATE)
_active: dict[int, int] = {}
_FILE_LIMIT = 2_000_000_000
_CAPACITY = 6_000_000_000
_RESERVE = 512 * 1024 * 1024
_choices: OrderedDict[str, tuple[float, Message, str]] = OrderedDict()


async def offer_link_choice(message: Message, url: str) -> None:
    now = monotonic()
    while _choices and (len(_choices) >= 512 or next(iter(_choices.values()))[0] <= now):
        _choices.popitem(last=False)
    key = token_urlsafe(12)
    _choices[key] = (now + 600, message, url)
    await message.reply("با این لینک چی کار کنم؟", reply_markup=InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="📎 ارسال فایل", callback_data=f"mirror-choice:file:{key}"),
        InlineKeyboardButton(text="🔗 لینک میرور", callback_data=f"mirror-choice:link:{key}"),
    ]]))


@router.callback_query(F.data.startswith("mirror-choice:"))
async def choose_link_action(query: CallbackQuery, bot: Bot, settings: Settings) -> None:
    if not isinstance(query.message, Message) or query.message.chat.type != ChatType.PRIVATE:
        await query.answer("این گزینه فقط در پی‌وی کار می‌کنه.")
        return
    parts = (query.data or "").split(":", 2)
    if len(parts) != 3:
        await query.answer("این گزینه معتبر نیست.")
        return
    _, action, key = parts
    choice = _choices.get(key)
    if (not choice or choice[0] <= monotonic() or choice[1].chat.id != query.message.chat.id
            or query.from_user.id != query.message.chat.id or action not in {"file", "link"}):
        await query.answer("این گزینه منقضی شده یا برای شما نیست؛ لینک رو دوباره بفرست.", show_alert=True)
        return
    _choices.pop(key)
    await query.answer()
    with suppress(TelegramAPIError):
        await query.message.edit_reply_markup(reply_markup=None)
    _, original, url = choice
    if action == "file":
        await transfer_file(original, url, bot, settings)
    elif settings.file_link_base_url:
        await mirror_url(original, url, settings)
    else:
        await original.reply("میرور فعال نیست.")


class InvalidFile(Exception):
    pass


class BoundedWriter:
    def __init__(self, file, size: int, root: Path):
        self.file = file
        self.size = size
        self.root = root
        self.written = 0
        self.next_check = 0

    def write(self, chunk: bytes):
        self.written += len(chunk)
        if self.written > self.size:
            raise InvalidFile("حجم فایل دریافتی بیشتر از حجمی بود که تلگرام اعلام کرد.")
        if self.written >= self.next_check:
            if shutil.disk_usage(self.root).free < _RESERVE:
                raise InvalidFile("فضای موقت سرور حین دریافت پر شد.")
            self.next_check = self.written + 16 * 1024 * 1024
        return self.file.write(chunk)

    def flush(self):
        self.file.flush()


@router.message(F.document | F.video)
async def receive_file(message: Message, bot: Bot, settings: Settings) -> None:
    if not settings.file_link_base_url or message.chat.type != ChatType.PRIVATE:
        return
    attachment = message.document or message.video
    if attachment is None:
        return
    limit = min(settings.mirror_limit, settings.download_limit)
    size = attachment.file_size
    if not size or size <= 0:
        await message.reply("⚠️ تلگرام حجم معتبر فایل رو اعلام نکرد؛ فایل رو دوباره بفرست.")
        return
    if size > limit:
        limit_label = "۲ گیگابایت" if limit == _FILE_LIMIT else human_bytes(limit)
        await message.reply(f"⚠️ حجم فایل بیشتر از سقف {limit_label} برای ساخت لینکه.")
        return

    async def fetch(stream, _status):
        info = await bot.get_file(attachment.file_id)
        if not info.file_path:
            raise InvalidFile("تلگرام مسیر دریافت این فایل رو برنگردوند.")
        writer = BoundedWriter(stream, size, settings.file_link_dir)
        await bot.download_file(info.file_path, destination=writer, seek=False,
                                timeout=settings.media_download_timeout)
        if writer.written != size:
            raise InvalidFile("فایل کامل از تلگرام دریافت نشد.")
        return attachment.file_name or ("video.mp4" if message.video else "download"), size

    await _publish(message, settings, size, settings.media_download_timeout, fetch, remote=False)


async def mirror_url(message: Message, url: str, settings: Settings) -> None:
    if not settings.file_link_base_url or message.chat.type != ChatType.PRIVATE:
        return

    limit = settings.mirror_limit

    async def fetch(stream, status):
        async with TransferProgress(status, "⬇️ دانلود برای میرور") as progress:
            return await download_direct_file(
                url, stream, settings.file_link_dir, limit,
                blocked_ips=settings.leech_blocked_ips, timeout=settings.direct_download_timeout,
                progress=progress.update,
            )

    await _publish(message, settings, limit, settings.direct_download_timeout, fetch, remote=True)


async def _publish(message, settings: Settings, reservation: int, timeout: int, fetch, *, remote: bool) -> None:
    user = message.chat.id
    if user in _active:
        await message.reply("⏳ فایل قبلی‌ات هنوز در حال دریافته؛ بعد از پایانش دوباره بفرست.")
        return
    if len(_active) >= 3:
        await message.reply("⏳ در حال حاضر ظرفیت دریافت فایل پره؛ کمی بعد دوباره بفرست.")
        return

    root = settings.file_link_dir
    token = token_urlsafe(32)
    staging = root / f"part-{token}"
    published = root / token
    _active[user] = reservation
    try:
        stored = 0
        for path in root.iterdir():
            if TOKEN.fullmatch(path.name):
                try:
                    stored += path.stat().st_size
                except FileNotFoundError:
                    pass
        pending = sum(_active.values())
        if stored + pending > _CAPACITY or shutil.disk_usage(root).free < pending + _RESERVE:
            await message.reply("⚠️ فضای موقت پره؛ چند دقیقه بعد دوباره امتحان کن.")
            return
        status = await message.reply("⬇️ در حال دریافت فایل و ساخت لینک…")
        try:
            async with asyncio.timeout(timeout):
                with staging.open("xb") as stream:
                    name, size = await fetch(stream, status)
                    os.fchmod(stream.fileno(), 0o640)
                os.utime(staging, None)
                staging.rename(published)
        except (TelegramAPIError, aiohttp.ClientError, OSError, TimeoutError, InvalidFile, DirectFileError, ValueError) as exc:
            if isinstance(exc, (InvalidFile, DirectFileError)):
                reason = str(exc)
            elif isinstance(exc, TimeoutError):
                reason = "مهلت دانلود از لینک تمام شد." if remote else "مهلت دریافت فایل از تلگرام تمام شد."
            elif isinstance(exc, TelegramRetryAfter):
                reason = "تلگرام موقتاً دریافت فایل رو محدود کرده؛ کمی بعد امتحان کن."
            elif isinstance(exc, (TelegramNetworkError, aiohttp.ClientError)):
                reason = ("ارتباط با سرور لینک قطع شد یا برقرار نشد." if remote else
                          "ارتباط با سرویس دریافت فایل تلگرام قطع شد یا برقرار نشد.")
            elif isinstance(exc, TelegramAPIError):
                reason = "تلگرام درخواست دریافت این فایل رو نپذیرفت."
            elif isinstance(exc, ValueError):
                reason = "لینک یا مسیر دریافت فایل معتبر نبود."
            elif exc.errno in (errno.ENOSPC, errno.EDQUOT):
                reason = "فضای موقت سرور کافی نیست."
            else:
                reason = "خواندن فایل تلگرام یا ذخیرهٔ موقت روی سرور ممکن نبود."
            await status.edit_text(f"❌ لینک ساخته نشد.\n{html.quote(reason)}")
            return
        name = name.replace("\\", "/")
        name = name.rsplit("/", 1)[-1].strip()[:100] or "download"
        if name in {".", ".."}:
            name = "download"
        url = f"{settings.file_link_base_url.rstrip('/')}/f/{token}/{quote(name, safe='')}"
        await status.edit_text(
            f'✅ <a href="{html.quote(url)}">دانلود مستقیم فایل</a>\n'
            f"حجم: <code>{human_bytes(size)}</code> · اعتبار: ۳۰ دقیقه\n"
            "هر کسی لینک رو داشته باشه می‌تونه فایل رو دانلود کنه.",
            link_preview_options=LinkPreviewOptions(is_disabled=True),
        )
    except OSError:
        await message.reply("❌ فضای موقت دریافت فایل در دسترس نیست.")
    finally:
        _active.pop(user, None)
        with suppress(OSError):
            staging.unlink(missing_ok=True)
