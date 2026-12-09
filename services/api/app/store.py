from __future__ import annotations

import json
import threading
from pathlib import Path

from app.config import settings
from app.models import JobRecord, JobStatus


class JobStore:
    def __init__(self, jobs_dir: Path | None = None) -> None:
        self.jobs_dir = jobs_dir or settings.jobs_dir
        self.jobs_dir.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._subscribers: dict[str, list] = {}

    def _path(self, job_id: str) -> Path:
        return self.jobs_dir / f"{job_id}.json"

    def create(self, job: JobRecord) -> JobRecord:
        with self._lock:
            self._write(job)
        self._notify(job)
        return job

    def get(self, job_id: str) -> JobRecord | None:
        path = self._path(job_id)
        if not path.exists():
            return None
        return JobRecord.model_validate_json(path.read_text())

    def update(self, job: JobRecord) -> JobRecord:
        with self._lock:
            self._write(job)
        self._notify(job)
        return job

    def patch(
        self,
        job_id: str,
        *,
        status: JobStatus | None = None,
        percent: float | None = None,
        chunk_index: int | None = None,
        chunk_total: int | None = None,
        message: str | None = None,
        **fields,
    ) -> JobRecord:
        job = self.get(job_id)
        if job is None:
            raise KeyError(job_id)
        data = job.model_dump()
        if status is not None:
            data["status"] = status
        progress = data["progress"]
        if percent is not None:
            progress["percent"] = percent
        if chunk_index is not None:
            progress["chunkIndex"] = chunk_index
        if chunk_total is not None:
            progress["chunkTotal"] = chunk_total
        if message is not None:
            progress["message"] = message
        data.update(fields)
        updated = JobRecord.model_validate(data)
        return self.update(updated)

    def subscribe(self, job_id: str):
        import queue

        q: queue.Queue = queue.Queue()
        with self._lock:
            self._subscribers.setdefault(job_id, []).append(q)
        return q

    def unsubscribe(self, job_id: str, q) -> None:
        with self._lock:
            subs = self._subscribers.get(job_id, [])
            if q in subs:
                subs.remove(q)

    def _write(self, job: JobRecord) -> None:
        path = self._path(job.id)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(job.model_dump(mode="json"), indent=2))
        tmp.replace(path)

    def _notify(self, job: JobRecord) -> None:
        with self._lock:
            subs = list(self._subscribers.get(job.id, []))
        for q in subs:
            q.put(job)


store = JobStore()
