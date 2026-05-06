"""017_decision_notes

Creates the decision_notes table for the Decision Journal feature.
Allows users to attach observations, decisions, hypotheses, mistakes,
and reviews to assets, forecasts, and portfolios.

Revision ID: 017
Revises: 016
Create Date: 2026-05-06
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB, UUID

revision: str = "017"
down_revision: Union[str, None] = "016"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "decision_notes",
        sa.Column(
            "id",
            UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column("user_id", UUID(as_uuid=True), nullable=True),
        sa.Column(
            "asset_symbol",
            sa.Text(),
            sa.ForeignKey("assets.symbol", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "forecast_id",
            UUID(as_uuid=True),
            sa.ForeignKey("forecasts.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "portfolio_id",
            UUID(as_uuid=True),
            sa.ForeignKey("portfolios.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("scenario_payload", JSONB, nullable=True),
        sa.Column("note_type", sa.Text(), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column(
            "tags",
            JSONB,
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column("review_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint(
            "note_type IN ('observation','decision','hypothesis','mistake','review')",
            name="ck_dn_note_type",
        ),
    )
    op.create_index("ix_dn_asset_symbol",  "decision_notes", ["asset_symbol"])
    op.create_index("ix_dn_forecast_id",   "decision_notes", ["forecast_id"])
    op.create_index("ix_dn_portfolio_id",  "decision_notes", ["portfolio_id"])
    op.create_index("ix_dn_note_type",     "decision_notes", ["note_type"])
    op.create_index("ix_dn_review_at",     "decision_notes", ["review_at"])
    op.create_index("ix_dn_user_id",       "decision_notes", ["user_id"])
    op.create_index("ix_dn_created_at",    "decision_notes", ["created_at"])


def downgrade() -> None:
    op.drop_index("ix_dn_created_at",   table_name="decision_notes")
    op.drop_index("ix_dn_user_id",      table_name="decision_notes")
    op.drop_index("ix_dn_review_at",    table_name="decision_notes")
    op.drop_index("ix_dn_note_type",    table_name="decision_notes")
    op.drop_index("ix_dn_portfolio_id", table_name="decision_notes")
    op.drop_index("ix_dn_forecast_id",  table_name="decision_notes")
    op.drop_index("ix_dn_asset_symbol", table_name="decision_notes")
    op.drop_table("decision_notes")
