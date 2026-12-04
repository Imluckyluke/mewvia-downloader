"""Offline tests for the per-download song/lyrics action buttons.

Everything Telegram, Shazam, Spotify and the filesystem-facing helpers are
replaced at the module boundary.  The tests only exercise the real dispatch,
ownership and caching logic in ``app.features.downloader.music_buttons``.
"""

from __future__ import annotations

import time
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock

import pytest
from aiogram.enums import ChatType
from aiogram.types import InlineKeyboardMarkup

from app.media.shazam import ShazamTrack

mb = pytest.importorskip("app.features.downloader.music_buttons")


class _FakeMedia:
    def __init__(self, file_id: str, file_size: int = 100) -> None:
        self.file_id = file_id
        self.file_size = file_size


class _FakeMessage:
    """Minimal Message stand-in accepted by the handler's isinstance guard."""

    def __init__(
        self,
        *,
        chat_id: int = 100,
        message_id: int = 10,
        audio: _FakeMedia | None = None,
        video: _FakeMedia | None = None,
    ) -> None:
        self.chat = SimpleNamespace(id=chat_id, type=ChatType.PRIVATE)
        self.message_id = message_id
        self.message_thread_id = None
        self.is_topic_message = False
        self.audio = audio
        self.video = video
        self.text = ""


def _context(**overrides: Any) -> dict[str, Any]:
    ctx: dict[str, Any] = {
        "kind": "audio",
        "chat_id": 100,
        "owner_id": 5,
        "title": "Song title",
        "artist": "Song artist",
        "lyrics": None,
        "expires": time.time() + 600,
    }
    ctx.update(overrides)
    return ctx


def _query(
    *,
    chat_id: int = 100,
    owner_id: int = 5,
    audio: _FakeMedia | None = None,
    video: _FakeMedia | None = None,
) -> SimpleNamespace:
    return SimpleNamespace(
        message=_FakeMessage(chat_id=chat_id, audio=audio, video=video),
        from_user=SimpleNamespace(id=owner_id),
        answer=AsyncMock(),
    )


def _settings(tmp_path) -> SimpleNamespace:
    return SimpleNamespace(
        tmp_dir=tmp_path / "tmp",
        download_limit=10_000,
        upload_limit=20_000,
        job_timeout=10,
    )


def _install_context_cache(
    monkeypatch: pytest.MonkeyPatch, initial: dict[str, dict[str, Any]]
) -> dict[str, dict[str, Any]]:
    store = {key: dict(value) for key, value in initial.items()}

    async def get_context(token: str) -> dict[str, Any] | None:
        value = store.get(token)
        return dict(value) if value is not None else None

    async def put_context(token: str, payload: dict[str, Any]) -> None:
        store[token] = dict(payload)

    monkeypatch.setattr(mb, "get_download_context", get_context)
    monkeypatch.setattr(mb, "store_download_context", put_context)
    return store


def _install_handler_doubles(
    monkeypatch: pytest.MonkeyPatch,
    *,
    recognize: AsyncMock | None = None,
    fetch_lyrics: AsyncMock | None = None,
    download_spotify_track: AsyncMock | None = None,
) -> dict[str, AsyncMock]:
    calls: dict[str, AsyncMock] = {}
    calls["recognize"] = recognize or AsyncMock(return_value=None)
    calls["fetch_lyrics"] = fetch_lyrics or AsyncMock(return_value=None)
    calls["download_spotify_track"] = download_spotify_track or AsyncMock()
    calls["check_daily_quota"] = AsyncMock(return_value=True)

    # The handler guards on ``isinstance(query.message, Message)``.  Using the
    # lightweight message stand-in keeps this test independent of aiogram's
    # strict Message model.
    monkeypatch.setattr(mb, "Message", _FakeMessage)
    monkeypatch.setattr(mb, "_recognize", calls["recognize"])
    monkeypatch.setattr(mb, "fetch_lyrics", calls["fetch_lyrics"])
    monkeypatch.setattr(mb, "download_spotify_track", calls["download_spotify_track"])
    monkeypatch.setattr(mb, "check_daily_quota", calls["check_daily_quota"])

    async def run_immediately(settings, fn, stage=None):
        return await fn()

    monkeypatch.setattr(mb, "run_media_job", run_immediately)

    class _Repo:
        def __init__(self, session) -> None:
            self.session = session

        async def log_conversion(self, **kwargs):
            calls["logged"] = kwargs

    monkeypatch.setattr(mb, "ConversionRepo", _Repo)

    async def commit() -> None:
        return None

    return calls


