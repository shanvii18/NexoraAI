"""
Async MongoDB connection management using PyMongo's native async API.

A single client instance is created at application startup and reused for
all requests. The client is closed cleanly when the application shuts down.
"""

from pymongo import AsyncMongoClient
from pymongo.asynchronous.database import AsyncDatabase

from app.core.config import settings

# Module-level singletons — initialized once during FastAPI lifespan startup.
_client: AsyncMongoClient | None = None
_database: AsyncDatabase | None = None


async def connect_to_mongo() -> None:
    """
    Create the MongoDB client and select the configured database.

    Safe to call only once; repeated calls are ignored so we never spawn
    duplicate clients.
    """
    global _client, _database

    if _client is not None:
        return

    _client = AsyncMongoClient(
        settings.mongodb_uri,
        serverSelectionTimeoutMS=5000,  # fail fast on health checks when DB is down
    )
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


async def ping_database() -> tuple[bool, str | None]:
    """
    Ping MongoDB to verify connectivity.

    Returns:
        A tuple of (success, error_message). error_message is None on success.
    """
    if _client is None:
        return False, "MongoDB client is not initialized."

    try:
        await _client.admin.command("ping")
        return True, None
    except Exception as exc:  # noqa: BLE001 — surface any driver/network error to callers
        return False, str(exc)
