import pytest
from yt_dlp import YoutubeDL

from app.core.errors import ConversionError
from app.media.downloader import _select_video_to_fit


def _video(height, size):
    return dict(format_id=str(height), height=height, ext="mp4", protocol="https",
                vcodec="avc1", acodec="none", filesize=size)


def _choose(formats, limit):
    ctx = {"formats": formats, "has_merged_format": False, "incomplete_formats": False}
    with YoutubeDL({"quiet": True}) as ydl:
        return next(_select_video_to_fit(ydl, ctx, limit))


def test_fit_counts_audio_and_drops_to_highest_usable_resolution():
    audio = dict(format_id="a", ext="m4a", protocol="https", vcodec="none", acodec="aac", filesize=20)
    chosen = _choose([audio, _video(360, 25), _video(720, 60), _video(1080, 90)], 100)
    assert chosen["format_id"] == "720+a"


def test_fit_unknown_size_uses_only_low_quality_fallback():
    audio = dict(format_id="a", ext="m4a", protocol="https", vcodec="none", acodec="aac", filesize=20)
    assert _choose([audio, _video(360, None), _video(1080, None)], 100)["format_id"] == "360+a"
    with pytest.raises(ConversionError):
        _choose([audio, _video(360, 95)], 100)
