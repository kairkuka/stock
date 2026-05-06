"""018_actions

Creates the actions table for the Action Engine feature.
Stores deterministic, trigger-based recommendations derived from
forecasts, portfolio analysis, and market regime state.

Revision ID: 018
Revises: 017
Create Date: 2026-05-06
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB, UUID

revision: str = "018"
down_revision: Union[str, None] = "017"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "actions",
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
        sa.Column(
            "portfolio_id",
            UUID(as_uuid=True),
            sa.ForeignKey("portfolios.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("action_type", sa.Text(), nullable=False),
        sa.Column("priority", sa.Text(), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("rationale", JSONB, nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint(
            "action_type IN ('reduce','increase','hedge','wait','review')",
            name="ck_actions_action_type",
        ),
        sa.CheckConstraint(
            "priority IN ('low','medium','high')",
            name="ck_actions_priority",
        ),
    )
    op.create_index("ix_actions_asset_symbol",  "actions", ["asset_symbol"])
    op.create_index("ix_actions_portfolio_id",  "actions", ["portfolio_id"])
    op.create_index("ix_actions_action_type",   "actions", ["action_type"])
    op.create_index("ix_actions_priority",      "actions", ["priority"])
    op.create_index("ix_actions_created_at",    "actions", ["created_at"])


def downgrade() -> None:
    op.drop_index("ix_actions_created_at",  table_name="actions")
    op.drop_index("ix_actions_priority",    table_name="actions")
    op.drop_index("ix_actions_action_type", table_name="actions")
    op.drop_index("ix_actions_portfolio_id", table_name="actions")
    op.drop_index("ix_actions_asset_symbol", table_name="actions")
    op.drop_table("actions")
