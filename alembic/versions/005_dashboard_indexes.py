"""performance indexes for dashboard queries

Revision ID: 005
Revises: 004
Create Date: 2026-05-05 00:04:00.000000
"""
from typing import Sequence, Union

from alembic import op

revision: str = "005"
down_revision: Union[str, None] = "004"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Latest-price-per-asset query: WHERE asset_symbol = $1 ORDER BY date DESC
    op.create_index(
        "ix_prices_asset_date_desc",
        "prices",
        ["asset_symbol", op.f("date")],
        postgresql_ops={"date": "DESC"},
    )
    # Latest-explanation-per-asset query: WHERE asset_symbol = $1 ORDER BY created_at DESC
    op.create_index(
        "ix_fe_asset_created_desc",
        "forecast_explanations",
        ["asset_symbol", op.f("created_at")],
        postgresql_ops={"created_at": "DESC"},
    )


def downgrade() -> None:
    op.drop_index("ix_fe_asset_created_desc", table_name="forecast_explanations")
    op.drop_index("ix_prices_asset_date_desc", table_name="prices")
