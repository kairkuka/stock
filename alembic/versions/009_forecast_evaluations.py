"""forecast backtesting evaluations table

Revision ID: 009
Revises: 008
Create Date: 2026-05-05 00:09:00.000000
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import UUID

revision: str = "009"
down_revision: Union[str, None] = "008"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_DIRECTIONS = "'up','down','neutral'"


def upgrade() -> None:
    op.create_table(
        "forecast_evaluations",
        sa.Column("id", UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("forecast_id", UUID(as_uuid=True),
                  sa.ForeignKey("forecasts.id", ondelete="CASCADE"),
                  nullable=False, unique=True),
        sa.Column("asset_symbol", sa.Text(),
                  sa.ForeignKey("assets.symbol", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("horizon_days", sa.Integer(), nullable=False),
        sa.Column("forecast_direction", sa.Text(), nullable=False),
        sa.Column("actual_direction", sa.Text(), nullable=True),
        sa.Column("direction_correct", sa.Boolean(), nullable=True),
        sa.Column("base_price", sa.Numeric(20, 8), nullable=True),
        sa.Column("actual_price", sa.Numeric(20, 8), nullable=True),
        sa.Column("actual_return_pct", sa.Numeric(10, 6), nullable=True),
        sa.Column("predicted_min_price", sa.Numeric(20, 8), nullable=True),
        sa.Column("predicted_max_price", sa.Numeric(20, 8), nullable=True),
        sa.Column("range_hit", sa.Boolean(), nullable=True),
        sa.Column("probability", sa.Numeric(5, 4), nullable=False),
        sa.Column("confidence", sa.Numeric(5, 4), nullable=False),
        sa.Column("evaluated_at", sa.DateTime(timezone=True),
                  server_default=sa.func.now(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True),
                  server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint(f"forecast_direction IN ({_DIRECTIONS})", name="ck_fe_forecast_direction"),
        sa.CheckConstraint(f"actual_direction IN ({_DIRECTIONS})",   name="ck_fe_actual_direction"),
    )
    op.create_index("ix_feval_asset_symbol",     "forecast_evaluations", ["asset_symbol"])
    op.create_index("ix_feval_horizon_days",     "forecast_evaluations", ["horizon_days"])
    op.create_index("ix_feval_evaluated_at",     "forecast_evaluations", ["evaluated_at"])
    op.create_index("ix_feval_direction_correct","forecast_evaluations", ["direction_correct"])


def downgrade() -> None:
    op.drop_index("ix_feval_direction_correct", table_name="forecast_evaluations")
    op.drop_index("ix_feval_evaluated_at",      table_name="forecast_evaluations")
    op.drop_index("ix_feval_horizon_days",      table_name="forecast_evaluations")
    op.drop_index("ix_feval_asset_symbol",      table_name="forecast_evaluations")
    op.drop_table("forecast_evaluations")
