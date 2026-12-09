"""
Normalized NEXORA product schema.

These models define the internal data contract for product intelligence —
identity, classification, attributes, quality, and provenance — independent
of any specific supplier file layout or storage backend.
"""

from datetime import datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class AttributeStatus(StrEnum):
    """How a technical attribute value was obtained."""

    EXTRACTED = "EXTRACTED"
    INFERRED = "INFERRED"
    MISSING = "MISSING"
    CONFLICTING = "CONFLICTING"
    MANUALLY_ENTERED = "MANUALLY_ENTERED"


class ValidationStatus(StrEnum):
    """Overall validation outcome for a product record."""

    VALID = "VALID"
    WARNING = "WARNING"
    NEEDS_REVIEW = "NEEDS_REVIEW"
    INVALID = "INVALID"


class ProductAttribute(BaseModel):
    """A single technical attribute with raw, normalized, and validation metadata."""

    label: str | None = None
    raw_value: str | None = None
    value: str | None = None
    normalized_value: str | None = None
    uom: str | None = None
    status: AttributeStatus | None = None
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    evidence_ids: list[str] = Field(default_factory=list)
    is_valid: bool | None = None
    validation_messages: list[str] = Field(default_factory=list)


class ProductReference(BaseModel):
    """A URL-based asset or document reference."""

    url: str | None = None
    title: str | None = None
    reference_type: str | None = Field(default=None, alias="type")

    model_config = ConfigDict(populate_by_name=True)


class ProductQuality(BaseModel):
    """Quality and validation summary for a product record."""

    confidence_score: float | None = Field(default=None, ge=0.0, le=1.0)
    validation_status: ValidationStatus | None = None
    human_review_required: bool = False
    missing_fields: list[str] = Field(default_factory=list)
    validation_errors: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class ProductSource(BaseModel):
    """Provenance metadata describing where a product record originated."""

    source_file: str | None = None
    source_row: int | None = Field(default=None, ge=1)
    source_type: str | None = None
    source_url: str | None = None
    processed_at: datetime | None = None
    schema_version: str | None = None


class ProductIdentity(BaseModel):
    """Core product identity fields."""

    manufacturer_name: str | None = None
    brand_name: str | None = None
    manufacturer_part_number: str | None = None
    product_name: str | None = None
    trade_name: str | None = None
    alternate_part_numbers: list[str] = Field(default_factory=list)


class ProductClassification(BaseModel):
    """Taxonomy and classification codes."""

    department: str | None = None
    class_: str | None = Field(default=None, alias="class")
    fine: str | None = None
    classpath: str | None = None
    unspsc: str | None = None

    model_config = ConfigDict(populate_by_name=True)


class ProductDescriptions(BaseModel):
    """Marketing and commerce-facing descriptions."""

    mobile_description: str | None = None
    invoice_description: str | None = None
    short_description: str | None = None
    long_description: str | None = None
    retail_description: str | None = None
    marketing_description: str | None = None


class ProductFeatures(BaseModel):
    """Feature bullets and application notes."""

    features: list[str] = Field(default_factory=list)
    applications: list[str] = Field(default_factory=list)


class ProductMetadata(BaseModel):
    """Compliance, packaging, and lifecycle metadata."""

    standards_approvals: list[str] = Field(default_factory=list)
    includes: list[str] = Field(default_factory=list)
    warranty: str | None = None
    country_of_origin: str | None = None
    discontinued: bool | None = None


class ProductIdentifiers(BaseModel):
    """Standard product identifiers and part numbers."""

    upc: str | None = None
    ean: str | None = None
    gtin: str | None = None
    part_number: str | None = None


class ProductPhysicalSpecifications(BaseModel):
    """Physical dimensions and weight."""

    length: float | None = None
    length_uom: str | None = None
    width: float | None = None
    width_uom: str | None = None
    height: float | None = None
    height_uom: str | None = None
    weight: float | None = None
    weight_uom: str | None = None
    volume: float | None = None
    volume_uom: str | None = None


