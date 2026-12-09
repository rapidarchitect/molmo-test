import pytest

from app.youtube import extract_youtube_id, is_youtube_url, timestamp_link


def test_is_youtube_url_accepts_watch_and_short():
    assert is_youtube_url("https://www.youtube.com/watch?v=dQw4w9WgXcQ")
    assert is_youtube_url("https://youtu.be/dQw4w9WgXcQ")
    assert not is_youtube_url("https://example.com/video.mp4")


def test_extract_youtube_id():
    assert extract_youtube_id("https://www.youtube.com/watch?v=dQw4w9WgXcQ") == "dQw4w9WgXcQ"
    assert extract_youtube_id("https://youtu.be/dQw4w9WgXcQ?t=12") == "dQw4w9WgXcQ"


def test_extract_youtube_id_raises_on_invalid():
    with pytest.raises(ValueError):
        extract_youtube_id("https://example.com/x")


def test_timestamp_link():
    url = "https://www.youtube.com/watch?v=dQw4w9WgXcQ"
    assert timestamp_link(url, 125) == "https://www.youtube.com/watch?v=dQw4w9WgXcQ&t=125s"
