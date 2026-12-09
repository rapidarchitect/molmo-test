from __future__ import annotations


def plan_chunks(
    duration_sec: float,
    chunk_sec: float = 180.0,
    overlap_sec: float = 10.0,
) -> list[tuple[float, float]]:
    """Return inclusive-start exclusive-ish end ranges covering the video."""
    if duration_sec <= 0:
        return []
    if duration_sec <= chunk_sec:
        return [(0.0, float(duration_sec))]

    chunks: list[tuple[float, float]] = []
    start = 0.0
    step = max(chunk_sec - overlap_sec, 1.0)
    while start < duration_sec:
        end = min(start + chunk_sec, duration_sec)
        chunks.append((start, end))
        if end >= duration_sec:
            break
        start += step
    return chunks


def absolute_start(chunk_start: float, relative_sec: float) -> float:
    return float(chunk_start) + float(relative_sec)
