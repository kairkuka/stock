"""
Idempotent seed for the regions table.

Uses INSERT ... ON CONFLICT DO NOTHING so re-runs are safe.
"""

import logging

from sqlalchemy import text

from app.database import AsyncSessionLocal

logger = logging.getLogger(__name__)

_REGIONS = [
    dict(region_key="global", name="Global",        description="Worldwide / no specific region"),
    dict(region_key="us",     name="United States", description="US-specific macro context"),
    dict(region_key="kz",     name="Kazakhstan",    description="Kazakhstan-specific macro context"),
    dict(region_key="cn",     name="China",         description="China-specific macro context"),
]


async def seed_regions() -> None:
    async with AsyncSessionLocal() as session:
        for r in _REGIONS:
            await session.execute(
                text("""
                    INSERT INTO regions (id, region_key, name, description)
                    VALUES (gen_random_uuid(), :region_key, :name, :description)
                    ON CONFLICT (region_key) DO NOTHING
                """),
                r,
            )
        await session.commit()
        logger.info("[seed_regions] upserted %d regions", len(_REGIONS))
