"""Size-aware admission across downloader entry points and worker threads."""

from contextvars import ContextVar
from dataclasses import dataclass
from functools import wraps
from threading import Lock

from aiogram.enums import ChatType
from aiogram.types import CallbackQuery

from app.core.errors import ConversionError
from app.core.units import human_bytes

SMALL_FILE_LIMIT = 50 * 1024 * 1024
BUSY_TEXT = "یک فایل بالای ۵۰ مگابایت در حال انتقال داری. اول اون رو تموم یا متوقف کن."
GROUP_LIMIT_TEXT = "⚠️ این فایل بیشتر از ۵۰ مگابایته و ربات توی گروه دانلودش نمی‌کنه. لینک رو در پی‌وی ربات بفرست."


class GroupFileSizeError(ConversionError):
    def __init__(self) -> None:
        job = _current.get()
        limit = job.group_limit if job is not None else SMALL_FILE_LIMIT
        super().__init__(GROUP_LIMIT_TEXT if limit == SMALL_FILE_LIMIT else
                         f"⚠️ حجم فایل بیشتر از سقف گروه ({limit // 1_000_000} MB) است. لینک رو در پی‌وی بفرست.")


def group_size_limited() -> bool:
    job = _current.get()
    return job is not None and job.group
_lock = Lock()
_heavy: dict[int, 'Transfer'] = {}


@dataclass(eq=False)
class Transfer:
    user_id: int
    group: bool
    group_limit: int = SMALL_FILE_LIMIT
    closed: bool = False


_current: ContextVar[Transfer | None] = ContextVar("media_transfer", default=None)


def check_transfer_size(size: int) -> None:
    job = _current.get()
    if job is None or size <= (job.group_limit if job.group else SMALL_FILE_LIMIT):
        return
    if job.group:
        raise GroupFileSizeError()
    with _lock:
        if job.closed:
            raise ConversionError("انتقال دیگه فعال نیست.")
        if _heavy.setdefault(job.user_id, job) is not job:
            raise ConversionError(BUSY_TEXT)


def upload_limit(settings, chat_id: int) -> int:
    if chat_id < 0:
        group_limit = settings.max_group_mb * 1_000_000 if settings.max_group_mb else SMALL_FILE_LIMIT
        return min(settings.api_upload_limit, group_limit)
    return settings.upload_limit


def size_caption(size: int) -> str:
    return f"حجم کل: <code>{human_bytes(size) if size > 0 else 'نامشخص'}</code>"


def transfer_scope(handler):
    @wraps(handler)
    async def wrapped(*args, **kwargs):
        event = args[0] if args else kwargs.get("message", kwargs.get("query"))
        if event is None or event.from_user is None or _current.get() is not None:
            return await handler(*args, **kwargs)
        message = event.message if isinstance(event, CallbackQuery) else event
        group = getattr(getattr(message, "chat", None), "type", None) in (ChatType.GROUP, ChatType.SUPERGROUP)
        settings = kwargs.get("settings") or (args[-1] if args and hasattr(args[-1], "max_group_mb") else None)
        limit = upload_limit(settings, -1) if group and settings is not None else SMALL_FILE_LIMIT
        job = Transfer(event.from_user.id, group, group_limit=limit)
        token = _current.set(job)
        try:
            return await handler(*args, **kwargs)
        finally:
            with _lock:
                job.closed = True
                if _heavy.get(job.user_id) is job:
                    del _heavy[job.user_id]
            _current.reset(token)

    return wrapped
