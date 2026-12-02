"""Admin-only screens shipped in the standalone build.

Only Instagram cookie management is part of this feature set; the broader admin
panel (users, broadcast, settings, statistics) lives in the parent tree.
"""

from __future__ import annotations

from app.admin.cookies_router import router

__all__ = ["router"]
