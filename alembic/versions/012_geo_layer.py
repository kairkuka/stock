"""012_geo_layer

Adds geo-aware context:
  - regions table (global / us / kz / cn)
  - factors.region_key          nullable FK → regions.region_key (null = global)
  - factor_relations.region_key NOT NULL DEFAULT 'global'; unique constraint updated
  - forecasts.region_key        NOT NULL DEFAULT 'global'

Revision ID: 012
Revises: 011
Create Date: 2026-05-05
"""

from alembic import op
import sqlalchemy as sa

revision = "012"
down_revision = "011"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # 1. regions table
    op.create_table(
        "regions",
        sa.Column("id", sa.dialects.postgresql.UUID(as_uuid=True),
                  server_default=sa.text("gen_random_uuid()"), primary_key=True),
        sa.Column("region_key", sa.Text, nullable=False),
        sa.Column("name", sa.Text, nullable=False),
        sa.Column("description", sa.Text, nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True),
                  server_default=sa.text("now()"), nullable=False),
        sa.UniqueConstraint("region_key", name="uq_regions_region_key"),
    )
    op.create_index("ix_regions_region_key", "regions", ["region_key"])

    # 2. Seed four base regions
    op.execute(sa.text("""
        INSERT INTO regions (region_key, name, description) VALUES
            ('global', 'Global',        'Worldwide / no specific region'),
            ('us',     'United States', 'US-specific macro context'),
            ('kz',     'Kazakhstan',    'Kazakhstan-specific macro context'),
            ('cn',     'China',         'China-specific macro context')
    """))

    # 3. factors.region_key — nullable (null means global)
    op.add_column(
        "factors",
        sa.Column("region_key", sa.Text, sa.ForeignKey("regions.region_key"), nullable=True),
    )
    op.create_index("ix_factors_region_key", "factors", ["region_key"])

    # 4. factor_relations.region_key — NOT NULL default 'global'
    op.add_column(
        "factor_relations",
        sa.Column("region_key", sa.Text,
                  sa.ForeignKey("regions.region_key"),
                  nullable=False,
                  server_default="global"),
    )
    op.create_index("ix_factor_relations_region_key", "factor_relations", ["region_key"])

    # Drop the old (asset_symbol, factor_key) unique constraint and replace with
    # (asset_symbol, factor_key, region_key) so global + per-region rows coexist.
    op.drop_constraint("uq_factor_relations_asset_factor", "factor_relations", type_="unique")
    op.create_unique_constraint(
        "uq_factor_relations_asset_factor_region",
        "factor_relations",
        ["asset_symbol", "factor_key", "region_key"],
    )

    # 5. forecasts.region_key — NOT NULL default 'global'
    op.add_column(
        "forecasts",
        sa.Column("region_key", sa.Text, nullable=False, server_default="global"),
    )
    op.create_index("ix_forecasts_region_key", "forecasts", ["region_key"])


def downgrade() -> None:
    op.drop_index("ix_forecasts_region_key", "forecasts")
    op.drop_column("forecasts", "region_key")

    op.drop_constraint("uq_factor_relations_asset_factor_region", "factor_relations", type_="unique")
    op.create_unique_constraint(
        "uq_factor_relations_asset_factor",
        "factor_relations",
        ["asset_symbol", "factor_key"],
    )
    op.drop_index("ix_factor_relations_region_key", "factor_relations")
    op.drop_column("factor_relations", "region_key")

    op.drop_index("ix_factors_region_key", "factors")
    op.drop_column("factors", "region_key")

    op.drop_index("ix_regions_region_key", "regions")
    op.drop_table("regions")
