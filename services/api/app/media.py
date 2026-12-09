from __future__ import annotations

import shutil
import subprocess
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from app.chunks import plan_chunks
from app.config import settings


class MediaError(RuntimeError):
    pass


def ensure_job_media_dir(job_id: str) -> Path:
    path = settings.media_dir / job_id
    path.mkdir(parents=True, exist_ok=True)
    return path


def probe_duration(video_path: Path) -> float:
    cmd = [
        "ffprobe",
        "-v",
        "error",
        "-show_entries",
        "format=duration",
        "-of",
        "default=noprint_wrappers=1:nokey=1",
        str(video_path),
    ]
    try:
        out = subprocess.check_output(cmd, text=True).strip()
        return float(out)
    except (subprocess.CalledProcessError, ValueError) as exc:
        raise MediaError(f"Could not probe video duration: {exc}") from exc


def download_youtube(url: str, job_id: str) -> Path:
    """Download with concurrent fragment fetching and capped resolution for speed."""
    media_dir = ensure_job_media_dir(job_id)
    output = media_dir / "source.%(ext)s"
    height = max(360, int(settings.yt_max_height))
    fragments = max(1, int(settings.yt_concurrent_fragments))
    # Prefer <=height progressive/adaptive mp4; fall back broadly if needed.
    format_selector = (
        f"bv*[height<={height}][ext=mp4]+ba[ext=m4a]/"
        f"bv*[height<={height}]+ba/"
        f"b[height<={height}][ext=mp4]/"
        f"b[height<={height}]/"
        "bv*+ba/b"
    )
    cmd = [
        "yt-dlp",
        "-f",
        format_selector,
        "--merge-output-format",
        "mp4",
        "-N",
        str(fragments),
        "--concurrent-fragments",
        str(fragments),
        "--no-playlist",
        "--no-part",
        "-o",
        str(output),
        url,
    ]
    try:
        subprocess.check_call(cmd)
    except FileNotFoundError as exc:
        raise MediaError("yt-dlp is not installed") from exc
    except subprocess.CalledProcessError as exc:
        raise MediaError(f"Failed to download YouTube video: {exc}") from exc

    matches = list(media_dir.glob("source.*"))
    if not matches:
        raise MediaError("Download completed but no media file was found")
    mp4 = [p for p in matches if p.suffix.lower() == ".mp4"]
    return mp4[0] if mp4 else matches[0]


def save_upload(upload_path: Path, job_id: str, filename: str) -> Path:
    media_dir = ensure_job_media_dir(job_id)
    suffix = Path(filename).suffix or ".mp4"
    dest = media_dir / f"source{suffix}"
    shutil.copyfile(upload_path, dest)
    return dest


def _slice_one(
    video_path: Path,
    out: Path,
    start: float,
    end: float,
    index: int,
) -> tuple[float, Path]:
    length = max(end - start, 0.1)
    cmd = [
        "ffmpeg",
        "-y",
        "-ss",
        str(start),
        "-i",
        str(video_path),
        "-t",
        str(length),
        "-c",
        "copy",
        "-avoid_negative_ts",
        "make_zero",
        str(out),
    ]
    try:
        subprocess.check_call(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except subprocess.CalledProcessError:
        cmd = [
            "ffmpeg",
            "-y",
            "-ss",
            str(start),
            "-i",
            str(video_path),
            "-t",
            str(length),
            "-c:v",
            "libx264",
            "-c:a",
            "aac",
            "-preset",
            "veryfast",
            str(out),
        ]
        try:
            subprocess.check_call(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except subprocess.CalledProcessError as exc:
            raise MediaError(f"Failed to slice chunk {index}: {exc}") from exc
    return start, out


def slice_video(video_path: Path, job_id: str, duration_sec: float) -> list[tuple[float, Path]]:
    chunks = plan_chunks(
        duration_sec=duration_sec,
        chunk_sec=settings.chunk_sec,
        overlap_sec=settings.chunk_overlap_sec,
    )
    media_dir = ensure_job_media_dir(job_id)
    chunk_dir = media_dir / "chunks"
    chunk_dir.mkdir(exist_ok=True)

    workers = max(1, int(settings.slice_workers))
    jobs = [
        (index, start, end, chunk_dir / f"chunk_{index:03d}.mp4")
        for index, (start, end) in enumerate(chunks)
    ]

    results: list[tuple[float, Path] | None] = [None] * len(jobs)
    with ThreadPoolExecutor(max_workers=min(workers, max(len(jobs), 1))) as pool:
        futures = {
            pool.submit(_slice_one, video_path, out, start, end, index): index
            for index, start, end, out in jobs
        }
        for future in as_completed(futures):
            index = futures[future]
            start, path = future.result()
            results[index] = (start, path)

    return [r for r in results if r is not None]
