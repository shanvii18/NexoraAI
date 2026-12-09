"""Queue mode: POST /api/jobs (202) and GET /api/jobs/{job_id}."""

from __future__ import annotations

import asyncio
from functools import lru_cache
from typing import Any

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import JSONResponse

from app.api.deps import require_role
from app.core.config import settings
from app.core.rate_limit import rate_limit
from app.models.user import Role, UserPublic

router = APIRouter(prefix="/api/jobs", tags=["jobs"])


def _queue_on() -> None:
    if not settings.queue_enabled:
        raise HTTPException(
            status_code=404,
            detail="Queue mode is off on this server (QUEUE_ENABLED=false). Use /api/pipeline/run.",
        )


@lru_cache(maxsize=1)
def _backends() -> tuple[Any, Any, Any]:
    """S3 store, SQS queue and job store, created once per process."""
    from app.cloud.aws import CatalogueStore, JobQueue
    from app.cloud.jobs import MongoJobStore

    return CatalogueStore(), JobQueue(), MongoJobStore(settings.mongodb_uri, settings.mongodb_database)


def _public(job: dict[str, Any]) -> dict[str, Any]:
    return {k: (v.isoformat() if hasattr(v, "isoformat") else v) for k, v in job.items() if k != "_id"}


@router.post(
    "",
    status_code=202,
    dependencies=[Depends(_queue_on), Depends(rate_limit("runs", "rate_limit_runs_per_hour", 3600))],
)
async def submit(
    file: UploadFile = File(..., description="Supplier catalogue CSV or XLSX"),
    user: UserPublic | None = Depends(require_role(Role.REVIEWER)),
) -> JSONResponse:
    """Store the file in S3 and queue it; a worker processes it (poll GET /api/jobs/{id})."""
    from app.cloud.jobs import submit_job
    from app.services.ingestion import IngestionError, validate_extension

    content = await file.read()
    filename = file.filename or "upload.csv"
    try:
        validate_extension(filename)
    except IngestionError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
    if len(content) > settings.max_upload_size_bytes:
        raise HTTPException(status_code=413, detail="File too large.")
    store, queue, jobs = _backends()
    job = await asyncio.to_thread(
        submit_job, filename, content, store, queue, jobs, user.email if user else None
    )
    return JSONResponse(status_code=202, content=_public(job))


@router.get("/{job_id}", dependencies=[Depends(_queue_on)])
async def status(job_id: str) -> dict[str, Any]:
    _, _, jobs = _backends()
    job = await asyncio.to_thread(jobs.get, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")
    return _public(job)
