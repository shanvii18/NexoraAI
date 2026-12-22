"""Health, readiness and (non-secret) configuration endpoints."""

from __future__ import annotations

import asyncio
import time
from typing import Any

from fastapi import APIRouter
from fastapi.responses import JSONResponse
from pydantic import BaseModel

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


# One real Groq call at most every 10 minutes, however often this is polled.
_LLM_CHECK_TTL_S = 600.0
_llm_check: dict[str, Any] = {"at": 0.0, "result": None}


class _Ping(BaseModel):
    ok: bool


def _check_groq() -> dict[str, Any]:
    from app.services.groq import GroqError, groq_available, groq_json

    if not groq_available():
        return {"configured": False, "ok": None, "model": None, "error": None}
    try:
        _, model = groq_json('Health check. Reply with {"ok": true}.', "ping", _Ping, temperature=0.0)
        return {"configured": True, "ok": True, "model": model, "error": None}
    except GroqError as exc:
        # The message never contains the key; trim it anyway.
        return {"configured": True, "ok": False, "model": None, "error": str(exc)[:200]}


@router.get("/health/llm")
async def llm_health() -> dict[str, Any]:
    """
    Which LLM providers are configured, and whether the backup (Groq) key works.
    Gemini is not called here (it is exercised by every normal request).
    The Groq result is cached for 10 minutes so this endpoint cannot spend quota.
    """
    now = time.monotonic()
    if _llm_check["result"] is None or now - _llm_check["at"] > _LLM_CHECK_TTL_S:
        _llm_check["result"] = await asyncio.to_thread(_check_groq)
        _llm_check["at"] = now
    return {
        "gemini": {"configured": bool(settings.gemini_api_key), "models": settings.gemini_model_chain},
        "groq": {**_llm_check["result"], "models": settings.groq_model_chain},
        "checked_seconds_ago": round(now - _llm_check["at"]),
    }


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
        "signup_enabled": settings.auth_enabled and settings.allow_signup,
        "password_reset_enabled": settings.auth_enabled and bool(settings.smtp_username and settings.smtp_password),
        "rate_limits": {
            "ask_per_minute": settings.rate_limit_ask_per_minute,
            "runs_per_hour": settings.rate_limit_runs_per_hour,
        },
    }
