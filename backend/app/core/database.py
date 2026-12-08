"""
Async MongoDB connection management using PyMongo's native async API.

A single client instance is created at application startup and reused for
all requests. The client is closed cleanly when the application shuts down.

When the database cannot be reached, :func:`diagnose_database` classifies the
failure into a short, secret-free code (e.g. ``auth_failed``) plus a fix hint,
so the API and the server logs say *why* without ever printing the URI.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass

from pymongo import AsyncMongoClient
from pymongo.asynchronous.database import AsyncDatabase
from pymongo.errors import (
    ConfigurationError,
    InvalidURI,
    OperationFailure,
    ServerSelectionTimeoutError,
)

from app.core.config import settings

logger = logging.getLogger(__name__)

# Module-level singletons — initialized once during FastAPI lifespan startup.
_client: AsyncMongoClient | None = None
_database: AsyncDatabase | None = None
# Set when the client could not even be created (e.g. a malformed URI).
_startup_error: Exception | None = None

DEFAULT_LOCAL_URI = "mongodb://localhost:27017"

# Secret-free fix hints, keyed by issue code. Shown in /health/db and /api/config.
ISSUE_HINTS: dict[str, str] = {
    "not_configured": "MONGODB_URI is not set, so the API is trying localhost. "
    "Set MONGODB_URI in the host's environment variables.",
    "invalid_uri": "MONGODB_URI is malformed. Replace <password> with the real password; "
    "if the password has special characters (@ : / ? # %), change it to letters and digits.",
    "auth_failed": "MongoDB rejected the username or password in MONGODB_URI. "
    "Check the database user (Atlas → Database Access) and the password in the URI.",
    "unreachable": "MongoDB did not answer in time. On Atlas, add 0.0.0.0/0 under Network "
    "Access and make sure the cluster is not paused.",
    "unknown": "MongoDB is unavailable. See the server logs for the driver error.",
}


@dataclass(frozen=True)
class DatabaseDiagnosis:
    """Result of a connectivity check. ``issue`` is None when the database is healthy."""

    ok: bool
    issue: str | None = None

    @property
    def hint(self) -> str | None:
        return ISSUE_HINTS.get(self.issue) if self.issue else None


def redact_uri(text: str) -> str:
    """Hide credentials in any ``scheme://user:password@host`` fragment of ``text``."""
    return re.sub(r"(mongodb(?:\+srv)?://)[^@/\s]+@", r"\1***:***@", text)


def classify_database_error(exc: BaseException) -> str:
    """Map a PyMongo exception to an issue code from :data:`ISSUE_HINTS`."""
    if isinstance(exc, (InvalidURI, ConfigurationError)):
        return "invalid_uri"
    message = str(exc).lower()
    if isinstance(exc, OperationFailure) and (
        exc.code == 18 or "auth" in message  # 18 = AuthenticationFailed
    ):
        return "auth_failed"
    if "bad auth" in message or "authentication failed" in message:
        return "auth_failed"
    if isinstance(exc, ServerSelectionTimeoutError):
        if settings.mongodb_uri.strip() == DEFAULT_LOCAL_URI:
            return "not_configured"
        return "unreachable"
    return "unknown"


async def connect_to_mongo() -> None:
    """
    Create the MongoDB client and select the configured database.

    Safe to call only once; repeated calls are ignored so we never spawn
    duplicate clients. A malformed URI is recorded instead of crashing the
    app, so the API still starts and can report the problem.
    """
    global _client, _database, _startup_error

    if _client is not None:
        return

    try:
        _client = AsyncMongoClient(
            settings.mongodb_uri,
            serverSelectionTimeoutMS=5000,  # fail fast on health checks when DB is down
        )
    except (InvalidURI, ConfigurationError) as exc:
        _startup_error = exc
        logger.error("MongoDB URI rejected: %s", redact_uri(str(exc)))
        return
    _startup_error = None
    _database = _client[settings.mongodb_database]


async def close_mongo_connection() -> None:
    """Close the MongoDB client and release connection pool resources."""
    global _client, _database

    if _client is not None:
        await _client.close()
        _client = None
        _database = None


def get_database() -> AsyncDatabase:
    """
    Return the active database instance for use in routes and services.

    Raises:
        RuntimeError: If called before startup has initialized the client.
    """
    if _database is None:
        raise RuntimeError(
            "MongoDB is not connected. Ensure the application lifespan has started."
        )
    return _database


async def diagnose_database() -> DatabaseDiagnosis:
    """Ping MongoDB; on failure, log the redacted driver error and classify it."""
    if _startup_error is not None:
        return DatabaseDiagnosis(ok=False, issue=classify_database_error(_startup_error))
    if _client is None:
        return DatabaseDiagnosis(ok=False, issue="unknown")
    try:
        await _client.admin.command("ping")
        return DatabaseDiagnosis(ok=True)
    except Exception as exc:  # noqa: BLE001 — any driver/network error means "not usable"
        issue = classify_database_error(exc)
        logger.warning("MongoDB ping failed (%s): %s", issue, redact_uri(str(exc))[:500])
        return DatabaseDiagnosis(ok=False, issue=issue)


async def ping_database() -> tuple[bool, str | None]:
    """
    Ping MongoDB to verify connectivity.

    Returns:
        A tuple of (success, hint). The hint is secret-free and None on success.
    """
    diagnosis = await diagnose_database()
    return diagnosis.ok, diagnosis.hint
