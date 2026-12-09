from __future__ import annotations

import re
from urllib.parse import parse_qs, urlparse

YOUTUBE_HOSTS = {"youtube.com", "www.youtube.com", "m.youtube.com", "youtu.be", "www.youtu.be"}


def is_youtube_url(url: str) -> bool:
    try:
        host = urlparse(url).netloc.lower()
    except Exception:
        return False
    return host in YOUTUBE_HOSTS


def extract_youtube_id(url: str) -> str:
    if not is_youtube_url(url):
        raise ValueError("Not a valid YouTube URL")
    parsed = urlparse(url)
    host = parsed.netloc.lower()
    if host in {"youtu.be", "www.youtu.be"}:
        video_id = parsed.path.lstrip("/").split("/")[0]
        if video_id:
            return video_id
        raise ValueError("Could not extract YouTube video id")
    qs = parse_qs(parsed.query)
    if "v" in qs and qs["v"]:
        return qs["v"][0]
    match = re.search(r"/(embed|shorts)/([A-Za-z0-9_-]{6,})", parsed.path)
    if match:
        return match.group(2)
    raise ValueError("Could not extract YouTube video id")


def timestamp_link(youtube_url: str, start_sec: float) -> str:
    video_id = extract_youtube_id(youtube_url)
    seconds = int(max(0, round(start_sec)))
    return f"https://www.youtube.com/watch?v={video_id}&t={seconds}s"
