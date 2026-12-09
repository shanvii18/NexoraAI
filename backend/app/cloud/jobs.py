"""
Job records and the worker logic (independent of where jobs are stored).

States: queued -> running -> done | failed. A job that fails is retried by
SQS redelivery; ``attempts`` counts deliveries. Processing a job that is
already ``done`` is skipped, so a duplicate SQS delivery (SQS is
at-least-once) cannot process the same catalogue twice.
"""

from __future__ import annotations

import logging
import threading
import uuid
from collections.abc import Callable
from datetime import datetime, timezone
from typing import Any, Protocol

from app.cloud.aws import CatalogueStore, JobQueue, QueueMessage

logger = logging.getLogger("nexora.worker")

JOBS_COLLECTION = "jobs"


def new_job_id() -> str:
    return uuid.uuid4().hex


def _now() -> datetime:
    return datetime.now(timezone.utc)


class JobStore(Protocol):
    def create(self, job: dict[str, Any]) -> None: ...
    def get(self, job_id: str) -> dict[str, Any] | None: ...
    def update(self, job_id: str, fields: dict[str, Any]) -> None: ...


class InMemoryJobStore:
    """Thread-safe store for tests and the scaling benchmark."""

    def __init__(self) -> None:
        self.jobs: dict[str, dict[str, Any]] = {}
        self._lock = threading.Lock()

    def create(self, job: dict[str, Any]) -> None:
        with self._lock:
            self.jobs[job["job_id"]] = dict(job)

    def get(self, job_id: str) -> dict[str, Any] | None:
        with self._lock:
            job = self.jobs.get(job_id)
            return dict(job) if job else None

    def update(self, job_id: str, fields: dict[str, Any]) -> None:
        with self._lock:
            self.jobs.setdefault(job_id, {"job_id": job_id}).update(fields)


class MongoJobStore:
    """Jobs in MongoDB (synchronous PyMongo: the worker is a plain process)."""

    def __init__(self, uri: str, database: str) -> None:
        from pymongo import MongoClient

        self.collection = MongoClient(uri)[database][JOBS_COLLECTION]
        self.collection.create_index("job_id", unique=True)

    def create(self, job: dict[str, Any]) -> None:
        self.collection.insert_one(dict(job))

    def get(self, job_id: str) -> dict[str, Any] | None:
        return self.collection.find_one({"job_id": job_id}, {"_id": 0})

    def update(self, job_id: str, fields: dict[str, Any]) -> None:
        self.collection.update_one({"job_id": job_id}, {"$set": fields})


def submit_job(
    filename: str, content: bytes, store: CatalogueStore, queue: JobQueue, jobs: JobStore, submitted_by: str | None = None
) -> dict[str, Any]:
    """Upload -> record -> enqueue. Order matters: the message never points at a missing file."""
    job_id = new_job_id()
    key = store.put(job_id, filename, content)
    job = {
        "job_id": job_id,
        "status": "queued",
        "filename": filename,
        "s3_key": key,
        "size_bytes": len(content),
        "submitted_by": submitted_by,
        "created_at": _now(),
        "attempts": 0,
    }
    jobs.create(job)
    queue.send({"job_id": job_id, "s3_key": key, "filename": filename})
    return job


def process_message(
    message: QueueMessage,
    store: CatalogueStore,
    queue: JobQueue,
    jobs: JobStore,
    run: Callable[[bytes, str], dict[str, Any]],
) -> str:
    """
    Handle one queue message. Returns "done", "skipped" or "failed".
    On failure the message is NOT deleted, so SQS retries it (then the DLQ).
    """
    job_id = message.body["job_id"]
    existing = jobs.get(job_id)
    if existing and existing.get("status") == "done":
        queue.delete(message)  # duplicate delivery
        return "skipped"
    jobs.update(job_id, {"status": "running", "started_at": _now(), "attempts": message.receive_count})
    try:
        content = store.get(message.body["s3_key"])
        summary = run(content, message.body.get("filename", "upload.csv"))
    except Exception as exc:  # noqa: BLE001 — recorded, then retried by SQS
        logger.warning("Job %s failed (attempt %d): %s", job_id, message.receive_count, exc)
        jobs.update(job_id, {"status": "failed", "error": str(exc)[:500], "finished_at": _now()})
        return "failed"
    jobs.update(job_id, {"status": "done", "result": summary, "finished_at": _now(), "error": None})
    queue.delete(message)
    return "done"


def worker_loop(
    store: CatalogueStore,
    queue: JobQueue,
    jobs: JobStore,
    run: Callable[[bytes, str], dict[str, Any]],
    stop: threading.Event | None = None,
    wait_s: int = 10,
    idle_exit_after: int | None = None,
) -> dict[str, int]:
    """
    Process messages until ``stop`` is set (or after ``idle_exit_after`` empty
    polls, used by the benchmark). Returns counts per outcome.
    """
    counts = {"done": 0, "skipped": 0, "failed": 0}
    idle = 0
    while not (stop and stop.is_set()):
        messages = queue.receive(max_messages=1, wait_s=wait_s)
        if not messages:
            idle += 1
            if idle_exit_after is not None and idle >= idle_exit_after:
                break
            continue
        idle = 0
        for message in messages:
            counts[process_message(message, store, queue, jobs, run)] += 1
    return counts
