"""
Live corpus for the API: products from MongoDB plus cached embeddings.

Embeddings are cached in the ``embeddings`` collection keyed by
``<model>:<dimensions>:<sha1 of the document text>``. A product whose text
changes (e.g. after review corrections) gets a new key and is re-embedded on
the next question; unchanged products are never embedded twice.

Search itself is brute-force cosine similarity in NumPy. For a catalogue of a
few thousand products that takes milliseconds; beyond that, Atlas Vector
Search (available on the free M0 tier) would replace it.
"""

from __future__ import annotations

import asyncio
import hashlib
import logging

from app.core.config import settings
from app.core.database import get_database
from app.rag.documents import CatalogueDoc, product_to_doc
from app.rag.retrieval import Embedder, GeminiEmbedder, HybridSearcher
from app.services.repository import list_products

logger = logging.getLogger("nexora.rag")

EMBEDDINGS_COLLECTION = "embeddings"


def embedding_key(text: str, model: str, dimensions: int) -> str:
    digest = hashlib.sha1(text.encode("utf-8")).hexdigest()
    return f"{model}:{dimensions}:{digest}"


async def load_corpus(limit: int | None = None) -> list[CatalogueDoc]:
    """Every stored product as a CatalogueDoc (newest first)."""
    products = await list_products(limit=limit or settings.rag_max_products)
    return [
        product_to_doc(p.product_id, p.model_dump(mode="json", by_alias=True)) for p in products
    ]


async def cached_doc_vectors(docs: list[CatalogueDoc], embedder: Embedder) -> list[list[float]]:
    """Vectors for every doc, embedding only those not cached yet."""
    dimensions = getattr(embedder, "dimensions", settings.embedding_dimensions)
    keys = [embedding_key(d.text, embedder.model, dimensions) for d in docs]
    collection = get_database()[EMBEDDINGS_COLLECTION]
    cached: dict[str, list[float]] = {}
    async for row in collection.find({"_id": {"$in": keys}}):
        cached[row["_id"]] = row["vector"]

    missing = [i for i, key in enumerate(keys) if key not in cached]
    if missing:
        texts = [docs[i].text for i in missing]
        vectors = await asyncio.to_thread(embedder.embed_documents, texts)
        for i, vector in zip(missing, vectors):
            cached[keys[i]] = vector
            await collection.replace_one(
                {"_id": keys[i]}, {"_id": keys[i], "vector": vector}, upsert=True
            )
        logger.info("Embedded %d new products (%d cached)", len(missing), len(docs) - len(missing))
    return [cached[key] for key in keys]


async def build_live_searcher() -> tuple[HybridSearcher, str | None]:
    """
    Searcher over the stored catalogue. Falls back to keyword-only search (and
    says why) when Gemini is not configured or the embedding call fails.
    """
    docs = await load_corpus()
    if not docs or not settings.gemini_api_key:
        reason = None if docs else "catalogue is empty"
        if docs and not settings.gemini_api_key:
            reason = "GEMINI_API_KEY not set: keyword search only"
        return HybridSearcher(docs), reason
    embedder = GeminiEmbedder()
    try:
        vectors = await cached_doc_vectors(docs, embedder)
    except Exception as exc:  # noqa: BLE001 — degrade, never fail the question
        logger.warning("Embedding failed, using keyword search only: %s", exc)
        return HybridSearcher(docs), f"embedding unavailable ({type(exc).__name__}): keyword search only"
    return HybridSearcher(docs, embedder, vectors), None
