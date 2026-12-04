"""A public, attachment-only HTTP listener for expiring bearer links."""

import asyncio
import os
import re
import stat
import time
from contextlib import suppress
from pathlib import Path

from aiohttp import web
from aiohttp.helpers import content_disposition_header

TTL = 1800
TOKEN = re.compile(r"[A-Za-z0-9_-]{43}")
STAGING_TIMEOUT = 3900  # Longer than the maximum reception deadline.


def prune(root: Path) -> None:
    now = time.time()
    for path in root.iterdir():
        staging = path.name.startswith("part-") and TOKEN.fullmatch(path.name[5:]) is not None
        if not staging and not TOKEN.fullmatch(path.name):
            continue
        with suppress(FileNotFoundError):
            info = path.lstat()
            if stat.S_ISREG(info.st_mode) and now - info.st_mtime >= (STAGING_TIMEOUT if staging else TTL):
                path.unlink()


def create_app(root: Path) -> web.Application:
    async def download(request: web.Request) -> web.StreamResponse:
        token = request.match_info["token"]
        if not TOKEN.fullmatch(token):
            raise web.HTTPNotFound()
        path = root / token
        try:
            info = path.lstat()
        except FileNotFoundError:
            raise web.HTTPNotFound() from None
        if not stat.S_ISREG(info.st_mode) or time.time() - info.st_mtime >= TTL:
            raise web.HTTPNotFound()
        name = request.match_info["name"].strip()[:100] or "download"
        return web.FileResponse(path, headers={
            "Content-Type": "application/octet-stream",
            "Content-Disposition": content_disposition_header("attachment", filename=name),
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
            "Referrer-Policy": "no-referrer",
        })

    async def cleanup(_app):
        async def sweep():
            while True:
                await asyncio.to_thread(prune, root)
                await asyncio.sleep(15)

        task = asyncio.create_task(sweep())
        try:
            yield
        finally:
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task

    app = web.Application(client_max_size=1024)
    app.router.add_get("/f/{token}/{name}", download)
    app.cleanup_ctx.append(cleanup)
    return app


if __name__ == "__main__":
    root = Path(os.environ.get("FILE_LINK_DIR", "/var/spool/mewvia-file-links"))
    web.run_app(create_app(root), host=os.environ.get("FILE_LINK_BIND", "0.0.0.0"),
                port=int(os.environ.get("FILE_LINK_PORT", "2526")), access_log=None)
