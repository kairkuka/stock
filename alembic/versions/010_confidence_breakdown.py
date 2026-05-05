"""Add confidence_breakdown JSONB column to forecasts

Revision ID: 010
Revises: 009
Create Date: 2026-05-05 00:10:00.000000
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision: str = "010"
down_revision: Union[str, None] = "009"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "forecasts",
        sa.Column("confidence_breakdown", JSONB, nullable=True),
    )


def downgrade() -> None:
    op.drop_column("forecasts", "confidence_breakdown")