async def _invoke(
    *,
    query: SimpleNamespace,
    action: str,
    token: str = "tok12345",
    bot: AsyncMock,
    session: AsyncMock,
    settings: SimpleNamespace,
) -> None:
    await mb.handle_music_action(
        query,
        mb.MusicFileCB(action=action, token=token),
        bot=bot,
        session=session,
        settings=settings,
    )


@pytest.mark.asyncio
async def test_music_keyboard_builds_song_and_lyrics_buttons_and_stores_context(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    store = _install_context_cache(monkeypatch, {})

    kb = await mb.music_keyboard(
        100,
        5,
        "audio",
        title="Title",
        artist="Artist",
        lyrics="Line one",
        label="!",
    )

    assert isinstance(kb, InlineKeyboardMarkup)
    buttons = [button for row in kb.inline_keyboard for button in row]
    assert len(buttons) == 2
    song = mb.MusicFileCB.unpack(buttons[0].callback_data)
    lyrics = mb.MusicFileCB.unpack(buttons[1].callback_data)
    assert (song.action, lyrics.action) == ("song", "lyrics")
    assert song.token == lyrics.token
    assert song.token in store

    payload = store[song.token]
    assert payload["kind"] == "audio"
    assert payload["chat_id"] == 100
    assert payload["owner_id"] == 5
    assert payload["title"] == "Title"
    assert payload["artist"] == "Artist"
    assert payload["lyrics"] == "Line one"


@pytest.mark.asyncio
async def test_music_keyboard_video_context_keeps_source_file_for_callback(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    store = _install_context_cache(monkeypatch, {})
    source = _FakeMessage(chat_id=77, message_id=41, video=_FakeMedia("video-file", 900))

    kb = await mb.music_keyboard(77, 9, "video", title="Video", source_message=source)

    token = mb.MusicFileCB.unpack(kb.inline_keyboard[0][0].callback_data).token
    assert store[token]["file_id"] == "video-file"
    assert store[token]["file_size"] == 900
    assert store[token]["reply_to"] == 41


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "ctx",
    [
        None,
        _context(expires=time.time() - 1),
        _context(chat_id=999),
        _context(owner_id=999),
    ],
    ids=["missing", "expired", "foreign-chat", "foreign-owner"],
)
async def test_handler_rejects_missing_expired_or_foreign_context_without_work(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path,
    ctx: dict[str, Any] | None,
) -> None:
    _install_context_cache(monkeypatch, {"tok12345": ctx} if ctx else {})
    calls = _install_handler_doubles(monkeypatch)
    bot = AsyncMock()
    session = AsyncMock()

    query = _query(audio=_FakeMedia("audio-file"))
    await _invoke(
        query=query,
        action="song",
        bot=bot,
        session=session,
        settings=_settings(tmp_path),
    )

    query.answer.assert_awaited_once()
    assert query.answer.await_args.kwargs.get("show_alert") is True
    bot.send_audio.assert_not_awaited()
    bot.send_message.assert_not_awaited()
    bot.download.assert_not_awaited()
    calls["recognize"].assert_not_awaited()
    calls["download_spotify_track"].assert_not_awaited()
    calls["check_daily_quota"].assert_not_awaited()


@pytest.mark.asyncio
async def test_audio_song_reuses_telegram_file_id_without_downloading(
    monkeypatch: pytest.MonkeyPatch, tmp_path
) -> None:
    _install_context_cache(monkeypatch, {"tok12345": _context(kind="audio")})
    calls = _install_handler_doubles(monkeypatch)
    bot = AsyncMock()
    session = AsyncMock()
    query = _query(audio=_FakeMedia("telegram-audio-id", 1234))

    await _invoke(
        query=query,
        action="song",
        bot=bot,
        session=session,
        settings=_settings(tmp_path),
    )

    bot.send_audio.assert_awaited_once()
    assert bot.send_audio.await_args.kwargs["audio"] == "telegram-audio-id"
    assert "reply_parameters" in bot.send_audio.await_args.kwargs
    bot.send_message.assert_not_awaited()
    calls["recognize"].assert_not_awaited()
    calls["fetch_lyrics"].assert_not_awaited()
    calls["download_spotify_track"].assert_not_awaited()
    calls["check_daily_quota"].assert_not_awaited()


@pytest.mark.asyncio
async def test_audio_lyrics_uses_cached_lyrics_without_network_or_shazam(
    monkeypatch: pytest.MonkeyPatch, tmp_path
) -> None:
    _install_context_cache(
        monkeypatch,
        {"tok12345": _context(kind="audio", lyrics="Cached lyrics line")},
    )
    calls = _install_handler_doubles(monkeypatch)
    bot = AsyncMock()
    session = AsyncMock()

    await _invoke(
        query=_query(audio=_FakeMedia("audio-file")),
        action="lyrics",
        bot=bot,
        session=session,
        settings=_settings(tmp_path),
    )

    bot.send_message.assert_awaited_once()
    assert "Cached lyrics line" in bot.send_message.await_args.kwargs["text"]
    bot.send_audio.assert_not_awaited()
    calls["fetch_lyrics"].assert_not_awaited()
    calls["recognize"].assert_not_awaited()


@pytest.mark.asyncio
async def test_audio_lyrics_fetches_with_metadata_and_caches_result(
    monkeypatch: pytest.MonkeyPatch, tmp_path
) -> None:
    store = _install_context_cache(
        monkeypatch,
        {
            "tok12345": _context(
                kind="audio", title="Known title", artist="Known artist", lyrics=None
            )
        },
    )
    calls = _install_handler_doubles(
        monkeypatch, fetch_lyrics=AsyncMock(return_value="Fetched lyrics line")
    )
    bot = AsyncMock()
    session = AsyncMock()

    await _invoke(
        query=_query(audio=_FakeMedia("audio-file")),
        action="lyrics",
        bot=bot,
        session=session,
        settings=_settings(tmp_path),
    )

    calls["fetch_lyrics"].assert_awaited_once()
    assert calls["fetch_lyrics"].await_args.args[:2] == ("Known title", "Known artist")
    calls["recognize"].assert_not_awaited()
    bot.send_message.assert_awaited_once()
    assert "Fetched lyrics line" in bot.send_message.await_args.kwargs["text"]
    assert store["tok12345"]["lyrics"] == "Fetched lyrics line"


@pytest.mark.asyncio
async def test_video_identifies_once_then_song_and_lyrics_reuse_cached_track(
    monkeypatch: pytest.MonkeyPatch, tmp_path
) -> None:
    store = _install_context_cache(
        monkeypatch,
        {
            "tok12345": _context(
                kind="video",
                title="Original video title",
                artist="Uploader",
                file_id="video-file-id",
                file_size=5000,
                reply_to=41,
            )
        },
    )
    track = ShazamTrack(
        title="Identified song",
        artist="Identified artist",
        cover_url="https://example.com/cover.jpg",
    )
    calls = _install_handler_doubles(
        monkeypatch,
        recognize=AsyncMock(return_value=track),
        fetch_lyrics=AsyncMock(return_value="Identified lyrics"),
    )
    song_file = tmp_path / "identified.mp3"
    song_file.write_bytes(b"mp3")
    calls["download_spotify_track"].return_value = song_file
    bot = AsyncMock()
    session = AsyncMock()
    settings = _settings(tmp_path)

    await _invoke(
        query=_query(video=_FakeMedia("video-file-id", 5000)),
        action="song",
        bot=bot,
        session=session,
        settings=settings,
    )

    calls["recognize"].assert_awaited_once()
    calls["download_spotify_track"].assert_awaited_once()
    assert calls["download_spotify_track"].await_args.args[:2] == (
        "Identified song",
        "Identified artist",
    )
    bot.send_audio.assert_awaited_once()
    bot.send_audio.await_args.kwargs["title"] == "Identified song"
    assert store["tok12345"]["track"]["title"] == "Identified song"

    await _invoke(
        query=_query(video=_FakeMedia("video-file-id", 5000)),
        action="lyrics",
        bot=bot,
        session=session,
        settings=settings,
    )

    calls["recognize"].assert_awaited_once()  # still only the first click
    calls["fetch_lyrics"].assert_awaited_once()
    assert calls["fetch_lyrics"].await_args.args[:2] == (
        "Identified song",
        "Identified artist",
    )
    assert bot.send_message.await_count == 2
    assert "▰▰" in bot.send_message.await_args_list[0].kwargs["text"]
    assert "Identified lyrics" in bot.send_message.await_args.kwargs["text"]
    assert store["tok12345"]["lyrics"] == "Identified lyrics"


@pytest.mark.asyncio
async def test_video_lyrics_first_identifies_then_song_does_not_identify_again(
    monkeypatch: pytest.MonkeyPatch, tmp_path
) -> None:
    _install_context_cache(
        monkeypatch,
        {
            "tok12345": _context(
                kind="video",
                file_id="video-file-id",
                file_size=5000,
                reply_to=41,
            )
        },
    )
    track = ShazamTrack(title="Shazam title", artist="Shazam artist")
    calls = _install_handler_doubles(
        monkeypatch,
        recognize=AsyncMock(return_value=track),
        fetch_lyrics=AsyncMock(return_value="Lyrics from Shazam"),
    )
    song_file = tmp_path / "song.mp3"
    song_file.write_bytes(b"mp3")
    calls["download_spotify_track"].return_value = song_file
    bot = AsyncMock()
    session = AsyncMock()
    settings = _settings(tmp_path)

    await _invoke(
        query=_query(video=_FakeMedia("video-file-id", 5000)),
        action="lyrics",
        bot=bot,
        session=session,
        settings=settings,
    )
    await _invoke(
        query=_query(video=_FakeMedia("video-file-id", 5000)),
        action="song",
        bot=bot,
        session=session,
        settings=settings,
    )

    calls["recognize"].assert_awaited_once()
    calls["fetch_lyrics"].assert_awaited_once_with("Shazam title", "Shazam artist")
    calls["download_spotify_track"].assert_awaited_once()
    assert calls["download_spotify_track"].await_args.args[:2] == (
        "Shazam title",
        "Shazam artist",
    )
    assert bot.send_message.await_count == 2
    assert "Lyrics from Shazam" in bot.send_message.await_args_list[0].kwargs["text"]
    assert "▰▰" in bot.send_message.await_args_list[1].kwargs["text"]
    bot.send_audio.assert_awaited_once()


@pytest.mark.asyncio
async def test_video_song_when_identification_fails_sends_notice_and_downloads_nothing(
    monkeypatch: pytest.MonkeyPatch, tmp_path
) -> None:
    _install_context_cache(
        monkeypatch,
        {"tok12345": _context(kind="video", file_id="video-file-id", file_size=5000)},
    )
    calls = _install_handler_doubles(monkeypatch, recognize=AsyncMock(return_value=None))
    bot = AsyncMock()
    session = AsyncMock()

    await _invoke(
        query=_query(video=_FakeMedia("video-file-id", 5000)),
        action="song",
        bot=bot,
        session=session,
        settings=_settings(tmp_path),
    )

    calls["recognize"].assert_awaited_once()
    calls["download_spotify_track"].assert_not_awaited()
    bot.send_audio.assert_not_awaited()
    bot.send_message.assert_awaited_once()


@pytest.mark.asyncio
async def test_busy_token_does_not_start_parallel_work(
    monkeypatch: pytest.MonkeyPatch, tmp_path
) -> None:
    _install_context_cache(monkeypatch, {"tok12345": _context(kind="audio")})
    calls = _install_handler_doubles(monkeypatch)
    bot = AsyncMock()
    session = AsyncMock()
    query = _query(audio=_FakeMedia("audio-file"))

    mb._BUSY.add("tok12345")
    try:
        await _invoke(
            query=query,
            action="song",
            bot=bot,
            session=session,
            settings=_settings(tmp_path),
        )
    finally:
        mb._BUSY.discard("tok12345")

    bot.send_audio.assert_not_awaited()
    bot.send_message.assert_not_awaited()
    calls["recognize"].assert_not_awaited()
    query.answer.assert_awaited_once()
