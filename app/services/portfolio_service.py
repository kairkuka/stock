"""
Portfolio management and risk analysis service.

Public API
----------
seed_default_user(session)       — idempotent; call on startup
create_portfolio(session, name)
list_portfolios(session)
get_portfolio(session, id)
add_position(session, portfolio_id, symbol, qty, avg_price)
update_position(session, position_id, qty?, avg_price?)
delete_position(session, position_id)
analyze_portfolio(session, portfolio_id)   → PortfolioAnalysisOut dict

Risk model
----------
Position risk is driven by asset class:
  crypto → high  |  commodity / index → medium  |  fx / macro → low

Portfolio risk starts at "low" and is escalated by four independent checks:
  1. Concentration:  any single position > 40% of portfolio  → high
  2. Crypto weight:  > 50% → high  |  25–50% → at-least medium
  3. Forecast:       more bearish than bullish → at-least medium
  4. Confidence:     average confidence < 50% → at-least medium
"""

import logging
import uuid
from decimal import Decimal
from typing import Any

from sqlalchemy import func, select, text
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.asset import Asset
from app.models.forecast import Forecast
from app.models.portfolio import Portfolio
from app.models.portfolio_position import PortfolioPosition
from app.models.price import Price
from app.models.user import User

logger = logging.getLogger(__name__)

# Fixed UUID so it survives restarts and re-seeds.
SEED_USER_ID    = uuid.UUID("00000000-0000-0000-0000-000000000001")
SEED_USER_EMAIL = "default@portfolio.local"

# ── asset-class risk mapping ──────────────────────────────────────────────────

_ASSET_TYPE_RISK: dict[str, str] = {
    "crypto":    "high",
    "commodity": "medium",
    "index":     "medium",
    "fx":        "low",
    "macro":     "low",
}

_RISK_ORDER = ["low", "medium", "high"]


def _max_risk(*levels: str) -> str:
    return max(levels, key=lambda r: _RISK_ORDER.index(r))


def _at_least(current: str, floor: str) -> str:
    return _max_risk(current, floor)


# ── default user seeding ──────────────────────────────────────────────────────

async def seed_default_user(session: AsyncSession) -> None:
    stmt = pg_insert(User).values(
        id=SEED_USER_ID,
        email=SEED_USER_EMAIL,
    ).on_conflict_do_nothing(constraint="uq_users_email")
    await session.execute(stmt)
    await session.commit()
    logger.info("[portfolio] default user seeded  id=%s", SEED_USER_ID)


# ── portfolio CRUD ────────────────────────────────────────────────────────────

async def create_portfolio(session: AsyncSession, name: str) -> Portfolio:
    row = Portfolio(user_id=SEED_USER_ID, name=name)
    session.add(row)
    await session.commit()
    await session.refresh(row)
    logger.info("[portfolio] created  id=%s  name=%r", row.id, name)
    return row


async def list_portfolios(session: AsyncSession) -> list[Portfolio]:
    result = await session.execute(
        select(Portfolio).order_by(Portfolio.created_at.desc())
    )
    return list(result.scalars().all())


async def get_portfolio(session: AsyncSession, portfolio_id: uuid.UUID) -> Portfolio | None:
    result = await session.execute(
        select(Portfolio).where(Portfolio.id == portfolio_id)
    )
    return result.scalar_one_or_none()


async def get_portfolio_with_positions(
    session: AsyncSession,
    portfolio_id: uuid.UUID,
) -> Portfolio | None:
    portfolio = await get_portfolio(session, portfolio_id)
    if portfolio is None:
        return None
    # Eagerly load the relationship without triggering a lazy sync IO call.
    await session.refresh(portfolio, attribute_names=["positions"])
    return portfolio


# ── position CRUD ─────────────────────────────────────────────────────────────

async def add_position(
    session: AsyncSession,
    portfolio_id: uuid.UUID,
    asset_symbol: str,
    quantity: Decimal,
    avg_price: Decimal,
) -> PortfolioPosition:
    row = PortfolioPosition(
        portfolio_id=portfolio_id,
        asset_symbol=asset_symbol.upper(),
        quantity=quantity,
        avg_price=avg_price,
    )
    session.add(row)
    try:
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        raise ValueError(
            f"Position for {asset_symbol.upper()} already exists in this portfolio"
        ) from exc
    await session.refresh(row)
    return row


