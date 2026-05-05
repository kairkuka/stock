"""factor library table

Revision ID: 006
Revises: 005
Create Date: 2026-05-05 00:06:00.000000
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import UUID

revision: str = "006"
down_revision: Union[str, None] = "005"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "factors",
        sa.Column("id", UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("factor_key", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("category", sa.Text(), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("unit", sa.Text(), nullable=True),
        sa.Column("source", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("factor_key", name="uq_factors_factor_key"),
        sa.CheckConstraint(
            "category IN ('rates','inflation','fx','commodities','sentiment','growth','labor','liquidity','risk')",
            name="ck_factors_category",
        ),
    )
    op.create_index("ix_factors_factor_key", "factors", ["factor_key"])
    op.create_index("ix_factors_category",   "factors", ["category"])


def downgrade() -> None:
    op.drop_index("ix_factors_category",   table_name="factors")
    op.drop_index("ix_factors_factor_key", table_name="factors")
    op.drop_table("factors")
