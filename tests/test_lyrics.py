"""Lyrics formatting, provider fallbacks and MP3 embedding (offline)."""

from __future__ import annotations

from pathlib import Path
from urllib.parse import unquote

import pytest
from mutagen.id3 import ID3

from app.media import lyrics as lyr


class DummyRegistry:
    def text(self, slot: str) -> str:
        return f"[{slot}]"


class _Resp:
    def __init__(self, status: int, payload, error: Exception | None = None) -> None:
        self.status = status
        self.payload = payload
        self.error = error

    async def __aenter__(self):
        if self.error is not None:
            raise self.error
        return self

    async def __aexit__(self, *exc: object) -> bool:
        return False

    async def json(self):
        return self.payload


def _install_session(monkeypatch: pytest.MonkeyPatch, resolver):
    sessions: list = []

    class Session:
        def __init__(self, *args, **kwargs) -> None:
            self.urls: list[str] = []
            sessions.append(self)

        async def __aenter__(self):
            return self

        async def __aexit__(self, *exc: object) -> bool:
            return False

        def get(self, url: str):
            self.urls.append(url)
            return resolver(url)

    monkeypatch.setattr(lyr.aiohttp, "ClientSession", Session)
    return sessions


def test_clean_title_and_artist() -> None:
    assert lyr.clean_music_title("In The End (Official Music Video) [4K Remastered]") == "In The End"
    assert lyr.clean_artist_name("Linkin Park feat. Jay-Z & Friends") == "Linkin Park"
    assert lyr.clean_music_title("") == ""
    assert lyr.clean_artist_name("") == ""


def test_caption_block_short_and_html_escaped() -> None:
    block, truncated = lyr.build_lyrics_caption_block(
        "First <b>line</b>\nSecond line", DummyRegistry(), max_len=200
    )
    assert truncated is False
    assert "<blockquote expandable>" in block
    assert "</blockquote>" in block
    assert "&lt;b&gt;line&lt;/b&gt;" in block
    assert "<b>line</b>" not in block


def test_caption_block_truncates_at_line_boundary() -> None:
    text = "\n".join(f"Line number {i} of the very long lyrics" for i in range(30))
    block, truncated = lyr.build_lyrics_caption_block(text, DummyRegistry(), max_len=200)
    assert truncated is True
    assert "… (متن کامل در پیام ریپلای)" in block
    assert "</blockquote>" in block
    assert len(block) < 350


def test_full_lyrics_message_escapes_user_text() -> None:
    text = lyr.build_full_lyrics_message(
        "Title <x>", "Artist & Co", "lyrics <script>", DummyRegistry()
    )
    assert "Title &lt;x&gt;" in text
    assert "Artist &amp; Co" in text
    assert "lyrics &lt;script&gt;" in text
    assert "<blockquote expandable>" in text


def test_empty_caption_block() -> None:
    assert lyr.build_lyrics_caption_block("   ", DummyRegistry()) == ("", False)


def test_embed_lyrics_to_mp3(tmp_path: Path) -> None:
    path = tmp_path / "song.mp3"
    path.write_bytes(b"ID3\x03\x00\x00\x00\x00\x00\x00" + b"\x00" * 200)
    text = "Hello darkness my old friend\nI've come to talk with you again"

    assert lyr.embed_lyrics_to_mp3(path, text) is True

    tags = ID3(path)
    uslt = tags.getall("USLT")
    assert len(uslt) == 1
    assert uslt[0].text == text


def test_embed_lyrics_rejects_missing_files_and_empty_text(tmp_path: Path) -> None:
    assert lyr.embed_lyrics_to_mp3(tmp_path / "missing.mp3", "text") is False

    path = tmp_path / "empty.mp3"
    path.write_bytes(b"ID3\x03\x00\x00\x00\x00\x00\x00")
    assert lyr.embed_lyrics_to_mp3(path, "") is False


@pytest.mark.asyncio
async def test_fetch_lyrics_uses_lrclib_search_fallback(monkeypatch) -> None:
    def resolver(url: str):
        if "/api/get" in url:
            return _Resp(404, {})
        if "/api/search" in url:
            return _Resp(200, [{"plainLyrics": ""}, {"plainLyrics": "  Search lyrics  "}])
        raise AssertionError(f"unexpected URL {url}")

    sessions = _install_session(monkeypatch, resolver)

    assert await lyr.fetch_lyrics("Song", "Artist", 200) == "Search lyrics"
    assert len(sessions) == 1
    assert len(sessions[0].urls) == 2
    assert "/api/get" in sessions[0].urls[0]
    assert "/api/search" in sessions[0].urls[1]


@pytest.mark.asyncio
async def test_fetch_lyrics_uses_lyrics_ovh_last_resort(monkeypatch) -> None:
    def resolver(url: str):
        if "/api/get" in url:
            return _Resp(404, {})
        if "/api/search" in url:
            return _Resp(200, [])
        if "api.lyrics.ovh" in url:
            return _Resp(200, {"lyrics": "  OVH lyrics  "})
        raise AssertionError(f"unexpected URL {url}")

    sessions = _install_session(monkeypatch, resolver)

    assert await lyr.fetch_lyrics("In The End (Official Video)", "Linkin Park feat. Jay-Z") == (
        "OVH lyrics"
    )
    urls = sessions[0].urls
    assert len(urls) == 3
    assert "api.lyrics.ovh/v1/" in urls[2]
    joined = unquote(" ".join(urls))
    assert "In The End" in joined
    assert "Linkin Park" in joined
    assert "Jay-Z" not in joined


@pytest.mark.asyncio
async def test_fetch_lyrics_returns_none_when_providers_fail_or_raise(monkeypatch) -> None:
    def resolver(url: str):
        if "/api/get" in url:
            return _Resp(500, {}, error=RuntimeError("boom"))
        if "/api/search" in url:
            return _Resp(500, {})
        return _Resp(500, {}, error=RuntimeError("boom"))

    sessions = _install_session(monkeypatch, resolver)

    assert await lyr.fetch_lyrics("Song", "Artist") is None
    assert len(sessions[0].urls) == 3


@pytest.mark.asyncio
async def test_fetch_lyrics_empty_title_skips_network(monkeypatch) -> None:
    def resolver(url: str):  # pragma: no cover - must not be called
        raise AssertionError("network must not be used")

    sessions = _install_session(monkeypatch, resolver)

    assert await lyr.fetch_lyrics("", "Artist") is None
    assert sessions == []
