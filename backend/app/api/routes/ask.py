"""POST /api/ask: answer a question about the stored catalogue (RAG)."""

from __future__ import annotations

import asyncio
import logging
from typing import Literal

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from app.core.config import settings
from app.core.database import ping_database
from app.core.rate_limit import rate_limit

router = APIRouter(prefix="/api", tags=["ask"])
logger = logging.getLogger("nexora.rag")


class AskRequest(BaseModel):
    """A natural-language question about the catalogue."""

    question: str = Field(min_length=3, max_length=500)
    top_k: int = Field(default=6, ge=1, le=20)
    mode: Literal["hybrid", "keyword", "semantic"] = "hybrid"


@router.post("/ask", dependencies=[Depends(rate_limit("ask", "rate_limit_ask_per_minute", 60))])
async def ask_catalogue(request: AskRequest) -> JSONResponse:
    """
    Plan -> retrieve -> answer -> check citations (see app/rag/agent.py).
    Every answer cites the products it used; ids not retrieved are removed.
    """
    ok, hint = await ping_database()
    if not ok:
        return JSONResponse(
            status_code=503, content={"status": "error", "detail": f"Database unavailable. {hint}"}
        )

    # LangGraph/LangChain are imported on first use so API cold starts stay fast.
    from app.rag.agent import ExtractiveAnswerer, GeminiAnswerer, ask
    from app.rag.store import build_live_searcher
    from app.services.gemini import ExtractionError

    searcher, degraded = await build_live_searcher()
    if not searcher.docs:
        return JSONResponse(
            status_code=409,
            content={
                "status": "error",
                "detail": "The catalogue is empty. Run an enrichment on the Ingestion page first.",
            },
        )

    answerer = GeminiAnswerer() if settings.gemini_api_key else ExtractiveAnswerer()
    try:
        result = await asyncio.to_thread(
            ask, request.question.strip(), searcher, answerer, request.top_k, request.mode
        )
    except ExtractionError as exc:
        return JSONResponse(status_code=exc.status_code, content={"status": "error", "detail": exc.message})

    body = result.model_dump()
    body["notice"] = degraded
    body["catalogue_size"] = len(searcher.docs)
    return JSONResponse(content=body)
