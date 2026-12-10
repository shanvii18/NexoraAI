"""
FastAPI application entry point.

Run locally with:
    uvicorn app.main:app --reload
"""

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import ask, auth, extraction, health, ingestion, jobs, mapping, pipeline, vocabulary
from app.core.config import settings
from app.core.database import close_mongo_connection, connect_to_mongo, diagnose_database
from app.core.security import check_secret
from app.core.tracing import configure_tracing

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
logging.getLogger("httpx").setLevel(logging.WARNING)  # keep request lines out of app logs
logger = logging.getLogger("nexora")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """
    Manage resources that live for the entire application lifetime.

    Startup: open the MongoDB connection pool (single shared client).
    Shutdown: close the client and release connections.
    """
    check_secret()  # refuse to start with auth on and a weak JWT secret
    if configure_tracing():
        logger.info("LangSmith tracing on (project %r)", settings.langsmith_project)
    await connect_to_mongo()
    diagnosis = await diagnose_database()  # one startup check, visible in the host's logs
    if diagnosis.ok:
        logger.info("MongoDB connected (database %r)", settings.mongodb_database)
        from app.services.vocabulary_store import ensure_vocabulary_indexes

        await ensure_vocabulary_indexes()
        if settings.auth_enabled:
            from app.services.users import bootstrap_users, ensure_user_indexes

            await ensure_user_indexes()
            accounts = await bootstrap_users()
            logger.info("Auth on; bootstrap accounts: %s", ", ".join(accounts) or "none")
    else:
        logger.warning("MongoDB unavailable at startup [%s]: %s", diagnosis.issue, diagnosis.hint)
    yield
    await close_mongo_connection()


app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description="Backend API for NEXORA Product Intelligence.",
    lifespan=lifespan,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,  # set CORS_ORIGINS in the environment
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Register route modules here as the API grows.
app.include_router(health.router)
app.include_router(ingestion.router)
app.include_router(mapping.router)
app.include_router(extraction.router)
app.include_router(pipeline.router)
app.include_router(ask.router)
app.include_router(auth.router)
app.include_router(jobs.router)
app.include_router(vocabulary.router)
