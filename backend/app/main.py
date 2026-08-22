"""
FastAPI application entry point.

Run locally with:
    uvicorn app.main:app --reload
"""

from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api.routes import extraction, health, ingestion, mapping
from app.core.config import settings
from app.core.database import close_mongo_connection, connect_to_mongo


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """
    Manage resources that live for the entire application lifetime.

    Startup: open the MongoDB connection pool (single shared client).
    Shutdown: close the client and release connections.
    """
    await connect_to_mongo()
    yield
    await close_mongo_connection()


app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description="Backend API for NEXORA Product Intelligence.",
    lifespan=lifespan,
)

# Register route modules here as the API grows.
app.include_router(health.router)
app.include_router(ingestion.router)
app.include_router(mapping.router)
app.include_router(extraction.router)
