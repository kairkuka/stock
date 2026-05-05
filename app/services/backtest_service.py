"""
Forecast backtesting service.

evaluate_due_forecasts()
    Find every forecast whose evaluation window has closed (generated_at +
    horizon_days <= now), locate the actual closing price on or after the
    target date, compute directional accuracy and range hit, and persist a
    ForecastEvaluation row.  Idempotent — already-evaluated forecasts are
    excluded from the query.  Missing price data causes a skip, not an error.

get_backtest_metrics()
    Aggregate direction accuracy, range hit rate, and average returns from
    all persisted evaluations, optionally filtered by asset and/or horizon.
"""

import logging
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Any

from sqlalchemy import Integer, case, cast, func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.forecast import Forecast
from app.models.forecast_evaluation import DIRECTION_THRESHOLD_PCT, ForecastEvaluation
from app.models.price import Price

logger = logging.getLogger(__name__)

_BATCH_SIZE = 200   # forecasts processed per evaluate_due_forecasts() call


# ── direction classification ──────────────────────────────────────────────────

def _classify_direction(actual_return: float) -> str:
    if actual_return > DIRECTION_THRESHOLD_PCT:
        return "up"
    if actual_return < -DIRECTION_THRESHOLD_PCT:
        return "down"
    return "neutral"


# ── actual price lookup ───────────────────────────────────────────────────────

async def _find_actual_price(
    session: AsyncSession,
    asset_symbol: str,
    target_date: date,
    window_days: int = 5,
) -> Price | None:
    """
    Return the earliest Price row on or after target_date, within window_days.
    Returns None if no price is available in the window.
    """
    deadline = target_date + timedelta(days=window_days)
    result = await session.execute(
        select(Price)
        .where(
            Price.asset_symbol == asset_symbol,
            Price.date >= target_date,
            Price.date <= deadline,
        )
        .order_by(Price.date.asc())
        .limit(1)
    )
    return result.scalar_one_or_none()


# ── base price fallback ───────────────────────────────────────────────────────

async def _find_base_price(
    session: AsyncSession,
    asset_symbol: str,
    on_or_before: date,
) -> Decimal | None:
    """
    Look up the price closest to (and not after) on_or_before.
    Used when the forecast row has no base_price stored.
    """
    result = await session.execute(
        select(Price.close)
        .where(
            Price.asset_symbol == asset_symbol,
            Price.date <= on_or_before,
        )
        .order_by(Price.date.desc())
        .limit(1)
    )
    return result.scalar_one_or_none()


# ── single-forecast evaluator ─────────────────────────────────────────────────

async def _evaluate_one(
    session: AsyncSession,
    forecast: Forecast,
) -> ForecastEvaluation | None:
    """
    Evaluate a single forecast.  Returns the new ForecastEvaluation (not yet
    flushed) or None if no actual price is available.
    """
    gen_date = forecast.generated_at.date()
    target_date = gen_date + timedelta(days=forecast.horizon_days)

    # Resolve base price (stored on the forecast, or fall back to DB lookup).
    base_price: Decimal | None = forecast.base_price
    if base_price is None:
        base_price = await _find_base_price(session, forecast.asset_symbol, gen_date)

    # Locate the actual closing price on or after the target date.
    actual_row = await _find_actual_price(session, forecast.asset_symbol, target_date)
    if actual_row is None:
        logger.debug(
            "[backtest] no price found for %s on/after %s — skipping forecast %s",
            forecast.asset_symbol, target_date, forecast.id,
        )
        return None

    actual_price: Decimal = actual_row.close

    # Compute return and direction.
    actual_return: float | None = None
    actual_direction: str | None = None
    direction_correct: bool | None = None
    actual_return_pct: Decimal | None = None

    if base_price and float(base_price) > 0:
        actual_return = (float(actual_price) - float(base_price)) / float(base_price)
        actual_direction = _classify_direction(actual_return)
        direction_correct = forecast.direction == actual_direction
        actual_return_pct = Decimal(str(round(actual_return * 100, 6)))

    # Range hit: only meaningful when both bounds were predicted.
    range_hit: bool | None = None
    if (
        forecast.expected_min_price is not None
        and forecast.expected_max_price is not None
    ):
        range_hit = (
            float(forecast.expected_min_price)
            <= float(actual_price)
            <= float(forecast.expected_max_price)
        )

    return ForecastEvaluation(
        forecast_id=forecast.id,
        asset_symbol=forecast.asset_symbol,
        horizon_days=forecast.horizon_days,
        forecast_direction=forecast.direction,
        actual_direction=actual_direction,
        direction_correct=direction_correct,
        base_price=base_price,
        actual_price=actual_price,
        actual_return_pct=actual_return_pct,
        predicted_min_price=forecast.expected_min_price,
        predicted_max_price=forecast.expected_max_price,
        range_hit=range_hit,
        probability=forecast.probability,
        confidence=forecast.confidence,
        evaluated_at=datetime.now(tz=timezone.utc),
    )


