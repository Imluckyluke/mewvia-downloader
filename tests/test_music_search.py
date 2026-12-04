"""Direct Spotify/SoundCloud search parsing and session storage (offline)."""

from __future__ import annotations

import json
import re
from unittest.mock import MagicMock

import pytest

from app.media import music_search as ms


def test_search_track_roundtrip() -> None:
    track = ms.SearchTrack(
        id="sp123",
        platform="spotify",
        title="Test Track",
        artist="Test Artist",
        duration_str="3:45",
        duration_seconds=225,
        url="https://open.spotify.com/track/sp123",
        thumbnail_url="https://example.com/cover.jpg",
        album="Test Album",
    )

    payload = track.to_dict()
    assert payload["title"] == "Test Track"
    assert payload["artist"] == "Test Artist"
    assert payload["duration_seconds"] == 225
    assert ms.SearchTrack.from_dict(payload) == track


def test_search_track_from_minimal_dict() -> None:
    track = ms.SearchTrack.from_dict(
        {
            "id": "sc_1",
            "platform": "soundcloud",
            "title": "T",
            "artist": "A",
            "duration_str": "—",
            "duration_seconds": "0",
            "url": "https://soundcloud.com/a/t",
        }
    )
    assert track.duration_seconds == 0
    assert track.thumbnail_url is None
    assert track.album is None


@pytest.mark.asyncio
async def test_search_session_falls_back_to_memory(monkeypatch) -> None:
    def _no_redis():
        raise RuntimeError("redis unavailable in offline tests")

    monkeypatch.setattr(ms, "get_redis", _no_redis, raising=False)
    sid = ms.create_search_session_id()
    payload = {
        "query": "Starboy",
        "platform": "spotify",
        "spotify_results": [
            {
                "id": "1",
                "platform": "spotify",
                "title": "A",
                "artist": "B",
                "duration_str": "1:00",
                "duration_seconds": 60,
                "url": "https://open.spotify.com/track/1",
            }
        ],
    }

    await ms.store_search_session(sid, payload)
    assert await ms.get_search_session(sid) == payload
    assert await ms.get_search_session("missing") is None
    assert re.fullmatch(r"[0-9a-f]{8}", sid)


def test_search_spotify_parses_graphql_payload(monkeypatch) -> None:
    fake_response = {
        "data": {
            "searchV2": {
                "tracksV2": {
                    "items": [
                        {
                            "item": {
                                "data": {
                                    "uri": "spotify:track:4cOdK2wGLETKBW3PvgPWqT",
                                    "name": "Never Gonna Give You Up",
                                    "artists": {
                                        "items": [{"profile": {"name": "Rick Astley"}}]
                                    },
                                    "albumOfTrack": {
                                        "name": "Whenever You Need Somebody",
                                        "coverArt": {
                                            "sources": [{"url": "https://example.com/cover.jpg"}]
                                        },
                                    },
                                    "duration": {"totalMilliseconds": 213000},
                                }
                            }
                        }
                    ]
                }
            }
        }
    }

    resp = MagicMock()
    resp.read.return_value = json.dumps(fake_response).encode()
    context = MagicMock()
    context.__enter__.return_value = resp
    monkeypatch.setattr(ms, "_get_spotify_token_sync", lambda: "fake-token")
    monkeypatch.setattr(ms.urllib.request, "urlopen", lambda *a, **k: context)

    results = ms.search_spotify_sync("Rick Astley", limit=1)

    assert len(results) == 1
    assert results[0].title == "Never Gonna Give You Up"
    assert results[0].artist == "Rick Astley"
    assert results[0].duration_seconds == 213
    assert results[0].album == "Whenever You Need Somebody"
    assert "open.spotify.com/track/4cOdK2wGLETKBW3PvgPWqT" in results[0].url


def test_search_spotify_returns_empty_on_http_failure(monkeypatch) -> None:
    monkeypatch.setattr(ms, "_get_spotify_token_sync", lambda: "fake-token")

    def _boom(*args, **kwargs):
        raise OSError("offline")

    monkeypatch.setattr(ms.urllib.request, "urlopen", _boom)
    assert ms.search_spotify_sync("anything") == []
    with pytest.raises(OSError, match="offline"):
        ms.search_spotify_sync("anything", strict=True)


def test_search_soundcloud_parses_entries(monkeypatch) -> None:
    fake_res = {
        "entries": [
            {
                "title": "SC Test Track",
                "uploader": "SC Artist",
                "duration": 180,
                "url": "https://soundcloud.com/artist/track",
                "thumbnail": "https://example.com/sc.jpg",
            },
            None,
        ]
    }

    ydl = MagicMock()
    ydl.extract_info.return_value = fake_res
    maker = MagicMock()
    maker.return_value.__enter__.return_value = ydl
    monkeypatch.setattr(ms, "_make_ydl", maker)

    results = ms.search_soundcloud_sync("Test Query", limit=1)

    assert len(results) == 1
    assert results[0].title == "SC Test Track"
    assert results[0].artist == "SC Artist"
    assert results[0].duration_seconds == 180
    assert results[0].platform == "soundcloud"
    assert results[0].album == "SoundCloud"


def test_search_soundcloud_returns_empty_on_extractor_error(monkeypatch) -> None:
    ydl = MagicMock()
    ydl.extract_info.side_effect = RuntimeError("offline")
    maker = MagicMock()
    maker.return_value.__enter__.return_value = ydl
    monkeypatch.setattr(ms, "_make_ydl", maker)

    assert ms.search_soundcloud_sync("anything") == []
    with pytest.raises(RuntimeError, match="offline"):
        ms.search_soundcloud_sync("anything", strict=True)


@pytest.mark.parametrize("query", ["", "   "])
def test_empty_queries_do_not_hit_network(monkeypatch, query: str) -> None:
    def _boom(*args, **kwargs):
        raise AssertionError("network/extractor must not be used for an empty query")

    monkeypatch.setattr(ms, "_get_spotify_token_sync", _boom)
    monkeypatch.setattr(ms, "_make_ydl", _boom)

    assert ms.search_spotify_sync(query) == []
    assert ms.search_soundcloud_sync(query) == []
