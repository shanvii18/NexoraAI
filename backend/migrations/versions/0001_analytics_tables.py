"""Create analytics tables: products, product_attributes, product_issues.

Revision ID: 0001
Revises:
Create Date: 2026-12-10
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "products",
        sa.Column("product_id", sa.String(64), primary_key=True),
        sa.Column("run_id", sa.String(64), nullable=True),
        sa.Column("source_file", sa.String(255), nullable=True),
        sa.Column("source_row", sa.Integer, nullable=True),
        sa.Column("manufacturer_name", sa.String(255), nullable=True),
        sa.Column("brand_name", sa.String(255), nullable=True),
        sa.Column("part_number", sa.String(255), nullable=True),
        sa.Column("product_name", sa.Text, nullable=True),
        sa.Column("department", sa.String(255), nullable=True),
        sa.Column("validation_status", sa.String(20), nullable=True),
        sa.Column("confidence_score", sa.Float, nullable=True),
        sa.Column("human_review_required", sa.Boolean, nullable=False),
        sa.Column("weight", sa.Float, nullable=True),
        sa.Column("weight_uom", sa.String(20), nullable=True),
        sa.Column("review_action", sa.String(20), nullable=True),
        sa.Column("reviewed_by", sa.String(255), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("ingested_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_products_validation_status", "products", ["validation_status"])

    op.create_table(
        "product_attributes",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
        sa.Column("product_id", sa.String(64), sa.ForeignKey("products.product_id", ondelete="CASCADE"), nullable=False),
        sa.Column("position", sa.Integer, nullable=False),
        sa.Column("label", sa.String(255), nullable=True),
        sa.Column("raw_value", sa.Text, nullable=True),
        sa.Column("value", sa.Text, nullable=True),
        sa.Column("normalized_value", sa.Text, nullable=True),
        sa.Column("uom", sa.String(50), nullable=True),
        sa.Column("status", sa.String(20), nullable=True),
        sa.Column("confidence", sa.Float, nullable=True),
        sa.Column("is_valid", sa.Boolean, nullable=True),
    )
    op.create_index("ix_product_attributes_product_id", "product_attributes", ["product_id"])
    op.create_index("ix_product_attributes_label", "product_attributes", ["label"])

    op.create_table(
        "product_issues",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
        sa.Column("product_id", sa.String(64), sa.ForeignKey("products.product_id", ondelete="CASCADE"), nullable=False),
        sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("detail", sa.Text, nullable=False),
    )
    op.create_index("ix_product_issues_product_id", "product_issues", ["product_id"])


def downgrade() -> None:
    op.drop_table("product_issues")
    op.drop_table("product_attributes")
    op.drop_table("products")
