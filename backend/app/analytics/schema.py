"""
SQL schema for analytics (SQLAlchemy Core).

Three tables, one row per product, per extracted attribute and per quality
issue. The Alembic migration in ``migrations/versions`` creates exactly this
schema; ``tests/validate_analytics.py`` checks that the two never drift.
"""

from __future__ import annotations

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    MetaData,
    String,
    Table,
    Text,
)

metadata = MetaData()

products = Table(
    "products",
    metadata,
    Column("product_id", String(64), primary_key=True),
    Column("run_id", String(64), nullable=True),
    Column("source_file", String(255), nullable=True),
    Column("source_row", Integer, nullable=True),
    Column("manufacturer_name", String(255), nullable=True),
    Column("brand_name", String(255), nullable=True),
    Column("part_number", String(255), nullable=True),
    Column("product_name", Text, nullable=True),
    Column("department", String(255), nullable=True),
    Column("validation_status", String(20), nullable=True, index=True),
    Column("confidence_score", Float, nullable=True),
    Column("human_review_required", Boolean, nullable=False, default=False),
    Column("weight", Float, nullable=True),
    Column("weight_uom", String(20), nullable=True),
    Column("review_action", String(20), nullable=True),
    Column("reviewed_by", String(255), nullable=True),
    Column("reviewed_at", DateTime(timezone=True), nullable=True),
    Column("ingested_at", DateTime(timezone=True), nullable=True),
)

product_attributes = Table(
    "product_attributes",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("product_id", String(64), ForeignKey("products.product_id", ondelete="CASCADE"), nullable=False, index=True),
    Column("position", Integer, nullable=False),
    Column("label", String(255), nullable=True, index=True),
    # Standardized label (app.services.vocabulary); added in migration 0002.
    Column("canonical_label", String(255), nullable=True, index=True),
    Column("raw_value", Text, nullable=True),
    Column("value", Text, nullable=True),
    Column("normalized_value", Text, nullable=True),
    Column("uom", String(50), nullable=True),
    Column("status", String(20), nullable=True),
    Column("confidence", Float, nullable=True),
    Column("is_valid", Boolean, nullable=True),
)

# kind is one of: missing_field, error, warning
product_issues = Table(
    "product_issues",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("product_id", String(64), ForeignKey("products.product_id", ondelete="CASCADE"), nullable=False, index=True),
    Column("kind", String(20), nullable=False),
    Column("detail", Text, nullable=False),
)

ISSUE_KINDS = ("missing_field", "error", "warning")
