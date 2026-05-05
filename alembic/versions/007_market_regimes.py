"""market regime detection table + regime key on forecasts

Revision ID: 007
Revises: 006
Create Date: 2026-05-05 00:07:00.000000
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB, UUID

revision: str = "007"
down_revision: Union[str, None] = "006"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_VALID_REGIMES = "('risk_on','risk_off','inflationary','recessionary','crisis','neutral')"


def upgrade() -> None:
    op.create_table(
        "market_regimes",
        sa.Column("id", UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("regime_key", sa.Text(), nullable=False),
        sa.Column("label", sa.Text(), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("detected_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("confidence", sa.Numeric(5, 4), nullable=False),
        sa.Column("signals", JSONB, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint(f"regime_key IN {_VALID_REGIMES}", name="ck_market_regimes_regime_key"),
        sa.CheckConstraint("confidence >= 0 AND confidence <= 1", name="ck_market_regimes_confidence"),
    )
    op.create_index("ix_market_regimes_detected_at", "market_regimes", ["detected_at"])
    op.create_index("ix_market_regimes_regime_key",  "market_regimes", ["regime_key"])

    # Nullable — older forecasts pre-date regime detection
    op.add_column("forecasts", sa.Column("market_regime_key", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("forecasts", "market_regime_key")
    op.drop_index("ix_market_regimes_regime_key",  table_name="market_regimes")
    op.drop_index("ix_market_regimes_detected_at", table_name="market_regimes")
    op.drop_table("market_regimes")
