"""
Hybrid retrieval: BM25 keywords + embedding similarity, fused with RRF.

Why both
    BM25 is exact on part numbers and brand names ("KV-BV-200", "Kestrel")
    but blind to meaning ("heat water" vs "immersion heater").
    Embeddings catch meaning but blur exact codes. Reciprocal rank fusion
    combines the two rankings without having to calibrate their scores.

Everything here is plain Python + NumPy so it runs offline in tests; the only
network call is GeminiEmbedder, which is injected.
"""

from __future__ import annotations

import logging
import math
import re
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal, Protocol

import numpy as np

from app.core.config import settings
from app.rag.documents import CatalogueDoc
from app.rag.filters import NumericFilter, Ranking, doc_matches, ranking_value

logger = logging.getLogger("nexora.rag")

SearchMode = Literal["keyword", "semantic", "hybrid"]
RRF_K = 60  # standard constant from Cormack et al. (2009); dampens top-rank dominance

_TOKEN = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
_STOPWORDS = frozenset(
    "a an and any are as at be by can do does for from have has i in is it me my "
    "need of on or show that the there these this to what which who with you your "
    "we our sell items item products product something anything weigh rated".split()
)


def tokenize(text: str) -> list[str]:
    """
    Lowercase word tokens without stopwords. Hyphenated codes stay whole
    ("kv-bv-200") and are also split ("kv", "bv", "200") so partial codes match.
    A trailing plural "s" is dropped ("pumps" -> "pump").
    """
    tokens: list[str] = []
    for token in _TOKEN.findall(text.lower()):
        parts = [token, *token.split("-")] if "-" in token else [token]
        for part in parts:
            if part in _STOPWORDS:
                continue
            if len(part) > 3 and part.endswith("s") and not part.endswith("ss"):
                part = part[:-1]
            tokens.append(part)
    return tokens


class BM25Index:
    """Okapi BM25 (k1=1.5, b=0.75) over a fixed list of documents."""

    def __init__(self, texts: Sequence[str], k1: float = 1.5, b: float = 0.75) -> None:
        self.k1, self.b = k1, b
        self.docs = [Counter(tokenize(t)) for t in texts]
        self.lengths = [sum(d.values()) for d in self.docs]
        self.avg_length = (sum(self.lengths) / len(self.lengths)) if self.docs else 0.0
        frequency: Counter[str] = Counter()
        for doc in self.docs:
            frequency.update(doc.keys())
        n = len(self.docs)
        self.idf = {
            term: math.log((n - df + 0.5) / (df + 0.5) + 1.0) for term, df in frequency.items()
        }

    def scores(self, query: str) -> list[float]:
        terms = tokenize(query)
        result: list[float] = []
        for doc, length in zip(self.docs, self.lengths):
            score = 0.0
            for term in terms:
                tf = doc.get(term, 0)
                if tf:
                    norm = self.k1 * (1 - self.b + self.b * length / (self.avg_length or 1.0))
                    score += self.idf[term] * tf * (self.k1 + 1) / (tf + norm)
            result.append(score)
        return result


class Embedder(Protocol):
    """Anything that turns text into vectors (Gemini in production, fakes in tests)."""

    model: str

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]: ...

    def embed_query(self, text: str) -> list[float]: ...


class GeminiEmbedder:
    """gemini-embedding-001 via google-genai (free tier), batched."""

    BATCH = 100

    def __init__(self, model: str | None = None, dimensions: int | None = None) -> None:
        self.model = model or settings.gemini_embedding_model
        self.dimensions = dimensions or settings.embedding_dimensions

    def _embed(self, texts: Sequence[str], task_type: str) -> list[list[float]]:
        from app.services.gemini import _load_genai_types, get_gemini_client

        client = get_gemini_client()
        types = _load_genai_types()
        vectors: list[list[float]] = []
        for start in range(0, len(texts), self.BATCH):
            batch = list(texts[start : start + self.BATCH])
            response = client.models.embed_content(
                model=self.model,
                contents=batch,
                config=types.EmbedContentConfig(
                    task_type=task_type, output_dimensionality=self.dimensions
                ),
            )
            vectors.extend(list(e.values) for e in response.embeddings)
        return vectors

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        return self._embed(texts, "RETRIEVAL_DOCUMENT")

    def embed_query(self, text: str) -> list[float]:
        return self._embed([text], "RETRIEVAL_QUERY")[0]


def _unit_rows(vectors: Sequence[Sequence[float]]) -> np.ndarray:
    """Stack vectors and scale each to length 1 (truncated Gemini vectors are not)."""
    matrix = np.asarray(vectors, dtype=np.float32)
    norms = np.linalg.norm(matrix, axis=1, keepdims=True)
    norms[norms == 0] = 1.0
    return matrix / norms


