"""016_forecast_components

Creates the forecast_components table for the consensus forecast layer.
Each forecast row gets 5 component rows (momentum, factor, regime,
events, data_quality) that are combined into a consensus direction.

Revision ID: 016
Revises: 015
Create Date: 2026-05-06
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB, UUID

revision: str = "016"
down_revision: Union[str, None] = "015"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "forecast_components",
        sa.Column(
            "id",
            UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column(
            "forecast_id",
            UUID(as_uuid=True),
            sa.ForeignKey("forecasts.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("component_type", sa.Text(), nullable=False),
        sa.Column("direction", sa.Text(), nullable=False),
        sa.Column("probability", sa.Numeric(5, 4), nullable=False),
        sa.Column("confidence", sa.Numeric(5, 4), nullable=False),
        sa.Column("weight", sa.Numeric(5, 4), nullable=False),
        sa.Column(
            "metadata",
            JSONB,
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint(
            "component_type IN ('momentum','factor','regime','events','data_quality')",
            name="ck_fc_component_type",
        ),
        sa.CheckConstraint(
            "direction IN ('up','down','neutral')",
            name="ck_fc_direction",
        ),
        sa.CheckConstraint(
            "probability >= 0 AND probability <= 1",
            name="ck_fc_probability",
        ),
        sa.CheckConstraint(
            "confidence >= 0 AND confidence <= 1",
            name="ck_fc_confidence",
        ),
        sa.CheckConstraint(
            "weight >= 0 AND weight <= 1",
            name="ck_fc_weight",
        ),
    )
    op.create_index("ix_fc_forecast_id", "forecast_components", ["forecast_id"])
    op.create_index("ix_fc_component_type", "forecast_components", ["component_type"])


def downgrade() -> None:
    op.drop_index("ix_fc_component_type", table_name="forecast_components")
    op.drop_index("ix_fc_forecast_id", table_name="forecast_components")
    op.drop_table("forecast_components")
