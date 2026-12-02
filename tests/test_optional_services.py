"""Optional cookie and Shazam helpers, skipped when a module is not shipped."""

from __future__ import annotations

import pytest

SAMPLE_NETSCAPE = """# Netscape HTTP Cookie File
.instagram.com\tTRUE\t/\tTRUE\t1999999999\tsessionid\ttest_session_id_12345
.instagram.com\tTRUE\t/\tTRUE\t1999999999\tds_user_id\t987654321
.instagram.com\tTRUE\t/\tTRUE\t1999999999\tcsrftoken\tcsrf_token_abc
"""

SAMPLE_RAW = "sessionid=test_raw_session_67890; ds_user_id=11223344; csrftoken=csrf_test"


def test_cookie_parser_normalizes_netscape_and_key_value() -> None:
    cookie_checker = pytest.importorskip("app.media.cookie_checker")

    netscape_text, cookies = cookie_checker.parse_and_normalize_cookies(SAMPLE_NETSCAPE)
    assert cookies["sessionid"] == "test_session_id_12345"
    assert cookies["ds_user_id"] == "987654321"
    assert cookies["csrftoken"] == "csrf_token_abc"
    assert netscape_text.startswith("# Netscape HTTP Cookie File")

    netscape_text, cookies = cookie_checker.parse_and_normalize_cookies(SAMPLE_RAW)
    assert cookies["sessionid"] == "test_raw_session_67890"
    assert cookies["ds_user_id"] == "11223344"
    assert (
        ".instagram.com\tTRUE\t/\tTRUE\t1999999999\tsessionid\ttest_raw_session_67890"
        in netscape_text
    )


def test_cookie_parser_ignores_comments_and_blank_lines() -> None:
    cookie_checker = pytest.importorskip("app.media.cookie_checker")
    _, cookies = cookie_checker.parse_and_normalize_cookies(
        "# a comment\n\nfoo=bar\n# another\n"
    )
    assert cookies == {"foo": "bar"}


def test_cookie_health_check_without_sessionid_is_offline() -> None:
    cookie_checker = pytest.importorskip("app.media.cookie_checker")
    valid, account_id, error = cookie_checker.check_instagram_cookie_health_sync(
        {"ds_user_id": "1"}
    )
    assert valid is False
    assert account_id is None
    assert "sessionid" in error


def test_shazam_track_roundtrip() -> None:
    shazam = pytest.importorskip("app.media.shazam")
    track = shazam.ShazamTrack(
        title="Numb",
        artist="Linkin Park",
        album="Meteora",
        genres=("Alternative", "Rock"),
        release_year="2003",
        cover_url="https://example.com/cover.jpg",
        shazam_url="https://shazam.com/track/123",
        apple_music_url="https://music.apple.com/track/123",
    )

    payload = track.to_dict()
    assert payload["genres"] == ["Alternative", "Rock"]
    assert shazam.ShazamTrack.from_dict(payload) == track


@pytest.mark.asyncio
async def test_shazam_session_falls_back_to_memory(monkeypatch) -> None:
    shazam = pytest.importorskip("app.media.shazam")

    def _no_redis():
        raise RuntimeError("redis unavailable in offline tests")

    monkeypatch.setattr(shazam, "get_redis", _no_redis, raising=False)
    sid = shazam.create_shazam_session_id()
    track = shazam.ShazamTrack(title="Yellow", artist="Coldplay", album="Parachutes")

    await shazam.store_shazam_session(sid, track)
    assert await shazam.get_shazam_session(sid) == track
    assert await shazam.get_shazam_session("missing") is None
