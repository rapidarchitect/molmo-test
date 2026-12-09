from pathlib import Path

from app import config
from app.media_cache import (
    lookup_cached_media,
    materialize_into_job,
    save_cached_media,
    upload_cache_key,
    youtube_cache_key,
)


def test_youtube_cache_key_stable():
    assert youtube_cache_key("https://www.youtube.com/watch?v=dQw4w9WgXcQ") == "yt_dQw4w9WgXcQ"
    assert youtube_cache_key("https://youtu.be/dQw4w9WgXcQ?t=9") == "yt_dQw4w9WgXcQ"


def test_upload_cache_key_hashes_bytes(tmp_path):
    a = tmp_path / "a.mp4"
    b = tmp_path / "b.mp4"
    a.write_bytes(b"same-bytes")
    b.write_bytes(b"same-bytes")
    c = tmp_path / "c.mp4"
    c.write_bytes(b"other")
    assert upload_cache_key(a) == upload_cache_key(b)
    assert upload_cache_key(a) != upload_cache_key(c)


def test_save_and_full_lookup(tmp_path, monkeypatch):
    monkeypatch.setattr(config.settings, "data_dir", tmp_path)
    monkeypatch.setattr(config.settings, "chunk_sec", 90.0)
    monkeypatch.setattr(config.settings, "chunk_overlap_sec", 8.0)
    monkeypatch.setattr(config.settings, "yt_max_height", 720)

    media = tmp_path / "media" / "jobA"
    media.mkdir(parents=True)
    source = media / "source.mp4"
    source.write_bytes(b"video")
    chunks_dir = media / "chunks"
    chunks_dir.mkdir()
    c0 = chunks_dir / "chunk_000.mp4"
    c1 = chunks_dir / "chunk_001.mp4"
    c0.write_bytes(b"c0")
    c1.write_bytes(b"c1")

    saved = save_cached_media(
        "yt_abc123XYZ01",
        kind="youtube",
        source_path=source,
        duration_sec=180.0,
        chunks=[(0.0, c0), (82.0, c1)],
        youtube_id="abc123XYZ01",
    )
    assert saved.hit == "full"

    hit = lookup_cached_media("yt_abc123XYZ01")
    assert hit is not None
    assert hit.hit == "full"
    assert hit.duration_sec == 180.0
    assert len(hit.chunks) == 2
    assert hit.chunks[0][0] == 0.0
    assert hit.chunks[1][0] == 82.0


def test_settings_change_returns_source_only(tmp_path, monkeypatch):
    monkeypatch.setattr(config.settings, "data_dir", tmp_path)
    monkeypatch.setattr(config.settings, "chunk_sec", 90.0)
    monkeypatch.setattr(config.settings, "chunk_overlap_sec", 8.0)
    monkeypatch.setattr(config.settings, "yt_max_height", 720)

    media = tmp_path / "media" / "jobB"
    media.mkdir(parents=True)
    source = media / "source.mp4"
    source.write_bytes(b"video")
    c0 = media / "chunks"
    c0.mkdir()
    chunk = c0 / "chunk_000.mp4"
    chunk.write_bytes(b"c0")
    save_cached_media(
        "yt_settings",
        kind="youtube",
        source_path=source,
        duration_sec=90.0,
        chunks=[(0.0, chunk)],
        youtube_id="settings",
    )

    monkeypatch.setattr(config.settings, "chunk_sec", 60.0)
    hit = lookup_cached_media("yt_settings")
    assert hit is not None
    assert hit.hit == "source"
    assert hit.chunks == []
    assert hit.source_path.exists()


def test_materialize_into_job(tmp_path, monkeypatch):
    monkeypatch.setattr(config.settings, "data_dir", tmp_path)
    monkeypatch.setattr(config.settings, "chunk_sec", 90.0)
    monkeypatch.setattr(config.settings, "chunk_overlap_sec", 8.0)

    media = tmp_path / "media" / "srcjob"
    media.mkdir(parents=True)
    source = media / "source.mp4"
    source.write_bytes(b"video")
    chunks = media / "chunks"
    chunks.mkdir()
    c0 = chunks / "chunk_000.mp4"
    c0.write_bytes(b"c0")
    saved = save_cached_media(
        "yt_mat",
        kind="youtube",
        source_path=source,
        duration_sec=40.0,
        chunks=[(0.0, c0)],
        youtube_id="mat",
    )
    hit = lookup_cached_media("yt_mat")
    assert hit and hit.hit == "full"
    job = materialize_into_job("jobZ", hit)
    assert job.source_path.exists()
    assert str(job.source_path).endswith("jobZ/source.mp4") or "jobZ" in str(job.source_path)
    assert len(job.chunks) == 1
    assert job.chunks[0][1].exists()
