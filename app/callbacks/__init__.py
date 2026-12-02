"""Typed callback data used by the standalone feature set.

Every inline button uses a `CallbackData` factory rather than a hand-built
string, so a typo becomes a parse error at development time instead of a button
that silently does nothing.
"""

from __future__ import annotations

from app.callbacks.downloader import DownloaderCB
from app.callbacks.music_search import MusicSearchCB
from app.callbacks.nav import DemoCB, MenuCB, NoopCB, PageCB
from app.callbacks.shazam import ShazamCB

__all__ = [
    "DemoCB",
    "DownloaderCB",
    "MenuCB",
    "MusicSearchCB",
    "NoopCB",
    "PageCB",
    "ShazamCB",
]
