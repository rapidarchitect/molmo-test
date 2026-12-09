from pathlib import Path
from unittest import mock

from app.media import slice_video


def test_slice_video_runs_ffmpeg_for_each_chunk(tmp_path, monkeypatch):
    from app import config

    monkeypatch.setattr(config.settings, "data_dir", tmp_path)
    monkeypatch.setattr(config.settings, "chunk_sec", 60.0)
    monkeypatch.setattr(config.settings, "chunk_overlap_sec", 0.0)
    monkeypatch.setattr(config.settings, "slice_workers", 4)

    job_id = "job1"
    media = tmp_path / "media" / job_id
    media.mkdir(parents=True)
    source = media / "source.mp4"
    source.write_bytes(b"x")

    calls: list[list[str]] = []

    def fake_check_call(cmd, **kwargs):
        calls.append(cmd)
        # create output file ffmpeg would create
        out = Path(cmd[-1])
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(b"chunk")

    monkeypatch.setattr("app.media.subprocess.check_call", fake_check_call)

    results = slice_video(source, job_id, duration_sec=180.0)
    assert len(results) == 3
    assert len(calls) == 3
    assert all(Path(p).exists() for _, p in results)
