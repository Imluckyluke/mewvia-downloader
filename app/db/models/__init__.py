"""ORM models shipped with the standalone feature set.

Every model must be imported here so it is attached to ``Base.metadata`` before
the parent creates the tables. The parent owns the shared engine; the reduced set
below is the full dependency closure of the downloader, music search, Shazam,
lyrics and Instagram-cookie admin features.
"""

from __future__ import annotations

from app.db.models.conversion import Conversion
from app.db.models.emoji_slot import EmojiSlot
from app.db.models.instagram_cookie import InstagramCookie
from app.db.models.setting import Setting
from app.db.models.user import User

__all__ = [
    "Conversion",
    "EmojiSlot",
    "InstagramCookie",
    "Setting",
    "User",
]
