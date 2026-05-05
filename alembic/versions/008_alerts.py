"""smart alerts table

Revision ID: 008
Revises: 007
Create Date: 2026-05-05 00:08:00.000000
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB, UUID

revision: str = "008"
down_revision: Union[str, None] = "007"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_ALERT_TYPES = (
    "'forecast_probability_change','forecast_direction_change',"
    "'confidence_drop','market_regime_change','factor_spike','high_risk'"
)
_SEVERITIES = "'low','medium','high','critical'"


def upgrade() -> None:
    op.create_table(
        "alerts",
        sa.Column("id", UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("asset_symbol", sa.Text(), sa.ForeignKey("assets.symbol", ondelete="SET NULL"), nullable=True),
        sa.Column("alert_type", sa.Text(), nullable=False),
        sa.Column("severity", sa.Text(), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("metadata", JSONB, nullable=False, server_default=sa.text("'{}'")),
        sa.Column("triggered_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("is_read", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint(f"alert_type IN ({_ALERT_TYPES})", name="ck_alerts_alert_type"),
        sa.CheckConstraint(f"severity IN ({_SEVERITIES})", name="ck_alerts_severity"),
    )
    # Query patterns: newest unread alerts, filter by asset/severity
    op.create_index("ix_alerts_triggered_at",  "alerts", ["triggered_at"])
    op.create_index("ix_alerts_asset_symbol",  "alerts", ["asset_symbol"])
    op.create_index("ix_alerts_is_read",       "alerts", ["is_read"])
    op.create_index("ix_alerts_severity",      "alerts", ["severity"])
    # JSONB index for fast dedup_key lookups
    op.execute(
        "CREATE INDEX ix_alerts_dedup_key ON alerts ((metadata->>'dedup_key'))"
    )


def downgrade() -> None:
    op.drop_index("ix_alerts_dedup_key",     table_name="alerts")
    op.drop_index("ix_alerts_severity",      table_name="alerts")
    op.drop_index("ix_alerts_is_read",       table_name="alerts")
    op.drop_index("ix_alerts_asset_symbol",  table_name="alerts")
    op.drop_index("ix_alerts_triggered_at",  table_name="alerts")
    op.drop_table("alerts")
