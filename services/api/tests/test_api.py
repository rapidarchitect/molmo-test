import io
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.models import JobStatus
from app.molmo import FakeMolmoClient
from app.store import JobStore
from app import worker as worker_module


@pytest.fixture()
def api_env(tmp_path, monkeypatch):
    jobs_dir = tmp_path / "jobs"
    media_dir = tmp_path / "media"
    jobs_dir.mkdir()
    media_dir.mkdir()

    from app import config

    monkeypatch.setattr(config.settings, "data_dir", tmp_path)
    store = JobStore(jobs_dir=jobs_dir)
    monkeypatch.setattr("app.main.store", store)
    monkeypatch.setattr("app.store.store", store)
    monkeypatch.setattr(config.settings, "max_duration_sec", 3600.0)

    fake = FakeMolmoClient(
        {
            0: [
                {
                    "title": "Highlight",
                    "summary": "A play",
                    "start_sec": 4,
                    "confidence": 0.7,
                }
            ]
        }
    )
    analysis = worker_module.AnalysisWorker(job_store=store, client=fake)

    def fake_download(url: str, job_id: str) -> Path:
        media = media_dir / job_id
        media.mkdir(parents=True, exist_ok=True)
        path = media / "source.mp4"
        path.write_bytes(b"fake")
        return path

    def fake_probe(path: Path) -> float:
        return 30.0

    def fake_slice(video_path: Path, job_id: str, duration_sec: float):
        media = media_dir / job_id / "chunks"
        media.mkdir(parents=True, exist_ok=True)
        chunk = media / "chunk_000.mp4"
        chunk.write_bytes(b"chunk")
        return [(0.0, chunk)]

    def fake_save(upload_path: Path, job_id: str, filename: str) -> Path:
        media = media_dir / job_id
        media.mkdir(parents=True, exist_ok=True)
        dest = media / "source.mp4"
        dest.write_bytes(upload_path.read_bytes())
        return dest

    monkeypatch.setattr(worker_module, "download_youtube", fake_download)
    monkeypatch.setattr(worker_module, "probe_duration", fake_probe)
    monkeypatch.setattr(worker_module, "slice_video", fake_slice)
    monkeypatch.setattr(worker_module, "save_upload", fake_save)
    monkeypatch.setattr("app.main.worker", analysis)

    # Run worker inline instead of background thread for deterministic tests
    def sync_start(job_id: str, upload_path=None, upload_name=None):
        analysis.process(job_id, upload_path=upload_path, upload_name=upload_name)

    monkeypatch.setattr(analysis, "start", sync_start)
    return TestClient(app)


def test_create_youtube_job_returns_highlights(api_env):
    client = api_env
    res = client.post(
        "/jobs",
        json={
            "prompt": "List scoring plays",
            "youtubeUrl": "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
        },
    )
    assert res.status_code == 200
    job_id = res.json()["id"]
    body = client.get(f"/jobs/{job_id}").json()
    assert body["status"] == JobStatus.complete.value
    assert len(body["highlights"]) == 1
    assert body["highlights"][0]["title"] == "Highlight"
    assert body["highlights"][0]["startSec"] == 4.0


def test_reject_invalid_youtube(api_env):
    client = api_env
    res = client.post(
        "/jobs",
        json={"prompt": "x", "youtubeUrl": "https://example.com/a"},
    )
    assert res.status_code == 400


def test_upload_job(api_env):
    client = api_env
    res = client.post(
        "/jobs/upload",
        data={"prompt": "Find key moments"},
        files={"file": ("clip.mp4", io.BytesIO(b"video-bytes"), "video/mp4")},
    )
    assert res.status_code == 200
    job_id = res.json()["id"]
    body = client.get(f"/jobs/{job_id}").json()
    assert body["source"] == "upload"
    assert body["status"] == JobStatus.complete.value
    assert body["highlights"]


def test_second_youtube_job_reuses_media_cache(api_env, monkeypatch):
    client = api_env
    # Exercise real ingest/cache path (client is still FakeMolmoClient).
    monkeypatch.setenv("MOLMO_FAKE", "0")
    monkeypatch.setenv("MEDIA_CACHE", "1")
    downloads: list[str] = []
    slices: list[str] = []

    original_download = worker_module.download_youtube
    original_slice = worker_module.slice_video

    def counting_download(url: str, job_id: str):
        downloads.append(job_id)
        return original_download(url, job_id)

    def counting_slice(video_path: Path, job_id: str, duration_sec: float):
        slices.append(job_id)
        return original_slice(video_path, job_id, duration_sec)

    monkeypatch.setattr(worker_module, "download_youtube", counting_download)
    monkeypatch.setattr(worker_module, "slice_video", counting_slice)

    payload = {
        "prompt": "List scoring plays",
        "youtubeUrl": "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
    }
    first = client.post("/jobs", json=payload)
    assert first.status_code == 200
    second = client.post("/jobs", json={**payload, "prompt": "Find turnovers"})
    assert second.status_code == 200
    second_id = second.json()["id"]
    body = client.get(f"/jobs/{second_id}").json()
    assert body["status"] == JobStatus.complete.value
    assert body["highlights"]
    # First job downloads+slices; second job must reuse cache.
    assert downloads == [first.json()["id"]]
    assert slices == [first.json()["id"]]
