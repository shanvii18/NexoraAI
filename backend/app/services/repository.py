"""
Persistence layer (MongoDB).

Two collections:
    products       one document per StoredProduct
    pipeline_runs  one summary document per uploaded catalogue

Every function raises on database errors; routes decide how to degrade
gracefully (e.g. return an empty list when MongoDB is unavailable).
"""

from __future__ import annotations

import re
import uuid
from datetime import datetime, timezone
from typing import Any

from pymongo import ASCENDING, DESCENDING, IndexModel, ReturnDocument

from app.core.database import get_database
from app.models.product import (
    Product,
    ReviewAction,
    ReviewRecord,
    StoredProduct,
    ValidationStatus,
)
from app.services.validation import REQUIRED_IDENTITY_FIELDS

PRODUCTS_COLLECTION = "products"
RUNS_COLLECTION = "pipeline_runs"

# Identity fields a reviewer may correct during review.
EDITABLE_IDENTITY_FIELDS = frozenset(REQUIRED_IDENTITY_FIELDS) | {"trade_name"}


def _now() -> datetime:
    return datetime.now(timezone.utc)


def new_id() -> str:
    """Return a new opaque identifier."""
    return uuid.uuid4().hex


async def ensure_indexes() -> None:
    """Create indexes for fast lookup, filtering and dashboards."""
    database = get_database()
    await database[PRODUCTS_COLLECTION].create_indexes(
        [
            IndexModel([("product_id", ASCENDING)], unique=True),
            IndexModel([("identity.manufacturer_part_number", ASCENDING)]),
            IndexModel([("quality.validation_status", ASCENDING)]),
            IndexModel([("run_id", ASCENDING)]),
            IndexModel([("ingested_at", DESCENDING)]),
        ]
    )
    await database[RUNS_COLLECTION].create_indexes(
        [
            IndexModel([("run_id", ASCENDING)], unique=True),
            IndexModel([("started_at", DESCENDING)]),
        ]
    )


# Kept for backwards compatibility with earlier callers.
ensure_product_indexes = ensure_indexes


# --------------------------------------------------------------------------- products


async def save_stored_product(product: StoredProduct) -> str:
    """Upsert a StoredProduct by its product_id and return the id."""
    data = product.model_dump(mode="python", by_alias=True)
    await get_database()[PRODUCTS_COLLECTION].replace_one(
        {"product_id": product.product_id}, data, upsert=True
    )
    return product.product_id


async def save_product(product: Product, product_id: str | None = None) -> str:
    """Persist a plain Product (assigning an id) and return the id."""
    stored = StoredProduct.from_product(product, product_id or new_id(), ingested_at=_now())
    return await save_stored_product(stored)


async def get_product(product_id: str) -> StoredProduct | None:
    """Return a single product by id, or None if absent."""
    doc = await get_database()[PRODUCTS_COLLECTION].find_one({"product_id": product_id})
    return _doc_to_product(doc) if doc else None


def _product_query(
    validation_status: str | None = None,
    run_id: str | None = None,
    search: str | None = None,
) -> dict[str, Any]:
    query: dict[str, Any] = {}
    if validation_status:
        query["quality.validation_status"] = validation_status
    if run_id:
        query["run_id"] = run_id
    if search:
        pattern = {"$regex": re.escape(search.strip()), "$options": "i"}
        query["$or"] = [
            {"identity.product_name": pattern},
            {"identity.manufacturer_part_number": pattern},
            {"identity.brand_name": pattern},
            {"identity.manufacturer_name": pattern},
        ]
    return query


async def list_products(
    limit: int = 50,
    skip: int = 0,
    validation_status: str | None = None,
    run_id: str | None = None,
    search: str | None = None,
) -> list[StoredProduct]:
    """List products, newest first, with optional filters."""
    cursor = (
        get_database()[PRODUCTS_COLLECTION]
        .find(_product_query(validation_status, run_id, search))
        .sort([("ingested_at", DESCENDING), ("source.source_row", ASCENDING)])
        .skip(max(0, skip))
        .limit(max(1, limit))
    )
    products: list[StoredProduct] = []
    async for doc in cursor:
        product = _doc_to_product(doc)
        if product is not None:
            products.append(product)
    return products


async def count_products(validation_status: str | None = None) -> int:
    """Count products, optionally filtered by status."""
    return int(
        await get_database()[PRODUCTS_COLLECTION].count_documents(
            _product_query(validation_status)
        )
    )


