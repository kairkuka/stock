"""013_insights

Creates the insights table for the Auto Insight Engine.

Revision ID: 013
Revises: 012
Create Date: 2026-05-06
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB, UUID

revision: str = "013"
down_revision: Union[str, None] = "012"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "insights",
        sa.Column(
            "id",
            UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column(
            "asset_symbol",
            sa.Text(),
            sa.ForeignKey("assets.symbol", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("insight_type", sa.Text(), nullable=False),
        sa.Column("severity", sa.Text(), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("metadata", JSONB, nullable=False, server_default="{}"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint(
            "insight_type IN ('forecast_shift','confidence_drop','signal_conflict',"
            "'regime_shift','high_risk')",
            name="ck_insights_insight_type",
        ),
        sa.CheckConstraint(
            "severity IN ('low','medium','high')",
            name="ck_insights_severity",
        ),
    )
    op.create_index("ix_insights_asset_symbol", "insights", ["asset_symbol"])
    op.create_index("ix_insights_insight_type", "insights", ["insight_type"])
    op.create_index("ix_insights_severity", "insights", ["severity"])
    op.create_index("ix_insights_created_at", "insights", ["created_at"])


def downgrade() -> None:
    op.drop_index("ix_insights_created_at", table_name="insights")
    op.drop_index("ix_insights_severity", table_name="insights")
    op.drop_index("ix_insights_insight_type", table_name="insights")
    op.drop_index("ix_insights_asset_symbol", table_name="insights")
    op.drop_table("insights")
