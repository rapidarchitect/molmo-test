from __future__ import annotations

from enum import Enum
from typing import Literal

from pydantic import BaseModel, Field


class JobStatus(str, Enum):
    queued = "queued"
    downloading = "downloading"
    uploading = "uploading"
    slicing = "slicing"
    analyzing = "analyzing"
    merging = "merging"
    complete = "complete"
    failed = "failed"


class Highlight(BaseModel):
    id: str
    title: str
    summary: str
    startSec: float
    endSec: float | None = None
    confidence: float | None = None
    sourceChunk: int = 0


class JobProgress(BaseModel):
    percent: float = 0.0
    chunkIndex: int = 0
    chunkTotal: int = 0
    message: str = ""


class JobCreate(BaseModel):
    prompt: str = Field(min_length=1)
    youtubeUrl: str = Field(min_length=1)


class JobRecord(BaseModel):
    id: str
    status: JobStatus = JobStatus.queued
    prompt: str
    source: Literal["youtube", "upload"]
    youtubeUrl: str | None = None
    youtubeId: str | None = None
    videoPath: str | None = None
    durationSec: float | None = None
    progress: JobProgress = Field(default_factory=JobProgress)
    highlights: list[Highlight] = Field(default_factory=list)
    error: str | None = None
    partial: bool = False


class JobResponse(BaseModel):
    id: str
    status: JobStatus
    prompt: str
    source: Literal["youtube", "upload"]
    youtubeUrl: str | None = None
    youtubeId: str | None = None
    mediaUrl: str | None = None
    durationSec: float | None = None
    progress: JobProgress
    highlights: list[Highlight]
    error: str | None = None
    partial: bool = False
