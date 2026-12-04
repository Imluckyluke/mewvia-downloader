"""Rich Bot API methods not yet exposed by the installed aiogram release."""

from html import unescape
import re
from typing import Any

from aiogram.enums import ChatType
from aiogram.exceptions import TelegramBadRequest, TelegramNotFound
from aiogram.methods.base import TelegramMethod
from aiogram.types import InlineKeyboardMarkup, LinkPreviewOptions, Message, ReplyParameters


class SendRich(TelegramMethod[Message]):
    __api_method__ = "sendRichMessage"
    __returning__ = Message
    chat_id: int
    rich_message: dict[str, Any]
    reply_markup: InlineKeyboardMarkup | None = None
    reply_parameters: ReplyParameters | None = None
    message_thread_id: int | None = None


class EditRich(TelegramMethod[Message | bool]):
    __api_method__ = "editMessageText"
    __returning__ = Message | bool
    chat_id: int
    message_id: int
    rich_message: dict[str, Any]
    reply_markup: InlineKeyboardMarkup | None = None


def payload(blocks: list[dict]) -> dict:
    return {"blocks": blocks, "is_rtl": True, "skip_entity_detection": True}


def allows_rich(bot, chat_id: int) -> bool:
    # Telegram private chat IDs are positive and equal the recipient's user ID.
    return chat_id > 0 and chat_id == getattr(bot, "rich_private_chat_id", None)


def _allows_message(message) -> bool:
    return (isinstance(message, Message) and message.chat.type == ChatType.PRIVATE
            and allows_rich(message.bot, message.chat.id))


def text_blocks(text: str) -> list[dict]:
    """Render short Persian status cards without interpreting external text as markup."""
    lines = [unescape(re.sub(r"<[^>]*>", "", line)) for line in text.splitlines() if line.strip()]
    if not lines:
        return [{"type": "paragraph", "text": text}]
    blocks = [{"type": "paragraph", "text": {"type": "bold", "text": lines[0]}}]
    if len(lines) > 1:
        blocks.append({"type": "paragraph", "text": "\n".join(lines[1:])})
    return blocks


async def edit_rich(message: Message, blocks: list[dict], fallback: str, *, markup=None):
    if _allows_message(message):
        try:
            return await message.bot(EditRich(chat_id=message.chat.id, message_id=message.message_id,
                                              rich_message=payload(blocks), reply_markup=markup))
        except TelegramBadRequest as exc:
            if "message is not modified" in exc.message.lower():
                return None
        except TelegramNotFound:
            pass
    if markup is None and not isinstance(message, Message):
        return await message.edit_text(fallback)
    options = {"link_preview_options": LinkPreviewOptions(is_disabled=True)} if isinstance(message, Message) else {}
    return await message.edit_text(fallback, reply_markup=markup, **options)


async def send_rich(message: Message, blocks: list[dict], fallback: str, *, markup=None, reply=False):
    if _allows_message(message):
        try:
            return await message.bot(SendRich(
                chat_id=message.chat.id, rich_message=payload(blocks), reply_markup=markup,
                reply_parameters=ReplyParameters(message_id=message.message_id, allow_sending_without_reply=True) if reply else None,
                message_thread_id=message.message_thread_id if message.is_topic_message else None,
            ))
        except (TelegramBadRequest, TelegramNotFound):
            pass
    return await (message.reply if reply else message.answer)(fallback, reply_markup=markup)