def reciprocal_rank_fusion(rankings: Sequence[Sequence[int]], k: int = RRF_K) -> dict[int, float]:
    """score(d) = sum over rankings of 1 / (k + rank(d)), ranks starting at 1."""
    fused: dict[int, float] = {}
    for ranking in rankings:
        for rank, index in enumerate(ranking, start=1):
            fused[index] = fused.get(index, 0.0) + 1.0 / (k + rank)
    return fused


@dataclass
class Hit:
    """One retrieved document and why it ranked where it did."""

    doc: CatalogueDoc
    score: float
    keyword_rank: int | None
    semantic_rank: int | None


class HybridSearcher:
    """
    Search a fixed corpus. ``doc_vectors`` (same order as ``docs``) enables the
    semantic side; without them every mode degrades to keyword search.
    """

    def __init__(
        self,
        docs: Sequence[CatalogueDoc],
        embedder: Embedder | None = None,
        doc_vectors: Sequence[Sequence[float]] | None = None,
    ) -> None:
        self.docs = list(docs)
        self.bm25 = BM25Index([d.text for d in self.docs])
        self.embedder = embedder
        self.matrix = (
            _unit_rows(doc_vectors) if doc_vectors is not None and len(doc_vectors) else None
        )

    @property
    def semantic_available(self) -> bool:
        return self.embedder is not None and self.matrix is not None

    def search(
        self,
        query: str,
        k: int = 6,
        filters: Sequence[NumericFilter] = (),
        mode: SearchMode = "hybrid",
        rank_by: Ranking | None = None,
    ) -> tuple[list[Hit], SearchMode]:
        """
        Top-k hits among documents that pass every filter, and the mode actually
        used. With ``rank_by`` ("lightest"), the most relevant candidates that
        have a value for that dimension are re-sorted by that value.
        """
        allowed = [i for i, d in enumerate(self.docs) if doc_matches(d, list(filters))]
        if rank_by is not None:
            allowed = [i for i in allowed if ranking_value(self.docs[i], rank_by) is not None]
        if not allowed:
            return [], mode

        keyword_scores = self.bm25.scores(query)
        keyword_ranking = sorted(
            (i for i in allowed if keyword_scores[i] > 0),
            key=lambda i: (-round(keyword_scores[i], 9), i),
        )

        semantic_ranking: list[int] = []
        used: SearchMode = mode
        if mode != "keyword":
            query_vector = None
            if self.semantic_available:
                assert self.embedder is not None and self.matrix is not None
                try:
                    query_vector = _unit_rows([self.embedder.embed_query(query)])[0]
                except Exception as exc:  # noqa: BLE001 — degrade to keyword search, never fail
                    logger.warning("Query embedding failed, using keyword search: %s", str(exc)[:160])
            if query_vector is not None and self.matrix is not None:
                # Rounded so float noise cannot reorder near-ties between machines
                # (CI re-scores the frozen evaluation on Linux; it was run on Windows).
                similarity = np.round(self.matrix @ query_vector, 5)
                semantic_ranking = sorted(allowed, key=lambda i: (-float(similarity[i]), i))
            else:
                used = "keyword"

        if used == "keyword":
            rankings = [keyword_ranking]
        elif used == "semantic":
            rankings = [semantic_ranking]
        else:
            rankings = [keyword_ranking, semantic_ranking]

        fused = reciprocal_rank_fusion(rankings)
        if not fused and (filters or rank_by is not None):
            # Only numeric filters matched (no keyword overlap, no embeddings):
            # the filtered products are still the answer set.
            fused = {i: 0.0 for i in allowed}
        keyword_pos = {i: r for r, i in enumerate(keyword_ranking, start=1)}
        semantic_pos = {i: r for r, i in enumerate(semantic_ranking, start=1)}
        order = sorted(fused, key=lambda i: (-fused[i], i))
        order = order[:k]
        if rank_by is not None:
            # Most relevant first, THEN sorted by value. (RAG run 3 sorted a wider
            # pool of 15 first: the six lightest items were sensors and valves, and
            # no motor reached the model for "lightest motor".) Trade-off: if more
            # than k products of the asked kind exist, the extreme one can be missed.
            sign = 1.0 if rank_by.order == "asc" else -1.0
            order = sorted(order, key=lambda i: (sign * (ranking_value(self.docs[i], rank_by) or 0.0), i))
        hits = [
            Hit(self.docs[i], round(fused[i], 6), keyword_pos.get(i), semantic_pos.get(i))
            for i in order
        ]
        return hits, used
