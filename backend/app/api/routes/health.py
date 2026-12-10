"""Health, readiness and (non-secret) configuration endpoints."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter
from fastapi.responses import JSONResponse

from app.core.config import settings
from app.core.database import diagnose_database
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
    On failure the body carries a short issue code and a fix hint; the
    driver's error text (which can include hostnames) stays in the server log.
    """
    diagnosis = await diagnose_database()
    if diagnosis.ok:
        return JSONResponse(status_code=200, content={"status": "ok", "database": "connected"})
    return JSONResponse(
        status_code=503,
        content={
            "status": "error",
            "database": "disconnected",
            "issue": diagnosis.issue,
            "hint": diagnosis.hint,
        },
    )


@router.get("/api/config")
async def public_config() -> dict[str, Any]:
    """
    Describe how this backend is configured — never secrets.

    Lets the UI show the real model, limits and rules instead of a mock
    settings form. Only booleans say whether secrets are present.
    """
    diagnosis = await diagnose_database()
    return {
        "app_version": settings.app_version,
        "gemini_configured": bool(settings.gemini_api_key),
        "gemini_model_chain": settings.gemini_model_chain,
        "gemini_max_retries": settings.gemini_max_retries,
        "database_connected": diagnosis.ok,
        "database_issue": diagnosis.issue,
        "database_hint": diagnosis.hint,
        "pipeline_concurrency": settings.pipeline_concurrency,
        "max_rows_per_run": settings.max_rows_per_run,
        "max_upload_mb": round(settings.max_upload_size_bytes / (1024 * 1024), 1),
        "required_fields": list(REQUIRED_IDENTITY_FIELDS),
        "supported_units": sorted(UNIT_ALIASES),
        "auth_enabled": settings.auth_enabled,
        # A public demo reviewer account is meant to be shown; real passwords never are.
        "demo_login": (
            {"email": settings.demo_email, "password": settings.demo_password}
            if settings.auth_enabled and settings.demo_email and settings.demo_password
            else None
        ),
        "rate_limits": {
            "ask_per_minute": settings.rate_limit_ask_per_minute,
            "runs_per_hour": settings.rate_limit_runs_per_hour,
        },
    }
