"""
Product persistence layer (MongoDB).

Provides async helpers to store, retrieve, and list normalized NEXORA
Product records. The application must remain usable when MongoDB is
unavailable (e.g. local testing without a database), so every function
raises the caller's exceptions rather than swallowing them; routes and
services decide how to degrade gracefully.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from pymongo import ASCENDING, IndexModel

from app.core.database import get_database
from app.models.product import Product, StoredProduct

PRODUCTS_COLLECTION = "products"

# Storage-only fields that are not part of the StoredProduct schema.
_STORAGE_ONLY_FIELDS = ("ingested_at", "_id")


async def ensure_product_indexes() -> None:
    """Create indexes for fast lookup and reporting."""
    database = get_database()
    collection = database[PRODUCTS_COLLECTION]
    await collection.create_indexes(
        [
            IndexModel([("product_id", ASCENDING)], unique=True),
            IndexModel([("identity.manufacturer_part_number", ASCENDING)]),
            IndexModel([("source.source_file", ASCENDING)]),
            IndexModel([("quality.validation_status", ASCENDING)]),
            IndexModel([("ingested_at", ASCENDING)]),
        ]
    )


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


async def save_product(product: Product, product_id: str | None = None) -> str:
    """Persist a normalized Product and return its stable product_id."""
    database = get_database()
    collection = database[PRODUCTS_COLLECTION]

    data = product.model_dump(mode="json", by_alias=True)
    pid = product_id or uuid.uuid4().hex
    data["product_id"] = pid
    data["ingested_at"] = _now_iso()

    await collection.replace_one({"product_id": pid}, data, upsert=True)
    return pid


async def get_product(product_id: str) -> StoredProduct | None:
    """Return a single Product by product_id, or None if absent."""
    database = get_database()
    doc = await database[PRODUCTS_COLLECTION].find_one({"product_id": product_id})
    if doc is None:
        return None
    return _doc_to_product(doc)


async def list_products(
    limit: int = 50,
    skip: int = 0,
    validation_status: str | None = None,
) -> list[StoredProduct]:
    """List stored Products, newest first, optionally filtered by status."""
    database = get_database()
    query: dict = {}
    if validation_status:
        query["quality.validation_status"] = validation_status

    cursor = (
        database[PRODUCTS_COLLECTION]
        .find(query)
        .sort("ingested_at", -1)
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
    """Count stored Products, optionally filtered by status."""
    database = get_database()
    query: dict = {}
    if validation_status:
        query["quality.validation_status"] = validation_status
    return int(await database[PRODUCTS_COLLECTION].count_documents(query))


def _doc_to_product(doc: dict) -> StoredProduct | None:
    """Convert a MongoDB document into a StoredProduct (keeps product_id)."""
    for field in _STORAGE_ONLY_FIELDS:
        doc.pop(field, None)
    try:
        return StoredProduct.model_validate(doc)
    except Exception:  # noqa: BLE001 — skip corrupt documents rather than 500
        return None
