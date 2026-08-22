"""Health check endpoints for monitoring and local smoke tests."""

from fastapi import APIRouter
from fastapi.responses import JSONResponse

from app.core.database import ping_database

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
    The main application keeps running either way.
    """
    is_connected, error_message = await ping_database()

    if is_connected:
        return JSONResponse(
            status_code=200,
            content={"status": "ok", "database": "connected"},
        )

    return JSONResponse(
        status_code=503,
        content={
            "status": "error",
            "database": "disconnected",
            "detail": error_message or "Unable to reach MongoDB.",
        },
    )
