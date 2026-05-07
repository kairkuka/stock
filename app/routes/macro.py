from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import text, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.macro_factor import MacroFactor
from app.schemas.macro_factor import MacroFactorOut, MacroOverviewItem

router = APIRouter(prefix="/macro", tags=["macro"])

_DISPLAY_ORDER = [
    "fed_rate", "us10y", "real_yields", "inflation_expectations",
    "inflation", "unemployment", "gdp_growth", "wage_growth",
]


@router.get("/regime")
async def macro_regime(db: AsyncSession = Depends(get_db)):
    """Crypto-aware macro regime classification (alias of /crypto/regime/latest)."""
    from app.services.crypto_regime_service import detect_crypto_regime  # noqa: PLC0415
    return await detect_crypto_regime(db)


@router.get("/overview", response_model=list[MacroOverviewItem])
async def get_macro_overview(db: AsyncSession = Depends(get_db)) -> list[MacroOverviewItem]:
    sql = text("""
        WITH ranked AS (
            SELECT
                factor_key,
                date,
                value::float AS value,
                source,
                ROW_NUMBER() OVER (PARTITION BY factor_key ORDER BY date DESC) AS rn
            FROM macro_factors
        ),
        latest AS (
            SELECT factor_key, value AS latest_value, date AS latest_value_date, source
            FROM ranked WHERE rn = 1
        ),
        prev AS (
            SELECT factor_key, value AS previous_value
            FROM ranked WHERE rn = 2
        )
        SELECT
            f.factor_key,
            f.name,
            f.category,
            f.unit,
            l.source,
            l.latest_value,
            l.latest_value_date,
            p.previous_value
        FROM factors f
        JOIN latest l ON f.factor_key = l.factor_key
        LEFT JOIN prev p ON f.factor_key = p.factor_key
        ORDER BY f.category, f.name
    """)

    result = await db.execute(sql)
    rows = result.mappings().all()

    items: list[MacroOverviewItem] = []
    for row in rows:
        lv = row["latest_value"]
        pv = row["previous_value"]
        change = (lv - pv) if lv is not None and pv is not None else None
        if change is None:
            trend = "flat"
        elif change > 0.001:
            trend = "up"
        elif change < -0.001:
            trend = "down"
        else:
            trend = "flat"

        items.append(MacroOverviewItem(
            factor_key=row["factor_key"],
            name=row["name"],
            category=row["category"],
            unit=row["unit"],
            source=row["source"],
            latest_value=lv,
            latest_value_date=row["latest_value_date"],
            previous_value=pv,
            change=change,
            trend=trend,
        ))

    # Sort by preferred display order, unknown keys go last
    order_index = {k: i for i, k in enumerate(_DISPLAY_ORDER)}
    items.sort(key=lambda x: order_index.get(x.factor_key, 999))
    return items


async def _get_history(
    factor: str,
    from_date: date | None,
    to_date: date | None,
    db: AsyncSession,
) -> list[MacroFactor]:
    stmt = select(MacroFactor).where(MacroFactor.factor_key == factor.lower())
    if from_date:
        stmt = stmt.where(MacroFactor.date >= from_date)
    if to_date:
        stmt = stmt.where(MacroFactor.date <= to_date)
    stmt = stmt.order_by(MacroFactor.date.asc())
    result = await db.execute(stmt)
    rows = result.scalars().all()
    if not rows:
        raise HTTPException(status_code=404, detail=f"No data found for factor '{factor}'")
    return list(rows)


@router.get("/history", response_model=list[MacroFactorOut])
async def get_macro_history(
    factor: str = Query(..., description="Factor key, e.g. fed_rate"),
    from_date: date | None = Query(None, alias="from", description="Start date YYYY-MM-DD"),
    to_date: date | None = Query(None, alias="to", description="End date YYYY-MM-DD"),
    db: AsyncSession = Depends(get_db),
) -> list[MacroFactor]:
    return await _get_history(factor, from_date, to_date, db)


@router.get("", response_model=list[MacroFactorOut])
async def get_macro(
    factor: str = Query(..., description="Factor key, e.g. fed_rate"),
    from_date: date | None = Query(None, alias="from", description="Start date YYYY-MM-DD"),
    to_date: date | None = Query(None, alias="to", description="End date YYYY-MM-DD"),
    db: AsyncSession = Depends(get_db),
) -> list[MacroFactor]:
    return await _get_history(factor, from_date, to_date, db)
