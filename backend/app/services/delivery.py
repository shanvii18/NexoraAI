"""
Expected delivery / output format.

Transforms normalized NEXORA Product records into a flat, commerce-ready
delivery table suitable for CSV export.

NOTE: The exact "Unihack_ Expected Output - Delivery Format.csv" was not
present in the repository at implementation time. This delivery schema is
derived from the canonical NEXORA `Product` model so it stays consistent
with the rest of the pipeline. If the official delivery template is
provided later, adjust `DELIVERY_COLUMNS` and `product_to_delivery_row`
to match its column order and naming.
"""

from __future__ import annotations

import csv
import io
import json
from typing import Any

from app.models.product import Product

# Stable, ordered column list for the delivery CSV.
DELIVERY_COLUMNS: list[str] = [
    "product_id",
    "manufacturer_name",
    "brand_name",
    "manufacturer_part_number",
    "product_name",
    "trade_name",
    "upc",
    "ean",
    "gtin",
    "part_number",
    "department",
    "class",
    "fine",
    "classpath",
    "unspsc",
    "short_description",
    "long_description",
    "marketing_description",
    "mobile_description",
    "invoice_description",
    "retail_description",
    "confidence_score",
    "validation_status",
    "human_review_required",
    "attribute_count",
    "attributes",
    "source_file",
    "source_row",
    "processed_at",
]


def _attr_to_dict(attribute: Any) -> dict[str, Any]:
    return {
        "label": attribute.label,
        "value": attribute.value,
        "normalized_value": attribute.normalized_value,
        "uom": attribute.uom,
        "status": getattr(attribute.status, "value", attribute.status),
        "confidence": attribute.confidence,
    }


def product_to_delivery_row(product: Product) -> dict[str, Any]:
    """Flatten a Product into a single delivery-format row."""
    identity = product.identity
    classification = product.classification
    descriptions = product.descriptions
    identifiers = product.identifiers
    quality = product.quality
    source = product.source

    attributes_payload = json.dumps(
        [_attr_to_dict(attr) for attr in product.attributes],
        ensure_ascii=False,
    )

    return {
        "product_id": getattr(product, "product_id", None),
        "manufacturer_name": identity.manufacturer_name,
        "brand_name": identity.brand_name,
        "manufacturer_part_number": identity.manufacturer_part_number,
        "product_name": identity.product_name,
        "trade_name": identity.trade_name,
        "upc": identifiers.upc,
        "ean": identifiers.ean,
        "gtin": identifiers.gtin,
        "part_number": identifiers.part_number,
        "department": classification.department,
        "class": classification.class_,
        "fine": classification.fine,
        "classpath": classification.classpath,
        "unspsc": classification.unspsc,
        "short_description": descriptions.short_description,
        "long_description": descriptions.long_description,
        "marketing_description": descriptions.marketing_description,
        "mobile_description": descriptions.mobile_description,
        "invoice_description": descriptions.invoice_description,
        "retail_description": descriptions.retail_description,
        "confidence_score": quality.confidence_score,
        "validation_status": getattr(quality.validation_status, "value", quality.validation_status),
        "human_review_required": quality.human_review_required,
        "attribute_count": len(product.attributes),
        "attributes": attributes_payload,
        "source_file": source.source_file,
        "source_row": source.source_row,
        "processed_at": source.processed_at.isoformat() if source.processed_at else None,
    }


def products_to_delivery_csv(products: list[Product]) -> str:
    """Serialize products into a delivery-format CSV string."""
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=DELIVERY_COLUMNS, extrasaction="ignore")
    writer.writeheader()
    for product in products:
        row = product_to_delivery_row(product)
        clean_row = {
            key: ("" if value is None else value) for key, value in row.items()
        }
        writer.writerow(clean_row)
    return buffer.getvalue()


def write_delivery_csv(products: list[Product], path: str) -> None:
    """Write products to a delivery CSV file at the given path."""
    with open(path, "w", encoding="utf-8", newline="") as handle:
        handle.write(products_to_delivery_csv(products))
