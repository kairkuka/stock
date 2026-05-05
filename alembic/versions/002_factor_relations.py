"""factor_relations table

Revision ID: 002
Revises: 001
Create Date: 2026-05-05 00:01:00.000000
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import UUID

revision: str = "002"
down_revision: Union[str, None] = "001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "factor_relations",
        sa.Column("id", UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("asset_symbol", sa.Text(), sa.ForeignKey("assets.symbol", ondelete="CASCADE"), nullable=False),
        sa.Column("factor_key", sa.Text(), nullable=False),
        sa.Column("relationship_type", sa.Text(), nullable=False),
        sa.Column("weight", sa.Numeric(precision=5, scale=4), nullable=False),
        sa.Column("lag_days", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("created_at", sa.TIMESTAMP(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.TIMESTAMP(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.UniqueConstraint("asset_symbol", "factor_key", name="uq_factor_relations_asset_factor"),
        sa.CheckConstraint("weight >= 0 AND weight <= 1", name="ck_factor_relations_weight_range"),
        sa.CheckConstraint(
            "relationship_type IN ('positive', 'negative', 'mixed')",
            name="ck_factor_relations_relationship_type",
        ),
    )
    op.create_index("ix_fr_asset_symbol", "factor_relations", ["asset_symbol"])
    op.create_index("ix_fr_factor_key", "factor_relations", ["factor_key"])


def downgrade() -> None:
    op.drop_table("factor_relations")