async def update_position(
    session: AsyncSession,
    position_id: uuid.UUID,
    quantity: Decimal | None,
    avg_price: Decimal | None,
) -> PortfolioPosition | None:
    result = await session.execute(
        select(PortfolioPosition).where(PortfolioPosition.id == position_id)
    )
    row = result.scalar_one_or_none()
    if row is None:
        return None
    if quantity is not None:
        row.quantity = quantity
    if avg_price is not None:
        row.avg_price = avg_price
    await session.commit()
    await session.refresh(row)
    return row


async def delete_position(session: AsyncSession, position_id: uuid.UUID) -> bool:
    result = await session.execute(
        select(PortfolioPosition).where(PortfolioPosition.id == position_id)
    )
    row = result.scalar_one_or_none()
    if row is None:
        return False
    await session.delete(row)
    await session.commit()
    return True


# ── internal batch fetchers ───────────────────────────────────────────────────

async def _batch_latest_prices(
    session: AsyncSession,
    symbols: list[str],
) -> dict[str, Decimal]:
    """Return {symbol: latest_close} for all symbols in one query."""
    if not symbols:
        return {}
    latest_sq = (
        select(
            Price.asset_symbol,
            Price.close,
            func.row_number()
            .over(partition_by=Price.asset_symbol, order_by=Price.date.desc())
            .label("rn"),
        )
        .where(Price.asset_symbol.in_(symbols))
        .subquery()
    )
    rows = (
        await session.execute(
            select(latest_sq.c.asset_symbol, latest_sq.c.close).where(latest_sq.c.rn == 1)
        )
    ).all()
    return {r[0]: Decimal(str(r[1])) for r in rows}


async def _batch_latest_forecasts(
    session: AsyncSession,
    symbols: list[str],
    horizon_days: int = 7,
) -> dict[str, dict[str, Any]]:
    """Return {symbol: {direction, probability, confidence}} for all symbols."""
    if not symbols:
        return {}
    latest_sq = (
        select(
            Forecast.asset_symbol,
            Forecast.direction,
            Forecast.probability,
            Forecast.confidence,
            func.row_number()
            .over(
                partition_by=Forecast.asset_symbol,
                order_by=Forecast.generated_at.desc(),
            )
            .label("rn"),
        )
        .where(
            Forecast.asset_symbol.in_(symbols),
            Forecast.horizon_days == horizon_days,
        )
        .subquery()
    )
    rows = (
        await session.execute(
            select(
                latest_sq.c.asset_symbol,
                latest_sq.c.direction,
                latest_sq.c.probability,
                latest_sq.c.confidence,
            ).where(latest_sq.c.rn == 1)
        )
    ).mappings().all()
    return {
        r["asset_symbol"]: {
            "direction":   r["direction"],
            "probability": float(r["probability"]),
            "confidence":  float(r["confidence"]),
        }
        for r in rows
    }


async def _batch_asset_types(
    session: AsyncSession,
    symbols: list[str],
) -> dict[str, str]:
    rows = (
        await session.execute(
            select(Asset.symbol, Asset.type).where(Asset.symbol.in_(symbols))
        )
    ).all()
    return {r[0]: r[1] for r in rows}


# ── risk classification ───────────────────────────────────────────────────────

def _position_risk(asset_type: str) -> str:
    return _ASSET_TYPE_RISK.get(asset_type, "medium")


def _assess_portfolio_risk(
    positions_data: list[dict[str, Any]],
    total_value: float | None,
) -> tuple[str, list[str]]:
    """
    Return (overall_risk, risk_drivers).
    Uses four independent checks; worst case wins.
    """
    if not total_value:
        return "low", ["Unable to assess risk: no current price data available"]

    risk = "low"
    drivers: list[str] = []

    # Aggregate value by asset class (only priced positions contribute).
    class_values: dict[str, float] = {}
    for p in positions_data:
        if p["value"] is not None:
            cls = p["asset_type"]
            class_values[cls] = class_values.get(cls, 0.0) + p["value"]
    class_weights = {k: v / total_value for k, v in class_values.items()}

    # 1. Concentration: any position > 40% of portfolio.
    for p in positions_data:
        if p["weight"] is not None and p["weight"] > 0.40:
            risk = _max_risk(risk, "high")
            drivers.append(
                f"{p['asset_symbol']} represents {p['weight'] * 100:.0f}% of the portfolio "
                "(concentration risk)"
            )

    # 2. Crypto weight.
    crypto_w = class_weights.get("crypto", 0.0)
    if crypto_w > 0.50:
        risk = _max_risk(risk, "high")
        drivers.append(f"High crypto exposure ({crypto_w * 100:.0f}% of portfolio)")
    elif crypto_w > 0.25:
        risk = _at_least(risk, "medium")
        drivers.append(f"Elevated crypto exposure ({crypto_w * 100:.0f}% of portfolio)")

    # 3. Rate-sensitive exposure.
    macro_w = class_weights.get("macro", 0.0)
    if macro_w > 0.20:
        drivers.append(
            f"High sensitivity to interest rates ({macro_w * 100:.0f}% in macro instruments)"
        )

    # 4. Forecast risk.
    forecasted = [p for p in positions_data if p["forecast"] is not None]
    if forecasted:
        bearish_n = sum(1 for p in forecasted if p["forecast"]["direction"] == "down")
        bullish_n = sum(1 for p in forecasted if p["forecast"]["direction"] == "up")
        if bearish_n > bullish_n:
            risk = _at_least(risk, "medium")
            drivers.append(
                f"More bearish than bullish 7-day forecasts "
                f"({bearish_n} bearish vs {bullish_n} bullish)"
            )

    # 5. Confidence risk.
    confidences = [p["forecast"]["confidence"] for p in forecasted]
    if confidences:
        avg_conf = sum(confidences) / len(confidences)
        if avg_conf < 0.50:
            risk = _at_least(risk, "medium")
            drivers.append(
                f"Low average forecast confidence ({avg_conf * 100:.0f}%) "
                "— forecasts carry significant uncertainty"
            )

    if not drivers:
        drivers.append("Portfolio is well-diversified with no dominant risk factors")

    return risk, drivers


