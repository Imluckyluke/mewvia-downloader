import tempfile

import pytest

from app.core.temp_cleanup import download_workspace


def test_startup_cleanup_removes_abandoned_workspace_only(tmp_path):
    root = tmp_path / "tmp"
    root.mkdir()
    stale = root / "tmpaaaaaaaa"
    stale.mkdir()
    (stale / "download.part").write_bytes(b"partial")
    keep = root / "other"
    keep.mkdir()
    link = root / "tmpbbbbbbbb"
    link.symlink_to(keep, target_is_directory=True)
    with download_workspace(root) as removed:
        assert removed == 1
        assert not stale.exists()
        assert link.is_symlink() and keep.exists()
        with tempfile.TemporaryDirectory(dir=root) as active:
            with pytest.raises(RuntimeError, match="Another downloader"):
                with download_workspace(root):
                    pass
            import pathlib
            assert pathlib.Path(active).exists()
