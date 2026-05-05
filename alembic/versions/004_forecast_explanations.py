"""forecast_explanations table

Revision ID: 004
Revises: 003
Create Date: 2026-05-05 00:03:00.000000
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "004"
down_revision: Union[str, None] = "003"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "forecast_explanations",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("forecast_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("forecasts.id", ondelete="CASCADE"), nullable=False),
        sa.Column("asset_symbol", sa.Text(), sa.ForeignKey("assets.symbol", ondelete="CASCADE"), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("key_drivers", postgresql.JSONB(), nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("risks", postgresql.JSONB(), nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("confidence_notes", postgresql.JSONB(), nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("created_at", sa.TIMESTAMP(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.UniqueConstraint("forecast_id", name="uq_forecast_explanations_forecast_id"),
    )
    op.create_index("ix_fe_forecast_id", "forecast_explanations", ["forecast_id"])
    op.create_index("ix_fe_asset_symbol", "forecast_explanations", ["asset_symbol"])


def downgrade() -> None:
    op.drop_table("forecast_explanations")