# ── public: portfolio analysis ────────────────────────────────────────────────

async def analyze_portfolio(
    session: AsyncSession,
    portfolio_id: uuid.UUID,
) -> dict[str, Any] | None:
    """
    Return a full risk analysis dict, or None if the portfolio doesn't exist.
    """
    portfolio = await get_portfolio_with_positions(session, portfolio_id)
    if portfolio is None:
        return None

    if not portfolio.positions:
        return {
            "portfolio_id":   portfolio.id,
            "portfolio_name": portfolio.name,
            "total_value":    None,
            "positions":      [],
            "overall_risk":   "low",
            "risk_drivers":   ["Portfolio has no positions"],
        }

    symbols = [p.asset_symbol for p in portfolio.positions]

    # Batch DB reads (3 parallel-ish queries).
    prices    = await _batch_latest_prices(session, symbols)
    forecasts = await _batch_latest_forecasts(session, symbols)
    asset_types = await _batch_asset_types(session, symbols)

    # Per-position computation.
    positions_data: list[dict[str, Any]] = []
    total_value = 0.0
    has_any_price = False

    for pos in portfolio.positions:
        sym   = pos.asset_symbol
        qty   = float(pos.quantity)
        apx   = float(pos.avg_price)
        cost  = qty * apx

        latest_price = prices.get(sym)
        value: float | None = None
        if latest_price is not None:
            value = qty * float(latest_price)
            total_value += value
            has_any_price = True

        fc_raw = forecasts.get(sym)
        forecast = (
            {
                "direction":   fc_raw["direction"],
                "probability": fc_raw["probability"],
                "confidence":  fc_raw["confidence"],
            }
            if fc_raw else None
        )

        pnl = (value - cost) if value is not None else None
        pnl_pct = (pnl / cost) if (pnl is not None and cost > 0) else None

        positions_data.append({
            "id":            pos.id,
            "asset_symbol":  sym,
            "asset_type":    asset_types.get(sym, "unknown"),
            "quantity":      qty,
            "avg_price":     apx,
            "cost_basis":    cost,
            "current_price": float(latest_price) if latest_price is not None else None,
            "value":         value,
            "weight":        None,  # filled in after total is known
            "pnl":           round(pnl, 2) if pnl is not None else None,
            "pnl_pct":       round(pnl_pct, 6) if pnl_pct is not None else None,
            "forecast":      forecast,
            "risk_level":    _position_risk(asset_types.get(sym, "unknown")),
        })

    # Fill weights now that total is known.
    total_value_final: float | None = total_value if has_any_price else None
    for p in positions_data:
        if p["value"] is not None and total_value_final:
            p["weight"] = round(p["value"] / total_value_final, 6)

    overall_risk, risk_drivers = _assess_portfolio_risk(positions_data, total_value_final)

    logger.info(
        "[portfolio] analysis  id=%s  positions=%d  total_value=%.2f  risk=%s",
        portfolio_id, len(positions_data),
        total_value_final or 0.0, overall_risk,
    )

    return {
        "portfolio_id":   portfolio.id,
        "portfolio_name": portfolio.name,
        "total_value":    round(total_value_final, 2) if total_value_final is not None else None,
        "positions":      positions_data,
        "overall_risk":   overall_risk,
        "risk_drivers":   risk_drivers,
    }
