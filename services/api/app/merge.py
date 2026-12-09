from __future__ import annotations

import re

from app.models import Highlight


def _normalize_title(title: str) -> str:
    return re.sub(r"\s+", " ", title.strip().lower())


def merge_highlights(
    highlights: list[Highlight],
    window_sec: float = 5.0,
) -> list[Highlight]:
    """Sort by startSec and drop near-duplicate titles within window_sec."""
    ordered = sorted(highlights, key=lambda h: h.startSec)
    kept: list[Highlight] = []
    for item in ordered:
        duplicate = False
        for existing in kept:
            if abs(existing.startSec - item.startSec) <= window_sec and _normalize_title(
                existing.title
            ) == _normalize_title(item.title):
                duplicate = True
                break
        if not duplicate:
            kept.append(item)
    return kept
