"""forecasts table

Revision ID: 003
Revises: 002
Create Date: 2026-05-05 00:02:00.000000
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import UUID

revision: str = "003"
down_revision: Union[str, None] = "002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "forecasts",
        sa.Column("id", UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("asset_symbol", sa.Text(), sa.ForeignKey("assets.symbol", ondelete="CASCADE"), nullable=False),
        sa.Column("horizon_days", sa.Integer(), nullable=False),
        sa.Column("direction", sa.Text(), nullable=False),
        sa.Column("probability", sa.Numeric(5, 4), nullable=False),
        sa.Column("confidence", sa.Numeric(5, 4), nullable=False),
        sa.Column("expected_min_price", sa.Numeric(20, 8), nullable=True),
        sa.Column("expected_max_price", sa.Numeric(20, 8), nullable=True),
        sa.Column("base_price", sa.Numeric(20, 8), nullable=True),
        sa.Column("generated_at", sa.TIMESTAMP(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("created_at", sa.TIMESTAMP(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("direction IN ('up', 'down', 'neutral')", name="ck_forecasts_direction"),
        sa.CheckConstraint("probability >= 0 AND probability <= 1", name="ck_forecasts_probability"),
        sa.CheckConstraint("confidence >= 0 AND confidence <= 1", name="ck_forecasts_confidence"),
        sa.CheckConstraint("horizon_days IN (7, 30, 90)", name="ck_forecasts_horizon_days"),
    )
    op.create_index("ix_forecasts_asset_symbol", "forecasts", ["asset_symbol"])
    op.create_index("ix_forecasts_generated_at", "forecasts", ["generated_at"])
    op.create_index(
        "ix_forecasts_asset_horizon",
        "forecasts",
        ["asset_symbol", "horizon_days", "generated_at"],
    )


def downgrade() -> None:
    op.drop_table("forecasts")
