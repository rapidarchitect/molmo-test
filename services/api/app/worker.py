from __future__ import annotations

import logging
import os
import subprocess
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from app.config import settings
from app.media import (
    MediaError,
    download_youtube,
    ensure_job_media_dir,
    probe_duration,
    save_upload,
    slice_video,
)
from app.media_cache import (
    cache_enabled,
    lookup_cached_media,
    materialize_into_job,
    promote_youtube_from_prior_jobs,
    save_cached_media,
    upload_cache_key,
    youtube_cache_key,
)
from app.merge import merge_highlights
from app.models import Highlight, JobStatus
from app.molmo import FakeMolmoClient, MolmoClient, OpenAIMolmoClient
from app.store import JobStore, store
from app.youtube import extract_youtube_id

logger = logging.getLogger(__name__)


def build_default_client() -> MolmoClient:
    if os.getenv("MOLMO_FAKE", "").lower() in {"1", "true", "yes"}:
        return FakeMolmoClient()
    backend = (os.getenv("MOLMO_BACKEND") or settings.molmo_backend).lower()
    if backend == "fake":
        return FakeMolmoClient()
    if backend == "mlx":
        from app.mlx_client import MlxMolmoClient

        return MlxMolmoClient()
    if backend == "vllm":
        return OpenAIMolmoClient()
    raise RuntimeError(f"Unknown MOLMO_BACKEND={backend!r} (expected mlx|vllm|fake)")


