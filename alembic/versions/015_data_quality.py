"""015_data_quality

Creates the data_quality_checks table for tracking per-entity data freshness,
completeness, and reliability scores.

Revision ID: 015
Revises: 014
Create Date: 2026-05-06
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB, UUID

revision: str = "015"
down_revision: Union[str, None] = "014"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "data_quality_checks",
        sa.Column(
            "id",
            UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column("entity_type", sa.Text(), nullable=False),
        sa.Column("entity_key", sa.Text(), nullable=False),
        sa.Column("source", sa.Text(), nullable=False),
        sa.Column("freshness_score", sa.Numeric(5, 4), nullable=False),
        sa.Column("completeness_score", sa.Numeric(5, 4), nullable=False),
        sa.Column("reliability_score", sa.Numeric(5, 4), nullable=False),
        sa.Column("issues", JSONB, nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("checked_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint(
            "entity_type IN ('asset_price','macro_factor','market_event')",
            name="ck_dq_entity_type",
        ),
        sa.CheckConstraint(
            "freshness_score >= 0 AND freshness_score <= 1",
            name="ck_dq_freshness",
        ),
        sa.CheckConstraint(
            "completeness_score >= 0 AND completeness_score <= 1",
            name="ck_dq_completeness",
        ),
        sa.CheckConstraint(
            "reliability_score >= 0 AND reliability_score <= 1",
            name="ck_dq_reliability",
        ),
    )
    op.create_index("ix_dq_entity_type", "data_quality_checks", ["entity_type"])
    op.create_index("ix_dq_entity_key", "data_quality_checks", ["entity_key"])
    op.create_index("ix_dq_checked_at", "data_quality_checks", ["checked_at"])
    op.create_index(
        "ix_dq_entity_type_key",
        "data_quality_checks",
        ["entity_type", "entity_key"],
    )


def downgrade() -> None:
    op.drop_index("ix_dq_entity_type_key", table_name="data_quality_checks")
    op.drop_index("ix_dq_checked_at", table_name="data_quality_checks")
    op.drop_index("ix_dq_entity_key", table_name="data_quality_checks")
    op.drop_index("ix_dq_entity_type", table_name="data_quality_checks")
    op.drop_table("data_quality_checks")
