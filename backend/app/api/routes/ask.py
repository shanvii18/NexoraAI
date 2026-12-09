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


class AgentRequest(BaseModel):
    """A multi-step question for the tool-using agent."""

    question: str = Field(min_length=3, max_length=500)


@router.post(
    "/agent",
    dependencies=[Depends(rate_limit("agent", "rate_limit_ask_per_minute", 60))],
)
async def ask_agent(request: AgentRequest) -> JSONResponse:
    """
    The catalogue agent (app/agent): Gemini chooses tools (search, count, list,
    compare, get) until it calls final_answer. Use it for questions that need
    counting, grouping or several steps; /api/ask is faster for plain lookups.
    """
    ok, hint = await ping_database()
    if not ok:
        return JSONResponse(status_code=503, content={"status": "error", "detail": f"Database unavailable. {hint}"})
    if not settings.gemini_api_key:
        return JSONResponse(
            status_code=503, content={"status": "error", "detail": "The agent needs GEMINI_API_KEY."}
        )

    from app.agent.graph import GeminiAgentModel, run_agent
    from app.agent.tools import CatalogueTools
    from app.rag.retrieval import GeminiEmbedder
    from app.rag.store import cached_doc_vectors
    from app.services.gemini import ExtractionError
    from app.services.repository import list_products

    stored = await list_products(limit=settings.rag_max_products)
    if not stored:
        return JSONResponse(
            status_code=409,
            content={"status": "error", "detail": "The catalogue is empty. Run an enrichment first."},
        )
    products = [(p.product_id, p.model_dump(mode="json", by_alias=True)) for p in stored]
    plain = CatalogueTools(products)
    embedder = GeminiEmbedder()
    notice = None
    try:
        vectors = await cached_doc_vectors(list(plain.docs.values()), embedder)
        tools = CatalogueTools(products, embedder, vectors)
    except Exception as exc:  # noqa: BLE001 — keyword search still works
        logger.warning("Agent embeddings unavailable: %s", exc)
        tools, notice = plain, "embedding unavailable: search_catalogue uses keyword search only"

    try:
        result = await asyncio.to_thread(run_agent, request.question.strip(), tools, GeminiAgentModel())
    except ExtractionError as exc:
        return JSONResponse(status_code=exc.status_code, content={"status": "error", "detail": exc.message})

    body = result.as_dict()
    titles = {pid: plain.docs[pid].title for pid in result.product_ids}
    body["products"] = [{"id": pid, "title": titles[pid], **plain.docs[pid].metadata} for pid in result.product_ids]
    body["notice"] = notice
    body["catalogue_size"] = len(products)
    return JSONResponse(content=body)