# ── public: evaluate due forecasts ────────────────────────────────────────────

async def evaluate_due_forecasts(session: AsyncSession) -> dict[str, int]:
    """
    Find all forecasts whose horizon has elapsed and that haven't been
    evaluated yet.  For each, attempt to locate the actual price and create
    a ForecastEvaluation row.

    Returns a summary dict: {evaluated, skipped_no_price}.
    """
    # Single query: due, unevaluated forecasts ordered oldest-first.
    due_ids_result = await session.execute(
        text("""
            SELECT f.id
            FROM forecasts f
            LEFT JOIN forecast_evaluations fe ON fe.forecast_id = f.id
            WHERE fe.id IS NULL
              AND f.generated_at + (f.horizon_days * INTERVAL '1 day') <= NOW()
            ORDER BY f.generated_at ASC
            LIMIT :limit
        """),
        {"limit": _BATCH_SIZE},
    )
    forecast_ids = [row[0] for row in due_ids_result]

    if not forecast_ids:
        logger.info("[backtest] no due forecasts to evaluate")
        return {"evaluated": 0, "skipped_no_price": 0}

    # Load full Forecast objects.
    fc_result = await session.execute(
        select(Forecast).where(Forecast.id.in_(forecast_ids))
    )
    forecasts = list(fc_result.scalars().all())

    evaluated = 0
    skipped = 0

    for fc in forecasts:
        ev = await _evaluate_one(session, fc)
        if ev is None:
            skipped += 1
            continue
        session.add(ev)
        evaluated += 1

    if evaluated:
        await session.commit()

    logger.info(
        "[backtest] evaluated=%d  skipped_no_price=%d  total_due=%d",
        evaluated, skipped, len(forecasts),
    )
    return {"evaluated": evaluated, "skipped_no_price": skipped}


# ── public: list evaluations ──────────────────────────────────────────────────

async def list_evaluations(
    session: AsyncSession,
    asset_symbol: str | None = None,
    horizon_days: int | None = None,
    limit: int = 100,
) -> list[ForecastEvaluation]:
    stmt = (
        select(ForecastEvaluation)
        .order_by(ForecastEvaluation.evaluated_at.desc())
        .limit(limit)
    )
    if asset_symbol:
        stmt = stmt.where(ForecastEvaluation.asset_symbol == asset_symbol.upper())
    if horizon_days is not None:
        stmt = stmt.where(ForecastEvaluation.horizon_days == horizon_days)
    result = await session.execute(stmt)
    return list(result.scalars().all())


# ── public: metrics ───────────────────────────────────────────────────────────

def _safe_float(v: Any) -> float | None:
    return float(v) if v is not None else None


