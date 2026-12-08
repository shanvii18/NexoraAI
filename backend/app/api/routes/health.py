"""Health, readiness and (non-secret) configuration endpoints."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter
from fastapi.responses import JSONResponse

from app.core.config import settings
from app.core.database import ping_database
from app.services.normalizer import UNIT_ALIASES
from app.services.validation import REQUIRED_IDENTITY_FIELDS

router = APIRouter(tags=["health"])


@router.get("/health")
async def health_check() -> dict[str, str]:
    """Return a simple OK response so callers know the service is running."""
    return {"status": "ok", "service": "nexora-backend"}


@router.get("/health/db")
async def database_health_check() -> JSONResponse:
    """
    Ping MongoDB and report connection status.

    Returns HTTP 200 when the database responds; HTTP 503 when it does not.
    The driver's error text is not exposed to clients.
    """
    is_connected, _ = await ping_database()
    if is_connected:
        return JSONResponse(status_code=200, content={"status": "ok", "database": "connected"})
    return JSONResponse(
        status_code=503,
        content={"status": "error", "database": "disconnected"},
    )


@router.get("/api/config")
async def public_config() -> dict[str, Any]:
    """
    Describe how this backend is configured — never secrets.

    Lets the UI show the real model, limits and rules instead of a mock
    settings form. Only booleans say whether secrets are present.
    """
    db_ok, _ = await ping_database()
    return {
        "app_version": settings.app_version,
        "gemini_configured": bool(settings.gemini_api_key),
        "gemini_model_chain": settings.gemini_model_chain,
        "gemini_max_retries": settings.gemini_max_retries,
        "database_connected": db_ok,
        "pipeline_concurrency": settings.pipeline_concurrency,
        "max_rows_per_run": settings.max_rows_per_run,
        "max_upload_mb": round(settings.max_upload_size_bytes / (1024 * 1024), 1),
        "required_fields": list(REQUIRED_IDENTITY_FIELDS),
        "supported_units": sorted(UNIT_ALIASES),
    }
