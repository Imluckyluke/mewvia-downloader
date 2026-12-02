"""Check imports and system dependencies without contacting Telegram or providers."""

from __future__ import annotations

import argparse
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory

from app.bot import create_dispatcher
from app.config import Settings
from app.db.base import Base
from app.media.downloader import SUPPORTED_PLATFORMS, _build_ytdlp_opts, _make_ydl


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--imports-only", action="store_true", help="Skip checks for external media tools.")
    args = parser.parse_args()
    with TemporaryDirectory() as tmp:
        settings = Settings(bot_token="123:offline-check", data_dir=Path(tmp), redis_url="", _env_file=None)
        dispatcher = create_dispatcher(settings)
        assert {"message", "callback_query"} <= set(dispatcher.resolve_used_update_types())
        assert Base.metadata.tables, "No SQLAlchemy models registered"
        with _make_ydl(_build_ytdlp_opts()) as client:
            assert client is not None
    print("Imports, routes, database metadata and yt-dlp: OK")
    print("Download providers: " + ", ".join(sorted(SUPPORTED_PLATFORMS)) + ", direct media")
    if args.imports_only:
        return 0
    missing = [program for program in ("ffmpeg", "ffprobe") if not shutil.which(program)]
    if not shutil.which("deno") and not shutil.which("node"):
        missing.append("Deno or Node.js (for YouTube)")
    print("Missing: " + ", ".join(missing) if missing else "Media tools: OK")
    return int(bool(missing))


if __name__ == "__main__":
    raise SystemExit(main())