def _ensure_fake_video(job_id: str) -> Path:
    """Generate a short silent MP4 so UI/API smoke works without yt-dlp/GPU."""
    media_dir = ensure_job_media_dir(job_id)
    path = media_dir / "source.mp4"
    if path.exists() and path.stat().st_size > 0:
        return path
    cmd = [
        "ffmpeg",
        "-y",
        "-f",
        "lavfi",
        "-i",
        "color=c=black:s=640x360:d=12",
        "-f",
        "lavfi",
        "-i",
        "anullsrc=r=44100:cl=stereo",
        "-c:v",
        "libx264",
        "-t",
        "12",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        "-shortest",
        str(path),
    ]
    try:
        subprocess.check_call(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except (subprocess.CalledProcessError, FileNotFoundError) as exc:
        raise MediaError(f"Could not create fake video: {exc}") from exc
    return path


def _analyze_one(
    client: MolmoClient,
    chunk_path: Path,
    user_prompt: str,
    index: int,
    chunk_start: float,
) -> tuple[int, list[Highlight] | None, Exception | None]:
    last_error: Exception | None = None
    for _attempt in range(2):
        try:
            highlights = client.analyze_chunk(
                chunk_path,
                user_prompt,
                chunk_index=index,
                chunk_start=chunk_start,
            )
            return index, highlights, None
        except Exception as exc:  # noqa: BLE001
            last_error = exc
            logger.warning("Chunk %s attempt failed: %s", index, exc)
    return index, None, last_error


class AnalysisWorker:
    def __init__(self, job_store: JobStore | None = None, client: MolmoClient | None = None) -> None:
        self.store = job_store or store
        self.client = client or build_default_client()

    def start(self, job_id: str, upload_path: Path | None = None, upload_name: str | None = None) -> None:
        thread = threading.Thread(
            target=self._run,
            args=(job_id, upload_path, upload_name),
            daemon=True,
            name=f"job-{job_id}",
        )
        thread.start()

    def _run(self, job_id: str, upload_path: Path | None, upload_name: str | None) -> None:
        try:
            self.process(job_id, upload_path=upload_path, upload_name=upload_name)
        except Exception as exc:  # noqa: BLE001
            logger.exception("Job %s failed", job_id)
            self.store.patch(
                job_id,
                status=JobStatus.failed,
                percent=100,
                message="Failed",
                error=str(exc),
            )

    def process(
        self,
        job_id: str,
        upload_path: Path | None = None,
        upload_name: str | None = None,
    ) -> None:
        job = self.store.get(job_id)
        if job is None:
            raise KeyError(job_id)

        # Clients enhance the raw user prompt (natural timed lists + fallback pass).
        user_prompt = job.prompt

        (
            video_path,
            duration,
            chunk_files,
            cache_key,
            cache_kind,
            youtube_id,
            from_full_cache,
        ) = self._ingest(
            job_id=job_id,
            job=job,
            upload_path=upload_path,
            upload_name=upload_name,
        )

        chunk_total = len(chunk_files)
        self.store.patch(
            job_id,
            status=JobStatus.analyzing,
            percent=30,
            chunk_index=0,
            chunk_total=chunk_total,
            message=f"Analyzing 0/{chunk_total} chunks",
        )

        collected: list[Highlight] = []
        failed_chunks = 0
        done = 0
        workers = max(1, int(settings.analyze_workers))
        # MLX Metal inference is effectively serialized by the model lock; keep workers
        # for overlapping I/O/prep. Cap default pressure on memory.
        backend = (os.getenv("MOLMO_BACKEND") or settings.molmo_backend).lower()
        if backend == "mlx":
            workers = min(workers, 2)

        with ThreadPoolExecutor(max_workers=min(workers, max(chunk_total, 1))) as pool:
            futures = [
                pool.submit(
                    _analyze_one,
                    self.client,
                    chunk_path,
                    user_prompt,
                    index,
                    chunk_start,
                )
                for index, (chunk_start, chunk_path) in enumerate(chunk_files)
            ]
            for future in as_completed(futures):
                index, highlights, last_error = future.result()
                done += 1
                self.store.patch(
                    job_id,
                    chunk_index=done,
                    chunk_total=chunk_total,
                    percent=30 + (60 * (done / max(chunk_total, 1))),
                    message=f"Analyzing chunk {done}/{chunk_total}",
                )
                if highlights is None:
                    failed_chunks += 1
                    logger.error("Chunk %s failed after retry: %s", index, last_error)
                    continue
                collected.extend(highlights)

        if chunk_total and failed_chunks / chunk_total > 0.5:
            raise MediaError(
                f"Too many chunk failures ({failed_chunks}/{chunk_total}). Is the model server running?"
            )

        self.store.patch(
            job_id,
            status=JobStatus.merging,
            percent=92,
            message="Merging highlights",
        )
        merged = merge_highlights(collected)
        self.store.patch(
            job_id,
            status=JobStatus.complete,
            percent=100,
            message="Complete",
            highlights=[h.model_dump() for h in merged],
            partial=failed_chunks > 0,
            error=None,
        )

        # Persist media for the next run with the same video + chunk settings.
        if cache_enabled() and cache_key and cache_kind and chunk_files and not from_full_cache:
            try:
                save_cached_media(
                    cache_key,
                    kind=cache_kind,
                    source_path=video_path,
                    duration_sec=duration,
                    chunks=chunk_files,
                    youtube_id=youtube_id,
                )
            except OSError as exc:
                logger.warning("Could not write media cache %s: %s", cache_key, exc)

    def _ingest(
        self,
        *,
        job_id: str,
        job,
        upload_path: Path | None,
        upload_name: str | None,
    ):
        fake_mode = os.getenv("MOLMO_FAKE", "").lower() in {"1", "true", "yes"}
        cache_key: str | None = None
        cache_kind = None
        youtube_id = job.youtubeId
        chunk_files: list[tuple[float, Path]] = []

        if fake_mode:
            self.store.patch(
                job_id,
                status=JobStatus.downloading if job.source == "youtube" else JobStatus.uploading,
                percent=5,
                message="Preparing fake media (MOLMO_FAKE=1)",
            )
            video_path = _ensure_fake_video(job_id)
            if upload_path is not None:
                upload_path.unlink(missing_ok=True)
            duration = probe_duration(video_path)
            self.store.patch(job_id, videoPath=str(video_path), durationSec=duration, percent=20)
            self.store.patch(
                job_id,
                status=JobStatus.slicing,
                percent=25,
                message=f"Creating chunks ({settings.slice_workers} workers)",
            )
            chunk_files = slice_video(video_path, job_id, duration)
            return video_path, duration, chunk_files, None, None, youtube_id, False

        if job.source == "youtube":
            assert job.youtubeUrl
            cache_key = youtube_cache_key(job.youtubeUrl) if cache_enabled() else None
            youtube_id = youtube_id or extract_youtube_id(job.youtubeUrl)
            cache_kind = "youtube"
        else:
            if upload_path is None:
                raise MediaError("Upload path missing")
            cache_key = upload_cache_key(upload_path) if cache_enabled() else None
            cache_kind = "upload"

        cached = lookup_cached_media(cache_key) if cache_key else None
        if cached is None and cache_kind == "youtube" and youtube_id and cache_enabled():
            cached = promote_youtube_from_prior_jobs(youtube_id)
        if cached and cached.hit == "full":
            self.store.patch(
                job_id,
                status=JobStatus.slicing,
                percent=20,
                message=f"Using cached media ({cached.key})",
            )
            materialized = materialize_into_job(job_id, cached)
            if materialized.duration_sec > settings.max_duration_sec:
                raise MediaError(
                    f"Video is {materialized.duration_sec:.0f}s; "
                    f"max allowed is {settings.max_duration_sec:.0f}s"
                )
            if upload_path is not None:
                upload_path.unlink(missing_ok=True)
            self.store.patch(
                job_id,
                videoPath=str(materialized.source_path),
                durationSec=materialized.duration_sec,
                percent=28,
                message=f"Cache hit — skipped download + slice ({len(materialized.chunks)} chunks)",
            )
            return (
                materialized.source_path,
                materialized.duration_sec,
                materialized.chunks,
                cache_key,
                cache_kind,
                youtube_id,
                True,
            )

        if cached and cached.hit == "source":
            self.store.patch(
                job_id,
                status=JobStatus.downloading if job.source == "youtube" else JobStatus.uploading,
                percent=10,
                message=f"Reusing cached source ({cached.key})",
            )
            materialized = materialize_into_job(job_id, cached)
            video_path = materialized.source_path
            duration = materialized.duration_sec
            if upload_path is not None:
                upload_path.unlink(missing_ok=True)
        elif job.source == "youtube":
            self.store.patch(
                job_id,
                status=JobStatus.downloading,
                percent=5,
                message="Downloading YouTube video (concurrent fragments)",
            )
            video_path = download_youtube(job.youtubeUrl, job_id)
            duration = probe_duration(video_path)
        else:
            self.store.patch(
                job_id,
                status=JobStatus.uploading,
                percent=5,
                message="Saving uploaded video",
            )
            video_path = save_upload(upload_path, job_id, upload_name or "upload.mp4")
            if upload_path is not None:
                upload_path.unlink(missing_ok=True)
            duration = probe_duration(video_path)

        if duration > settings.max_duration_sec:
            raise MediaError(
                f"Video is {duration:.0f}s; max allowed is {settings.max_duration_sec:.0f}s"
            )

        self.store.patch(
            job_id,
            videoPath=str(video_path),
            durationSec=duration,
            percent=20,
            message="Slicing video",
        )
        self.store.patch(
            job_id,
            status=JobStatus.slicing,
            percent=25,
            message=f"Creating chunks ({settings.slice_workers} workers)",
        )
        chunk_files = slice_video(video_path, job_id, duration)
        return video_path, duration, chunk_files, cache_key, cache_kind, youtube_id, False


worker = AnalysisWorker()
