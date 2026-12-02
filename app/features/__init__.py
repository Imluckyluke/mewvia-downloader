"""Feature packages shipped by the standalone downloader bot.

`load_features()` imports every feature module so their `register()` calls run.
This is the single place to add a new capability. The standalone build only
contains the downloader, music search, Shazam and Instagram-cookie admin
features; the converters, editors, games and sponsor gates are intentionally
absent.
"""

from __future__ import annotations

from app.features.registry import Feature, all_features, menu_features, register

__all__ = ["Feature", "all_features", "load_features", "menu_features", "register"]

_loaded = False


def load_features() -> list[Feature]:
    """Import feature modules once, then return the registry contents."""
    global _loaded
    if not _loaded:
        # Import for side effects: each module calls registry.register().
        from app.admin import cookies_router  # noqa: F401
        from app.features import downloader, music_search, shazam  # noqa: F401

        _loaded = True
    return all_features()
