"""
Product validation and quality scoring.

Turns a freshly extracted Product into a quality-scored, review-flagged
record. Deterministic and offline — no external calls.
"""

from __future__ import annotations

from app.models.product import Product, ValidationStatus

# Identity fields that must be present for a record to be considered complete.
REQUIRED_IDENTITY_FIELDS: tuple[str, ...] = (
    "manufacturer_name",
    "brand_name",
    "manufacturer_part_number",
    "product_name",
)


def validate_product(product: Product) -> Product:
    """
    Compute quality metadata for an extracted Product in place.

    - Flags missing required identity fields.
    - Derives a confidence score when one was not supplied.
    - Sets validation status to NEEDS_REVIEW when required fields are missing.
    """
    missing = [
        field
        for field in REQUIRED_IDENTITY_FIELDS
        if not getattr(product.identity, field)
    ]
    product.quality.missing_fields = missing

    if not missing:
        product.quality.human_review_required = (
            product.quality.human_review_required or False
        )
    else:
        product.quality.human_review_required = True

    confidences = [
        attribute.confidence
        for attribute in product.attributes
        if attribute.confidence is not None
    ]
    if product.quality.confidence_score is None:
        product.quality.confidence_score = (
            round(sum(confidences) / len(confidences), 2) if confidences else 0.0
        )

    if missing:
        product.quality.validation_status = ValidationStatus.NEEDS_REVIEW
    elif product.quality.validation_status is None:
        product.quality.validation_status = ValidationStatus.VALID

    return product
