"""Clean abandoned download workspaces while holding an exclusive instance lock."""

import fcntl
import os
import re
import shutil
import stat
from contextlib import contextmanager
from pathlib import Path

_WORKSPACE = re.compile(r"tmp[a-z0-9_]{8}")


@contextmanager
def download_workspace(root: Path):
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    root_stat = root.lstat()
    if not stat.S_ISDIR(root_stat.st_mode) or root_stat.st_uid != os.geteuid():
        raise RuntimeError("Unsafe download workspace")
    flags = os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK
    with os.fdopen(os.open(root / ".instance.lock", flags, 0o600), "r+b") as lock:
        if not stat.S_ISREG(os.fstat(lock.fileno()).st_mode):
            raise RuntimeError("Unsafe download workspace lock")
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise RuntimeError("Another downloader is using this workspace") from None
        removed = 0
        for path in root.iterdir():
            if not _WORKSPACE.fullmatch(path.name):
                continue
            info = path.lstat()
            if (stat.S_ISDIR(info.st_mode) and info.st_uid == root_stat.st_uid
                    and info.st_dev == root_stat.st_dev and not path.is_mount()):
                shutil.rmtree(path)
                removed += 1
        yield removed