class ProductAssets(BaseModel):
    """URLs and documents associated with the product."""

    manufacturer_urls: list[ProductReference] = Field(default_factory=list)
    reference_urls: list[ProductReference] = Field(default_factory=list)
    product_images: list[ProductReference] = Field(default_factory=list)
    alternate_images: list[ProductReference] = Field(default_factory=list)
    sds_documents: list[ProductReference] = Field(default_factory=list)
    warranty_documents: list[ProductReference] = Field(default_factory=list)
    catalogs: list[ProductReference] = Field(default_factory=list)
    specification_sheets: list[ProductReference] = Field(default_factory=list)
    installation_manuals: list[ProductReference] = Field(default_factory=list)
    service_manuals: list[ProductReference] = Field(default_factory=list)
    user_manuals: list[ProductReference] = Field(default_factory=list)
    engineering_drawings: list[ProductReference] = Field(default_factory=list)
    compliance_documents: list[ProductReference] = Field(default_factory=list)
    technical_bulletins: list[ProductReference] = Field(default_factory=list)
    submittals: list[ProductReference] = Field(default_factory=list)
    compatibility_charts: list[ProductReference] = Field(default_factory=list)
    size_charts: list[ProductReference] = Field(default_factory=list)
    videos: list[ProductReference] = Field(default_factory=list)


class Product(BaseModel):
    """
    Normalized NEXORA product record.

    Combines identity, classification, descriptions, dynamic attributes,
    quality metadata, and provenance into a single internal schema.
    """

    identity: ProductIdentity = Field(default_factory=ProductIdentity)
    classification: ProductClassification = Field(default_factory=ProductClassification)
    descriptions: ProductDescriptions = Field(default_factory=ProductDescriptions)
    features: ProductFeatures = Field(default_factory=ProductFeatures)
    attributes: list[ProductAttribute] = Field(default_factory=list)
    metadata: ProductMetadata = Field(default_factory=ProductMetadata)
    identifiers: ProductIdentifiers = Field(default_factory=ProductIdentifiers)
    physical_specifications: ProductPhysicalSpecifications = Field(
        default_factory=ProductPhysicalSpecifications
    )
    assets: ProductAssets = Field(default_factory=ProductAssets)
    quality: ProductQuality = Field(default_factory=ProductQuality)
    source: ProductSource = Field(default_factory=ProductSource)

    model_config = ConfigDict(populate_by_name=True)


class ReviewAction(StrEnum):
    """Decision a human reviewer made on a flagged product."""

    APPROVE = "approve"
    REJECT = "reject"


class ReviewRecord(BaseModel):
    """Audit trail for a human review decision."""

    action: ReviewAction
    note: str | None = None
    previous_status: ValidationStatus | None = None
    corrected_fields: dict[str, str] = Field(default_factory=dict)
    reviewed_at: datetime
    # Email of the signed-in reviewer; None when authentication is off.
    reviewed_by: str | None = None


class StoredProduct(Product):
    """
    A Product that has been persisted and therefore has a stable ``product_id``.

    Kept separate from ``Product`` on purpose: ``Product`` is also the JSON
    schema sent to Gemini, and the model must never invent a database ID,
    a review decision, or the original source row.
    """

    product_id: str
    run_id: str | None = None
    ingested_at: datetime | None = None
    # The supplier row exactly as uploaded — the "before" in before/after,
    # and the evidence every extracted value can be traced back to.
    raw_source: dict[str, Any] = Field(default_factory=dict)
    review: ReviewRecord | None = None

    @classmethod
    def from_product(
        cls,
        product: Product,
        product_id: str,
        *,
        raw_source: dict[str, Any] | None = None,
        run_id: str | None = None,
        ingested_at: datetime | None = None,
    ) -> "StoredProduct":
        """Attach storage metadata to an extracted Product."""
        data = product.model_dump(mode="python", by_alias=True)
        data.update(
            product_id=product_id,
            raw_source=raw_source or {},
            run_id=run_id,
            ingested_at=ingested_at,
        )
        return cls.model_validate(data)
