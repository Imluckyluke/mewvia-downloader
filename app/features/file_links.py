"""Receive Telegram attachments only in private chats and publish temporary links."""

import asyncio
import errno
import os
import shutil
from contextlib import suppress
from pathlib import Path
from secrets import token_urlsafe
from urllib.parse import quote

import aiohttp
from aiogram import Bot, F, Router, html
from aiogram.enums import ChatType
from aiogram.exceptions import TelegramAPIError, TelegramNetworkError, TelegramRetryAfter
from aiogram.types import LinkPreviewOptions, Message

from app.config import Settings
from app.core.units import human_bytes
from app.file_links import TOKEN

router = Router(name="file_links")
router.message.filter(F.chat.type == ChatType.PRIVATE)
_active: dict[int, int] = {}
_FILE_LIMIT = 2_000_000_000
_CAPACITY = 6_000_000_000
_RESERVE = 512 * 1024 * 1024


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
    limit = min(_FILE_LIMIT, settings.download_limit)
    size = attachment.file_size
    if not size or size <= 0:
        await message.reply("⚠️ تلگرام حجم معتبر فایل رو اعلام نکرد؛ فایل رو دوباره بفرست.")
        return
    if size > limit:
        limit_label = "۲ گیگابایت" if limit == _FILE_LIMIT else human_bytes(limit)
        await message.reply(f"⚠️ حجم فایل بیشتر از سقف {limit_label} برای ساخت لینکه.")
        return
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
    _active[user] = size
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
            async with asyncio.timeout(settings.media_download_timeout):
                info = await bot.get_file(attachment.file_id)
                if not info.file_path:
                    raise InvalidFile("تلگرام مسیر دریافت این فایل رو برنگردوند.")
                with staging.open("xb") as stream:
                    writer = BoundedWriter(stream, size, root)
                    await bot.download_file(info.file_path, destination=writer, seek=False,
                                            timeout=settings.media_download_timeout)
                    if writer.written != size:
                        raise InvalidFile("فایل کامل از تلگرام دریافت نشد.")
                    os.fchmod(stream.fileno(), 0o640)
                os.utime(staging, None)
                staging.rename(published)
        except (TelegramAPIError, aiohttp.ClientError, OSError, TimeoutError, InvalidFile) as exc:
            if isinstance(exc, InvalidFile):
                reason = str(exc)
            elif isinstance(exc, TimeoutError):
                reason = "مهلت دریافت فایل از تلگرام تمام شد."
            elif isinstance(exc, TelegramRetryAfter):
                reason = "تلگرام موقتاً دریافت فایل رو محدود کرده؛ کمی بعد امتحان کن."
            elif isinstance(exc, (TelegramNetworkError, aiohttp.ClientError)):
                reason = "ارتباط با سرویس دریافت فایل تلگرام قطع شد یا برقرار نشد."
            elif isinstance(exc, TelegramAPIError):
                reason = "تلگرام درخواست دریافت این فایل رو نپذیرفت."
            elif exc.errno in (errno.ENOSPC, errno.EDQUOT):
                reason = "فضای موقت سرور کافی نیست."
            else:
                reason = "خواندن فایل تلگرام یا ذخیرهٔ موقت روی سرور ممکن نبود."
            await status.edit_text(f"❌ لینک ساخته نشد.\n{reason}")
            return
        name = (attachment.file_name or ("video.mp4" if message.video else "download")).replace("\\", "/")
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