async def get_backtest_metrics(
    session: AsyncSession,
    asset_symbol: str | None = None,
    horizon_days: int | None = None,
) -> dict[str, Any]:
    """
    Aggregate accuracy and return metrics over persisted evaluations.
    """
    def _base_filters(stmt):
        if asset_symbol:
            stmt = stmt.where(ForecastEvaluation.asset_symbol == asset_symbol.upper())
        if horizon_days is not None:
            stmt = stmt.where(ForecastEvaluation.horizon_days == horizon_days)
        return stmt

    # ── top-level aggregates ──────────────────────────────────────────────────
    total_stmt = _base_filters(
        select(
            func.count().label("total"),
            func.avg(
                case((ForecastEvaluation.direction_correct.is_(True), 1.0), else_=0.0)
            ).label("dir_acc"),
            # range_hit_rate only over rows where range_hit is not null
            func.sum(
                case((ForecastEvaluation.range_hit.is_(True), 1), else_=0)
            ).label("range_hits"),
            func.count(ForecastEvaluation.range_hit).label("range_evaluated"),
            func.avg(ForecastEvaluation.actual_return_pct).label("avg_return"),
            func.avg(ForecastEvaluation.confidence).label("avg_conf"),
        ).select_from(ForecastEvaluation)
    )
    row = (await session.execute(total_stmt)).mappings().one()

    total = row["total"] or 0
    dir_acc = _safe_float(row["dir_acc"])
    range_hits = row["range_hits"] or 0
    range_evaluated = row["range_evaluated"] or 0
    range_hit_rate = (range_hits / range_evaluated) if range_evaluated > 0 else None
    avg_return = _safe_float(row["avg_return"])
    avg_conf = _safe_float(row["avg_conf"])

    # ── per-horizon breakdown ─────────────────────────────────────────────────
    hz_stmt = _base_filters(
        select(
            ForecastEvaluation.horizon_days,
            func.count().label("total"),
            func.avg(
                case((ForecastEvaluation.direction_correct.is_(True), 1.0), else_=0.0)
            ).label("dir_acc"),
            func.sum(
                case((ForecastEvaluation.range_hit.is_(True), 1), else_=0)
            ).label("range_hits"),
            func.count(ForecastEvaluation.range_hit).label("range_eval"),
            func.avg(ForecastEvaluation.actual_return_pct).label("avg_return"),
        )
        .select_from(ForecastEvaluation)
        .group_by(ForecastEvaluation.horizon_days)
        .order_by(ForecastEvaluation.horizon_days)
    )
    hz_rows = (await session.execute(hz_stmt)).mappings().all()
    accuracy_by_horizon = [
        {
            "horizon_days":          r["horizon_days"],
            "total_evaluated":       r["total"],
            "direction_accuracy":    _safe_float(r["dir_acc"]),
            "range_hit_rate":        (r["range_hits"] / r["range_eval"])
                                     if r["range_eval"] else None,
            "avg_actual_return_pct": _safe_float(r["avg_return"]),
        }
        for r in hz_rows
    ]

    # ── per-asset breakdown ───────────────────────────────────────────────────
    asset_stmt = _base_filters(
        select(
            ForecastEvaluation.asset_symbol,
            func.count().label("total"),
            func.avg(
                case((ForecastEvaluation.direction_correct.is_(True), 1.0), else_=0.0)
            ).label("dir_acc"),
            func.sum(
                case((ForecastEvaluation.range_hit.is_(True), 1), else_=0)
            ).label("range_hits"),
            func.count(ForecastEvaluation.range_hit).label("range_eval"),
        )
        .select_from(ForecastEvaluation)
        .group_by(ForecastEvaluation.asset_symbol)
        .order_by(ForecastEvaluation.asset_symbol)
    )
    asset_rows = (await session.execute(asset_stmt)).mappings().all()
    accuracy_by_asset = [
        {
            "asset_symbol":       r["asset_symbol"],
            "total_evaluated":    r["total"],
            "direction_accuracy": _safe_float(r["dir_acc"]),
            "range_hit_rate":     (r["range_hits"] / r["range_eval"])
                                  if r["range_eval"] else None,
        }
        for r in asset_rows
    ]

    return {
        "total_evaluated":       total,
        "direction_accuracy":    dir_acc,
        "range_hit_rate":        range_hit_rate,
        "avg_actual_return_pct": avg_return,
        "avg_confidence":        avg_conf,
        "accuracy_by_horizon":   accuracy_by_horizon,
        "accuracy_by_asset":     accuracy_by_asset,
    }
