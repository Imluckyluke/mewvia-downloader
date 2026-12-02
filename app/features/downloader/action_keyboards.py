"""Navigation keyboards attached to downloaded media.

The standalone downloader does not ship the conversion/editor tool chain, so the
old next-step action buttons (video tools, filters, sticker packs, …) would be
dead ends. Every downloaded item instead gets a single, always-valid home button
that returns the user to the main menu.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from app.callbacks.nav import MenuCB
from app.ui.kb import KB, inline_button
from app.ui.styles import Style
from app.ui.texts import t

if TYPE_CHECKING:
    from app.ui.emoji import EmojiRegistry


def _build_home_kb(registry: EmojiRegistry) -> KB:
    kb = KB(registry)
    kb.row(
        inline_button(
            t("common.back"),
            callback_data=MenuCB(target="root").pack(),
            style=Style.PRIMARY,
            emoji_slot="back",
            registry=registry,
        )
    )
    return kb


def build_video_actions_kb(registry: EmojiRegistry) -> KB:
    """Home navigation for a delivered video."""
    return _build_home_kb(registry)


def build_audio_actions_kb(registry: EmojiRegistry) -> KB:
    """Home navigation for a delivered audio track."""
    return _build_home_kb(registry)


def build_photo_actions_kb(registry: EmojiRegistry) -> KB:
    """Home navigation for a delivered photo/gallery item."""
    return _build_home_kb(registry)
