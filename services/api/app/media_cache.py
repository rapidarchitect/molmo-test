from __future__ import annotations

import hashlib
import json
import logging
import os
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from app.config import settings
from app.youtube import extract_youtube_id

logger = logging.getLogger(__name__)

CacheKind = Literal["youtube", "upload"]


@dataclass
class CachedMedia:
    key: str
    source_path: Path
    duration_sec: float
    chunks: list[tuple[float, Path]]
    hit: Literal["full", "source", "miss"]


def cache_root() -> Path:
    path = settings.media_dir / "cache"
    path.mkdir(parents=True, exist_ok=True)
    return path


def youtube_cache_key(url: str) -> str:
    video_id = extract_youtube_id(url)
    return f"yt_{video_id}"


def upload_cache_key(file_path: Path) -> str:
    digest = _sha256_file(file_path)
    return f"upload_{digest[:20]}"


def cache_dir_for(key: str) -> Path:
    safe = "".join(c for c in key if c.isalnum() or c in {"_", "-"})
    return cache_root() / safe


def promote_youtube_from_prior_jobs(youtube_id: str) -> CachedMedia | None:
    """If an older job already downloaded this video, seed the shared cache from it."""
    key = f"yt_{youtube_id}"
    existing = lookup_cached_media(key)
    if existing is not None:
        return existing

    jobs_dir = settings.jobs_dir
    if not jobs_dir.exists():
        return None

    best_source: Path | None = None
    best_chunks: list[tuple[float, Path]] = []
    best_duration = 0.0

    for path in sorted(jobs_dir.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if data.get("youtubeId") != youtube_id:
            continue
        video_path = data.get("videoPath")
        duration = float(data.get("durationSec") or 0)
        if not video_path or duration <= 0:
            continue
        source = Path(video_path)
        if not source.exists() or source.stat().st_size <= 0:
            # Common layout: data/media/<job_id>/source.mp4
            alt = settings.media_dir / data.get("id", "") / "source.mp4"
            if alt.exists():
                source = alt
            else:
                continue
        chunk_dir = source.parent / "chunks"
        chunks: list[tuple[float, Path]] = []
        if chunk_dir.is_dir():
            for index, chunk_path in enumerate(sorted(chunk_dir.glob("chunk_*.mp4"))):
                # Starts unknown from filesystem alone — use plan_chunks if duration known.
                chunks.append((float(index), chunk_path))
        # Prefer a job that has both source and chunks; recompute starts properly below.
        if best_source is None or (chunks and not best_chunks):
            best_source = source
            best_duration = duration
            best_chunks = chunks
        if best_source is not None and best_chunks:
            break

    if best_source is None:
        return None

    from app.chunks import plan_chunks

    planned = plan_chunks(
        duration_sec=best_duration,
        chunk_sec=settings.chunk_sec,
        overlap_sec=settings.chunk_overlap_sec,
    )
    resolved_chunks: list[tuple[float, Path]] = []
    if best_chunks and len(best_chunks) == len(planned):
        for (start, _), (_, path) in zip(planned, best_chunks, strict=True):
            resolved_chunks.append((float(start), path))

    logger.info(
        "Promoting prior job media for %s (chunks=%s)",
        key,
        len(resolved_chunks),
    )
    return save_cached_media(
        key,
        kind="youtube",
        source_path=best_source,
        duration_sec=best_duration,
        chunks=resolved_chunks,
        youtube_id=youtube_id,
    )


def lookup_cached_media(key: str) -> CachedMedia | None:
    """Return cached source (+ chunks when settings still match)."""
    root = cache_dir_for(key)
    manifest_path = root / "manifest.json"
    if not manifest_path.exists():
        return None
    try:
        data = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None

    source_name = data.get("source") or "source.mp4"
    source_path = root / source_name
    if not source_path.exists() or source_path.stat().st_size <= 0:
        return None

    duration = float(data.get("duration_sec") or 0)
    if duration <= 0:
        return None

    if not _settings_match(data):
        logger.info("Cache %s source hit; chunks stale (settings changed)", key)
        return CachedMedia(
            key=key,
            source_path=source_path,
            duration_sec=duration,
            chunks=[],
            hit="source",
        )

    chunk_rows = data.get("chunks") or []
    chunks: list[tuple[float, Path]] = []
    for row in chunk_rows:
        rel = row.get("path")
        start = row.get("start")
        if rel is None or start is None:
            return CachedMedia(key=key, source_path=source_path, duration_sec=duration, chunks=[], hit="source")
        path = root / rel
        if not path.exists() or path.stat().st_size <= 0:
            return CachedMedia(key=key, source_path=source_path, duration_sec=duration, chunks=[], hit="source")
        chunks.append((float(start), path))

    if not chunks:
        return CachedMedia(key=key, source_path=source_path, duration_sec=duration, chunks=[], hit="source")

    logger.info("Cache FULL hit for %s (%s chunks)", key, len(chunks))
    return CachedMedia(
        key=key,
        source_path=source_path,
        duration_sec=duration,
        chunks=chunks,
        hit="full",
    )


def save_cached_media(
    key: str,
    *,
    kind: CacheKind,
    source_path: Path,
    duration_sec: float,
    chunks: list[tuple[float, Path]],
    youtube_id: str | None = None,
) -> CachedMedia:
    """Persist source + chunks under the shared cache for later jobs."""
    root = cache_dir_for(key)
    root.mkdir(parents=True, exist_ok=True)
    chunk_dir = root / "chunks"
    chunk_dir.mkdir(exist_ok=True)

    dest_source = root / f"source{source_path.suffix or '.mp4'}"
    _link_or_copy(source_path, dest_source)

    chunk_manifest: list[dict[str, Any]] = []
    cached_chunks: list[tuple[float, Path]] = []
    for index, (start, path) in enumerate(chunks):
        dest = chunk_dir / f"chunk_{index:03d}{path.suffix or '.mp4'}"
        _link_or_copy(path, dest)
        chunk_manifest.append({"start": float(start), "path": str(dest.relative_to(root))})
        cached_chunks.append((float(start), dest))

    manifest = {
        "key": key,
        "kind": kind,
        "youtube_id": youtube_id,
        "source": dest_source.name,
        "duration_sec": float(duration_sec),
        "chunk_sec": float(settings.chunk_sec),
        "chunk_overlap_sec": float(settings.chunk_overlap_sec),
        "yt_max_height": int(settings.yt_max_height),
        "chunks": chunk_manifest,
    }
    (root / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    logger.info("Saved media cache %s (%s chunks)", key, len(cached_chunks))
    return CachedMedia(
        key=key,
        source_path=dest_source,
        duration_sec=float(duration_sec),
        chunks=cached_chunks,
        hit="full",
    )


def materialize_into_job(job_id: str, cached: CachedMedia) -> CachedMedia:
    """Hardlink/copy cached files into the job media folder for a stable layout."""
    from app.media import ensure_job_media_dir

    media_dir = ensure_job_media_dir(job_id)
    dest_source = media_dir / cached.source_path.name
    _link_or_copy(cached.source_path, dest_source)

    job_chunks: list[tuple[float, Path]] = []
    if cached.chunks:
        chunk_dir = media_dir / "chunks"
        chunk_dir.mkdir(exist_ok=True)
        for index, (start, path) in enumerate(cached.chunks):
            dest = chunk_dir / f"chunk_{index:03d}{path.suffix or '.mp4'}"
            _link_or_copy(path, dest)
            job_chunks.append((start, dest))

    return CachedMedia(
        key=cached.key,
        source_path=dest_source,
        duration_sec=cached.duration_sec,
        chunks=job_chunks,
        hit=cached.hit,
    )


def cache_enabled() -> bool:
    return os.getenv("MEDIA_CACHE", "1").lower() not in {"0", "false", "no", "off"}


def _settings_match(manifest: dict[str, Any]) -> bool:
    try:
        chunk_sec = float(manifest.get("chunk_sec"))
        overlap = float(manifest.get("chunk_overlap_sec"))
        height = int(manifest.get("yt_max_height", settings.yt_max_height))
    except (TypeError, ValueError):
        return False
    return (
        abs(chunk_sec - float(settings.chunk_sec)) < 1e-6
        and abs(overlap - float(settings.chunk_overlap_sec)) < 1e-6
        and height == int(settings.yt_max_height)
    )


def _link_or_copy(src: Path, dest: Path) -> None:
    if dest.resolve() == src.resolve():
        return
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists():
        if dest.stat().st_size == src.stat().st_size:
            return
        dest.unlink()
    try:
        os.link(src, dest)
        return
    except OSError:
        pass
    try:
        dest.symlink_to(src.resolve())
        return
    except OSError:
        pass
    shutil.copy2(src, dest)


def _sha256_file(path: Path, chunk_size: int = 1024 * 1024) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        while True:
            block = fh.read(chunk_size)
            if not block:
                break
            h.update(block)
    return h.hexdigest()