async def review_product(
    product_id: str,
    action: ReviewAction,
    note: str | None = None,
    corrections: dict[str, str] | None = None,
    reviewed_by: str | None = None,
) -> StoredProduct | None:
    """
    Record a human review decision and return the updated product.

    approve -> VALID   (identity corrections applied first; missing fields re-checked)
    reject  -> INVALID
    """
    current = await get_product(product_id)
    if current is None:
        return None

    corrections = {
        field: value.strip()
        for field, value in (corrections or {}).items()
        if field in EDITABLE_IDENTITY_FIELDS and value and value.strip()
    }
    for field, value in corrections.items():
        setattr(current.identity, field, value)

    current.review = ReviewRecord(
        action=action,
        note=note,
        previous_status=current.quality.validation_status,
        corrected_fields=corrections,
        reviewed_at=_now(),
        reviewed_by=reviewed_by,
    )
    current.quality.missing_fields = [
        f for f in REQUIRED_IDENTITY_FIELDS if not getattr(current.identity, f)
    ]
    current.quality.human_review_required = False
    current.quality.validation_status = (
        ValidationStatus.VALID if action == ReviewAction.APPROVE else ValidationStatus.INVALID
    )

    data = current.model_dump(mode="python", by_alias=True)
    data.pop("product_id")
    doc = await get_database()[PRODUCTS_COLLECTION].find_one_and_update(
        {"product_id": product_id},
        {"$set": data},
        return_document=ReturnDocument.AFTER,
    )
    return _doc_to_product(doc) if doc else None


def _doc_to_product(doc: dict[str, Any]) -> StoredProduct | None:
    doc.pop("_id", None)
    try:
        return StoredProduct.model_validate(doc)
    except Exception:  # noqa: BLE001 — skip corrupt documents rather than 500
        return None


# --------------------------------------------------------------------------- runs


async def save_run(run: dict[str, Any]) -> None:
    """Upsert a pipeline run summary (must contain ``run_id``)."""
    await get_database()[RUNS_COLLECTION].replace_one(
        {"run_id": run["run_id"]}, run, upsert=True
    )


async def list_runs(limit: int = 20) -> list[dict[str, Any]]:
    """Most recent pipeline runs, newest first."""
    cursor = (
        get_database()[RUNS_COLLECTION]
        .find({}, {"_id": 0})
        .sort("started_at", DESCENDING)
        .limit(max(1, limit))
    )
    return [doc async for doc in cursor]


# --------------------------------------------------------------------------- stats


async def compute_stats() -> dict[str, Any]:
    """
    Dashboard numbers computed from stored products (nothing hard-coded).

    - status_counts: products per validation status
    - required_field_completion: share of required identity fields present
    - uom_compliance: share of measured attributes with a recognised, valid unit
    - avg_confidence: mean product confidence score
    - review_rate: share of products that needed human review at ingest
    """
    products = get_database()[PRODUCTS_COLLECTION]
    total = int(await products.count_documents({}))

    status_counts = {status.value: 0 for status in ValidationStatus}
    # Async PyMongo: aggregate() is a coroutine that resolves to a cursor.
    status_cursor = await products.aggregate(
        [{"$group": {"_id": "$quality.validation_status", "n": {"$sum": 1}}}]
    )
    async for row in status_cursor:
        if row["_id"] in status_counts:
            status_counts[row["_id"]] = int(row["n"])

    required_present = 0
    attributes_measured = 0
    attributes_compliant = 0
    attribute_total = 0
    confidence_sum = 0.0
    confidence_n = 0
    needed_review = 0
    cursor = products.find(
        {},
        {
            "identity": 1,
            "attributes.uom": 1,
            "attributes.is_valid": 1,
            "attributes.validation_messages": 1,
            "quality.confidence_score": 1,
            "review.previous_status": 1,
            "quality.validation_status": 1,
        },
    )
    async for doc in cursor:
        identity = doc.get("identity") or {}
        required_present += sum(1 for f in REQUIRED_IDENTITY_FIELDS if identity.get(f))
        for attribute in doc.get("attributes") or []:
            attribute_total += 1
            uom_failed = any(
                str(m).startswith("UOM:") for m in attribute.get("validation_messages") or []
            )
            # "Measured" = has a unit, or should have had one and failed the check.
            if attribute.get("uom") or uom_failed:
                attributes_measured += 1
                if attribute.get("uom") and not uom_failed:
                    attributes_compliant += 1
        score = (doc.get("quality") or {}).get("confidence_score")
        if score is not None:
            confidence_sum += float(score)
            confidence_n += 1
        initial = (doc.get("review") or {}).get("previous_status") or (
            doc.get("quality") or {}
        ).get("validation_status")
        if initial in {ValidationStatus.NEEDS_REVIEW.value, ValidationStatus.WARNING.value}:
            needed_review += 1

    def pct(part: int, whole: int) -> float | None:
        return round(100 * part / whole, 1) if whole else None

    return {
        "total_products": total,
        "status_counts": status_counts,
        "pending_review": status_counts["NEEDS_REVIEW"] + status_counts["WARNING"],
        "required_field_completion_pct": pct(
            required_present, total * len(REQUIRED_IDENTITY_FIELDS)
        ),
        "uom_compliance_pct": pct(attributes_compliant, attributes_measured),
        "avg_confidence": round(confidence_sum / confidence_n, 3) if confidence_n else None,
        "avg_attributes_per_product": round(attribute_total / total, 1) if total else None,
        "review_rate_pct": pct(needed_review, total),
    }
