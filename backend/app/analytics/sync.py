"""
Copy enriched products from MongoDB into the analytics tables.

The sync is idempotent: re-syncing a product replaces its rows (delete then
insert, in one transaction), so it can run after every pipeline run or on a
schedule without creating duplicates.

Run from the backend directory (after ``alembic upgrade head``):
    python -m app.analytics.sync
"""

from __future__ import annotations

import logging
from collections.abc import Iterable, Mapping
from datetime import datetime
from typing import Any

from sqlalchemy import Engine, create_engine, delete, func, select

from app.analytics.schema import product_attributes, product_issues, products
from app.services.vocabulary import canonical_label

logger = logging.getLogger("nexora.analytics")

BATCH = 500


def _text(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _float(value: Any) -> float | None:
    try:
        return float(value) if value is not None else None
    except (TypeError, ValueError):
        return None


def _datetime(value: Any) -> datetime | None:
    if isinstance(value, datetime):
        return value
    if isinstance(value, str) and value:
        try:
            return datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return None
    return None


def flatten(product: Mapping[str, Any]) -> tuple[dict[str, Any], list[dict[str, Any]], list[dict[str, Any]]]:
    """One stored product document -> (product row, attribute rows, issue rows)."""
    product_id = str(product["product_id"])
    identity = product.get("identity") or {}
    quality = product.get("quality") or {}
    source = product.get("source") or {}
    classification = product.get("classification") or {}
    physical = product.get("physical_specifications") or {}
    identifiers = product.get("identifiers") or {}
    review = product.get("review") or {}

    row = {
        "product_id": product_id,
        "run_id": _text(product.get("run_id")),
        "source_file": _text(source.get("source_file")),
        "source_row": source.get("source_row"),
        "manufacturer_name": _text(identity.get("manufacturer_name")),
        "brand_name": _text(identity.get("brand_name")),
        "part_number": _text(identity.get("manufacturer_part_number") or identifiers.get("part_number")),
        "product_name": _text(identity.get("product_name")),
        "department": _text(classification.get("department")),
        "validation_status": _text(quality.get("validation_status")),
        "confidence_score": _float(quality.get("confidence_score")),
        "human_review_required": bool(quality.get("human_review_required")),
        "weight": _float(physical.get("weight")),
        "weight_uom": _text(physical.get("weight_uom")),
        "review_action": _text(review.get("action")),
        "reviewed_by": _text(review.get("reviewed_by")),
        "reviewed_at": _datetime(review.get("reviewed_at")),
        "ingested_at": _datetime(product.get("ingested_at")),
    }
    attributes = [
        {
            "product_id": product_id,
            "position": position,
            "label": _text(attr.get("label")),
            "canonical_label": canonical_label(_text(attr.get("label"))),
            "raw_value": _text(attr.get("raw_value")),
            "value": _text(attr.get("value")),
            "normalized_value": _text(attr.get("normalized_value")),
            "uom": _text(attr.get("uom")),
            "status": _text(attr.get("status")),
            "confidence": _float(attr.get("confidence")),
            "is_valid": attr.get("is_valid"),
        }
        for position, attr in enumerate(product.get("attributes") or [])
    ]
    issues = [
        {"product_id": product_id, "kind": kind, "detail": str(detail)}
        for kind, key in (("missing_field", "missing_fields"), ("error", "validation_errors"), ("warning", "warnings"))
        for detail in quality.get(key) or []
        if str(detail).strip()
    ]
    return row, attributes, issues


def sync_products(engine: Engine, documents: Iterable[Mapping[str, Any]]) -> int:
    """Upsert products and their child rows. Returns the number of products written."""
    written = 0
    batch: list[Mapping[str, Any]] = []
    for document in documents:
        batch.append(document)
        if len(batch) >= BATCH:
            written += _write_batch(engine, batch)
            batch = []
    if batch:
        written += _write_batch(engine, batch)
    return written


def _write_batch(engine: Engine, documents: list[Mapping[str, Any]]) -> int:
    rows, attributes, issues = [], [], []
    for document in documents:
        row, attrs, probs = flatten(document)
        rows.append(row)
        attributes.extend(attrs)
        issues.extend(probs)
    ids = [row["product_id"] for row in rows]
    with engine.begin() as conn:
        # Children first: SQLite does not enforce ON DELETE CASCADE by default.
        conn.execute(delete(product_attributes).where(product_attributes.c.product_id.in_(ids)))
        conn.execute(delete(product_issues).where(product_issues.c.product_id.in_(ids)))
        conn.execute(delete(products).where(products.c.product_id.in_(ids)))
        conn.execute(products.insert(), rows)
        if attributes:
            conn.execute(product_attributes.insert(), attributes)
        if issues:
            conn.execute(product_issues.insert(), issues)
    return len(rows)


def table_counts(engine: Engine) -> dict[str, int]:
    with engine.connect() as conn:
        return {
            table.name: conn.execute(select(func.count()).select_from(table)).scalar_one()
            for table in (products, product_attributes, product_issues)
        }


def main() -> None:
    from pymongo import MongoClient

    from app.core.config import settings
    from app.services.repository import PRODUCTS_COLLECTION

    if not settings.analytics_database_url:
        raise SystemExit("Set ANALYTICS_DATABASE_URL, e.g. postgresql+psycopg://nexora:nexora@localhost:5432/nexora")
    logging.basicConfig(level=logging.INFO)
    engine = create_engine(settings.analytics_database_url)
    collection = MongoClient(settings.mongodb_uri)[settings.mongodb_database][PRODUCTS_COLLECTION]
    written = sync_products(engine, collection.find({}, {"_id": 0}))
    logger.info("Synced %d products: %s", written, table_counts(engine))


if __name__ == "__main__":
    main()
