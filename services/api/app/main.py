from __future__ import annotations

import json
import tempfile
import uuid
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse

from app.config import settings
from app.models import JobCreate, JobRecord, JobResponse, JobStatus
from app.store import store
from app.worker import worker
from app.youtube import extract_youtube_id, is_youtube_url

app = FastAPI(title="Molmo Video Highlights API", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.origin_list or ["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

settings.jobs_dir.mkdir(parents=True, exist_ok=True)
settings.media_dir.mkdir(parents=True, exist_ok=True)


def to_response(job: JobRecord) -> JobResponse:
    media_url = None
    if job.videoPath and Path(job.videoPath).exists():
        media_url = f"/media/{job.id}/video"
    return JobResponse(
        id=job.id,
        status=job.status,
        prompt=job.prompt,
        source=job.source,
        youtubeUrl=job.youtubeUrl,
        youtubeId=job.youtubeId,
        mediaUrl=media_url,
        durationSec=job.durationSec,
        progress=job.progress,
        highlights=job.highlights,
        error=job.error,
        partial=job.partial,
    )


@app.get("/health")
def health():
    backend = settings.molmo_backend
    model = settings.mlx_model_id if backend == "mlx" else settings.molmo_hf_id
    return {"ok": True, "backend": backend, "model": model}


@app.post("/jobs", response_model=JobResponse)
def create_youtube_job(body: JobCreate):
    if not is_youtube_url(body.youtubeUrl):
        raise HTTPException(status_code=400, detail="Invalid YouTube URL")
    try:
        youtube_id = extract_youtube_id(body.youtubeUrl)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    job_id = uuid.uuid4().hex
    job = JobRecord(
        id=job_id,
        prompt=body.prompt.strip(),
        source="youtube",
        youtubeUrl=body.youtubeUrl.strip(),
        youtubeId=youtube_id,
        progress={"percent": 0, "chunkIndex": 0, "chunkTotal": 0, "message": "Queued"},
    )
    store.create(job)
    worker.start(job_id)
    return to_response(job)


@app.post("/jobs/upload", response_model=JobResponse)
async def create_upload_job(
    prompt: str = Form(...),
    file: UploadFile = File(...),
):
    if not prompt.strip():
        raise HTTPException(status_code=400, detail="Prompt is required")
    if not file.filename:
        raise HTTPException(status_code=400, detail="File is required")

    job_id = uuid.uuid4().hex
    suffix = Path(file.filename).suffix or ".mp4"
    tmp = tempfile.NamedTemporaryFile(delete=False, suffix=suffix)
    tmp_path = Path(tmp.name)
    try:
        while True:
            chunk = await file.read(1024 * 1024)
            if not chunk:
                break
            tmp.write(chunk)
        tmp.close()
    except Exception:
        tmp.close()
        tmp_path.unlink(missing_ok=True)
        raise

    job = JobRecord(
        id=job_id,
        prompt=prompt.strip(),
        source="upload",
        progress={"percent": 0, "chunkIndex": 0, "chunkTotal": 0, "message": "Queued"},
    )
    store.create(job)
    worker.start(job_id, upload_path=tmp_path, upload_name=file.filename)
    return to_response(job)


@app.get("/jobs/{job_id}", response_model=JobResponse)
def get_job(job_id: str):
    job = store.get(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")
    return to_response(job)


@app.get("/jobs/{job_id}/events")
def job_events(job_id: str):
    job = store.get(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")

    def event_stream():
        q = store.subscribe(job_id)
        try:
            current = store.get(job_id)
            if current:
                yield _sse(current)
                if current.status in {JobStatus.complete, JobStatus.failed}:
                    return
            while True:
                updated = q.get()
                yield _sse(updated)
                if updated.status in {JobStatus.complete, JobStatus.failed}:
                    break
        finally:
            store.unsubscribe(job_id, q)

    return StreamingResponse(event_stream(), media_type="text/event-stream")


@app.get("/media/{job_id}/video")
def get_media(job_id: str):
    job = store.get(job_id)
    if job is None or not job.videoPath:
        raise HTTPException(status_code=404, detail="Media not found")
    path = Path(job.videoPath)
    if not path.exists():
        raise HTTPException(status_code=404, detail="Media file missing")
    return FileResponse(path, media_type="video/mp4", filename=path.name)


def _sse(job: JobRecord) -> str:
    payload = to_response(job).model_dump(mode="json")
    return f"data: {json.dumps(payload)}\n\n"
