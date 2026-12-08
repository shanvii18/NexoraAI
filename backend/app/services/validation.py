"""
Product validation and quality scoring.

Turns a freshly extracted (and unit-normalized) Product into a quality-scored,
review-flagged record. Deterministic and offline — no external calls.

Status rules (worst wins):
    NEEDS_REVIEW  a required identity field is missing
    WARNING       identity complete, but an attribute or physical
                  specification failed a UOM check
    VALID         everything passed
"""

from __future__ import annotations

from app.models.product import Product, ValidationStatus
from app.services.normalizer import physical_unit_warnings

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

    - Flags missing required identity fields (-> NEEDS_REVIEW, human review).
    - Collects attribute and physical-spec UOM problems as warnings (-> WARNING).
    - Derives a confidence score from attribute confidences when none was given.
    """
    missing = [field for field in REQUIRED_IDENTITY_FIELDS if not getattr(product.identity, field)]
    product.quality.missing_fields = missing

    uom_warnings = [
        f"{attribute.label or 'Attribute'}: {message.removeprefix('UOM: ')}"
        for attribute in product.attributes
        if attribute.is_valid is False
        for message in attribute.validation_messages
        if message.startswith("UOM:")
    ] + physical_unit_warnings(product)
    product.quality.warnings = [
        w for w in product.quality.warnings if w not in uom_warnings
    ] + uom_warnings

    confidences = [a.confidence for a in product.attributes if a.confidence is not None]
    if product.quality.confidence_score is None:
        product.quality.confidence_score = (
            round(sum(confidences) / len(confidences), 2) if confidences else 0.0
        )

    if missing:
        product.quality.validation_status = ValidationStatus.NEEDS_REVIEW
        product.quality.human_review_required = True
    elif uom_warnings:
        product.quality.validation_status = ValidationStatus.WARNING
        product.quality.human_review_required = True
    elif product.quality.validation_status is None:
        product.quality.validation_status = ValidationStatus.VALID

    return product
