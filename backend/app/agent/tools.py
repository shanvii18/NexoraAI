"""
Tools the catalogue agent can call.

Each tool is deterministic Python over a fixed list of products: no network,
no LLM. That keeps the arithmetic exact (the RAG evaluation showed the model
compares "46 lb" and "31 kg" by the raw number) and lets the evaluation replay
a run offline. Every result names the product ids it is about, so the final
answer can be checked against what the tools actually returned.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable
from typing import Any

from app.rag.documents import BASE_UNITS, CatalogueDoc, product_to_doc
from app.rag.filters import parse_filters, parse_ranking, ranking_value, strip_filters
from app.rag.retrieval import Embedder, HybridSearcher

DIMENSIONS = sorted(BASE_UNITS)
GROUP_FIELDS = {
    "status": ("quality", "validation_status"),
    "brand": ("identity", "brand_name"),
    "manufacturer": ("identity", "manufacturer_name"),
}

# JSON schemas sent to the model (Gemini function declarations).
TOOL_SCHEMAS: list[dict[str, Any]] = [
    {
        "name": "search_catalogue",
        "description": (
            "Find products matching a description. Understands numeric constraints such as "
            "'under 30 kg' or 'above 1 kW' and superlatives such as 'lightest' (sorted by code). "
            "Returns product ids with name, part number, brand and validation status."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "What to look for, in plain words."},
                "max_results": {"type": "integer", "description": "1-25, default 8."},
            },
            "required": ["query"],
        },
    },
    {
        "name": "get_product",
        "description": (
            "Full record of one product: identity, specifications, validation status, "
            "missing fields, warnings and review decision."
        ),
        "parameters": {
            "type": "object",
            "properties": {"product_id": {"type": "string"}},
            "required": ["product_id"],
        },
    },
    {
        "name": "count_products",
        "description": (
            "Count products, optionally grouped by status, brand or manufacturer, and optionally "
            "only those with a given validation status (VALID, WARNING, NEEDS_REVIEW, INVALID)."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "group_by": {"type": "string", "enum": sorted(GROUP_FIELDS)},
                "status": {"type": "string", "enum": ["VALID", "WARNING", "NEEDS_REVIEW", "INVALID"]},
            },
        },
    },
    {
        "name": "list_products",
        "description": (
            "List products with exact filters: validation status, brand, manufacturer, or a "
            "missing required field (manufacturer_name, brand_name, manufacturer_part_number, "
            "product_name)."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "status": {"type": "string", "enum": ["VALID", "WARNING", "NEEDS_REVIEW", "INVALID"]},
                "brand": {"type": "string"},
                "manufacturer": {"type": "string"},
                "missing_field": {
                    "type": "string",
                    "enum": ["manufacturer_name", "brand_name", "manufacturer_part_number", "product_name"],
                },
                "limit": {"type": "integer", "description": "default 25"},
            },
        },
    },
    {
        "name": "compare_products",
        "description": (
            "Compare products on one measurable dimension. Converts units (lb to kg, hp to kW, "
            "bar to psi, °F to °C) and returns the values sorted from lowest to highest. Use this "
            "instead of comparing numbers yourself."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "product_ids": {"type": "array", "items": {"type": "string"}},
                "dimension": {"type": "string", "enum": DIMENSIONS},
            },
            "required": ["product_ids", "dimension"],
        },
    },
    {
        "name": "final_answer",
        "description": (
            "Finish with the answer. product_ids must list every product the answer is about, "
            "using ids returned by earlier tool calls. count is the number, if the question asks "
            "how many. Set found to false if the catalogue data cannot answer the question."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "answer": {"type": "string"},
                "product_ids": {"type": "array", "items": {"type": "string"}},
                "count": {"type": "integer"},
                "found": {"type": "boolean"},
            },
            "required": ["answer", "found"],
        },
    },
]


def _get(product: dict[str, Any], path: tuple[str, str]) -> Any:
    return (product.get(path[0]) or {}).get(path[1])


def _norm(text: Any) -> str:
    return str(text or "").strip().lower()


class CatalogueTools:
    """The tool implementations over one snapshot of the catalogue."""

    def __init__(
        self,
        products: list[tuple[str, dict[str, Any]]],
        embedder: Embedder | None = None,
        doc_vectors: list[list[float]] | None = None,
    ) -> None:
        self.products = dict(products)
        self.docs: dict[str, CatalogueDoc] = {pid: product_to_doc(pid, p) for pid, p in products}
        ordered = list(self.docs.values())
        self.searcher = HybridSearcher(ordered, embedder, doc_vectors)

    # ----------------------------------------------------------------- helpers

    def _summary(self, product_id: str) -> dict[str, Any]:
        doc, product = self.docs[product_id], self.products[product_id]
        return {
            "id": product_id,
            "name": doc.title,
            "part_number": doc.metadata.get("part_number"),
            "brand": doc.metadata.get("brand"),
            "manufacturer": doc.metadata.get("manufacturer"),
            "status": _get(product, ("quality", "validation_status")),
        }

    # ----------------------------------------------------------------- tools

    def search_catalogue(self, query: str, max_results: int = 8) -> dict[str, Any]:
        filters = parse_filters(query)
        ranking = parse_ranking(query)
        hits, mode = self.searcher.search(
            strip_filters(query, filters) or query,
            k=max(1, min(int(max_results or 8), 25)),
            filters=filters,
            rank_by=ranking,
        )
        return {
            "applied_filters": [f.describe() for f in filters],
            "sorted": ranking.describe() if ranking else None,
            "search_mode": mode,
            "results": [self._summary(h.doc.doc_id) for h in hits],
        }

    def get_product(self, product_id: str) -> dict[str, Any]:
        if product_id not in self.products:
            return {"error": f"No product with id {product_id!r}. Use ids from search results."}
        product, doc = self.products[product_id], self.docs[product_id]
        quality = product.get("quality") or {}
        review = product.get("review") or None
        return {
            **self._summary(product_id),
            "details": doc.text,
            "missing_fields": quality.get("missing_fields", []),
            "warnings": quality.get("warnings", []),
            "errors": quality.get("validation_errors", []),
            "confidence": quality.get("confidence_score"),
            "review": review,
        }

    def count_products(self, group_by: str | None = None, status: str | None = None) -> dict[str, Any]:
        ids = [
            pid
            for pid, p in self.products.items()
            if status is None or _get(p, ("quality", "validation_status")) == status
        ]
        result: dict[str, Any] = {"total": len(ids), "status_filter": status}
        if group_by in GROUP_FIELDS:
            counts = Counter(str(_get(self.products[pid], GROUP_FIELDS[group_by]) or "(blank)") for pid in ids)
            result["groups"] = dict(sorted(counts.items(), key=lambda kv: (-kv[1], kv[0])))
        return result

    def list_products(
        self,
        status: str | None = None,
        brand: str | None = None,
        manufacturer: str | None = None,
        missing_field: str | None = None,
        limit: int = 25,
    ) -> dict[str, Any]:
        matches: list[str] = []
        for pid, p in self.products.items():
            if status and _get(p, ("quality", "validation_status")) != status:
                continue
            if brand and _norm(brand) not in _norm(_get(p, ("identity", "brand_name"))):
                continue
            if manufacturer and _norm(manufacturer) not in _norm(_get(p, ("identity", "manufacturer_name"))):
                continue
            if missing_field and _get(p, ("identity", missing_field)):
                continue
            matches.append(pid)
        return {
            "total": len(matches),
            "results": [self._summary(pid) for pid in matches[: max(1, int(limit or 25))]],
        }

    def compare_products(self, product_ids: list[str], dimension: str) -> dict[str, Any]:
        if dimension not in BASE_UNITS:
            return {"error": f"Unknown dimension {dimension!r}; use one of {DIMENSIONS}."}
        from app.rag.filters import Ranking

        ranking = Ranking(dimension, "asc", dimension)
        values, missing, unknown = [], [], []
        for pid in dict.fromkeys(product_ids):
            if pid not in self.docs:
                unknown.append(pid)
                continue
            value = ranking_value(self.docs[pid], ranking)
            if value is None:
                missing.append(pid)
            else:
                values.append({**self._summary(pid), "value": round(value, 3)})
        values.sort(key=lambda v: v["value"])
        return {
            "dimension": dimension,
            "unit": BASE_UNITS[dimension],
            "lowest_to_highest": values,
            "no_value": missing,
            "unknown_ids": unknown,
        }

    def registry(self) -> dict[str, Callable[..., dict[str, Any]]]:
        """Tool name -> function (final_answer is handled by the graph)."""
        return {
            "search_catalogue": self.search_catalogue,
            "get_product": self.get_product,
            "count_products": self.count_products,
            "list_products": self.list_products,
            "compare_products": self.compare_products,
        }

    def call(self, name: str, args: dict[str, Any]) -> dict[str, Any]:
        """Run one tool call; bad names or arguments become an error result, not a crash."""
        function = self.registry().get(name)
        if function is None:
            return {"error": f"Unknown tool {name!r}."}
        try:
            return function(**(args or {}))
        except TypeError as exc:
            return {"error": f"Bad arguments for {name}: {exc}"}


def ids_in(result: Any) -> set[str]:
    """Every product id mentioned in a tool result (for the grounding check)."""
    found: set[str] = set()
    if isinstance(result, dict):
        for key, value in result.items():
            if key == "id" and isinstance(value, str):
                found.add(value)
            elif key == "no_value" and isinstance(value, list):
                found |= {v for v in value if isinstance(v, str)}
            else:
                found |= ids_in(value)
    elif isinstance(result, list):
        for item in result:
            found |= ids_in(item)
    return found
