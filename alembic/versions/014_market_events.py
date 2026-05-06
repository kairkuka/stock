"""014_market_events

Creates the market_events table for structured news and event context.

Revision ID: 014
Revises: 013
Create Date: 2026-05-06
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import UUID

revision: str = "014"
down_revision: Union[str, None] = "013"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "market_events",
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
        sa.Column("factor_key", sa.Text(), nullable=True),
        sa.Column("event_type", sa.Text(), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("source", sa.Text(), nullable=False),
        sa.Column("url", sa.Text(), nullable=True),
        sa.Column("sentiment", sa.Text(), nullable=False),
        sa.Column("impact_score", sa.Numeric(3, 2), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint(
            "event_type IN ('news','macro_release','central_bank','earnings',"
            "'geopolitical','supply_demand')",
            name="ck_market_events_event_type",
        ),
        sa.CheckConstraint(
            "sentiment IN ('positive','negative','neutral')",
            name="ck_market_events_sentiment",
        ),
        sa.CheckConstraint(
            "impact_score >= 0 AND impact_score <= 1",
            name="ck_market_events_impact_score",
        ),
    )
    op.create_index("ix_market_events_asset_symbol", "market_events", ["asset_symbol"])
    op.create_index("ix_market_events_factor_key", "market_events", ["factor_key"])
    op.create_index("ix_market_events_event_type", "market_events", ["event_type"])
    op.create_index("ix_market_events_sentiment", "market_events", ["sentiment"])
    op.create_index("ix_market_events_occurred_at", "market_events", ["occurred_at"])


def downgrade() -> None:
    op.drop_index("ix_market_events_occurred_at", table_name="market_events")
    op.drop_index("ix_market_events_sentiment", table_name="market_events")
    op.drop_index("ix_market_events_event_type", table_name="market_events")
    op.drop_index("ix_market_events_factor_key", table_name="market_events")
    op.drop_index("ix_market_events_asset_symbol", table_name="market_events")
    op.drop_table("market_events")
