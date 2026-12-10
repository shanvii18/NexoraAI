"""Add product_attributes.canonical_label (controlled vocabulary).

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-10
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("product_attributes") as batch:
        batch.add_column(sa.Column("canonical_label", sa.String(255), nullable=True))
        batch.create_index("ix_product_attributes_canonical_label", ["canonical_label"])


def downgrade() -> None:
    with op.batch_alter_table("product_attributes") as batch:
        batch.drop_index("ix_product_attributes_canonical_label")
        batch.drop_column("canonical_label")
