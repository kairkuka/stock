"""
Batch-efficient queries for dashboard and asset detail endpoints.

All multi-asset queries avoid N+1 by fetching all rows in a single query
using ROW_NUMBER() OVER PARTITION BY to get the latest row per asset/horizon.
"""

from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any

from sqlalchemy import Row, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.asset import Asset
from app.models.factor_relation import FactorRelation
from app.models.forecast import Forecast
from app.models.forecast_explanation import ForecastExplanation
from app.models.price import Price
from app.services.event_service import get_recent_events_for_asset


# ── helpers ───────────────────────────────────────────────────────────────────

def _change_pct(latest_close: Decimal, prev_close: Decimal | None) -> Decimal | None:
    if prev_close is None or prev_close == 0:
        return None
    return (latest_close - prev_close) / prev_close * 100


def _price_dict(p: Price) -> dict[str, Any]:
    return {
        "date":   p.date.isoformat(),
        "open":   float(p.open),
        "high":   float(p.high),
        "low":    float(p.low),
        "close":  float(p.close),
        "volume": float(p.volume) if p.volume is not None else None,
    }


# ── latest price per asset (batch) ───────────────────────────────────────────

async def _fetch_latest_prices_batch(
    session: AsyncSession,
    symbols: list[str],
) -> dict[str, tuple[Price, Price | None]]:
    """
    Return {symbol: (latest_price_row, prev_price_row_or_None)} for each symbol.
    Uses a single query with ROW_NUMBER() to avoid N+1.
    """
    if not symbols:
        return {}

    # Two most recent prices per asset, ordered by date desc
    stmt = text("""
        SELECT p.*
        FROM (
            SELECT *,
                   ROW_NUMBER() OVER (PARTITION BY asset_symbol ORDER BY date DESC) AS rn
            FROM prices
            WHERE asset_symbol = ANY(:symbols)
        ) p
        WHERE p.rn <= 2
        ORDER BY p.asset_symbol, p.date DESC
    """)
    result = await session.execute(stmt, {"symbols": symbols})
    rows = result.mappings().all()

    # Group into {symbol: [row1, row2]} sorted desc by date
    by_symbol: dict[str, list[Any]] = {}
    for row in rows:
        sym = row["asset_symbol"]
        by_symbol.setdefault(sym, []).append(row)

    # Convert raw mappings to Price-like objects (use ORM for type consistency)
    # Actually let's re-query using ORM for the two latest per symbol
    out: dict[str, tuple[Price, Price | None]] = {}
    for sym, price_rows in by_symbol.items():
        if not price_rows:
            continue
        latest_row = price_rows[0]
        prev_row = price_rows[1] if len(price_rows) > 1 else None

        # Build minimal price-like namedtuples from mapping rows
        class _P:
            pass

        def _make(r: Any) -> Price:
            p = Price()
            p.id = r["id"]
            p.asset_symbol = r["asset_symbol"]
            p.date = r["date"]
            p.open = r["open"]
            p.high = r["high"]
            p.low = r["low"]
            p.close = r["close"]
            p.volume = r["volume"]
            p.source = r["source"]
            p.created_at = r["created_at"]
            return p

        out[sym] = (_make(latest_row), _make(prev_row) if prev_row else None)

    return out


# ── latest forecast per asset+horizon (batch) ────────────────────────────────

async def _fetch_latest_forecasts_batch(
    session: AsyncSession,
    symbols: list[str],
) -> dict[tuple[str, int], Forecast]:
    """
    Return {(symbol, horizon_days): latest_Forecast} for all symbols.
    Single query with ROW_NUMBER() OVER PARTITION BY (asset_symbol, horizon_days).
    """
    if not symbols:
        return {}

    stmt = text("""
        SELECT f.*
        FROM (
            SELECT *,
                   ROW_NUMBER() OVER (
                       PARTITION BY asset_symbol, horizon_days
                       ORDER BY generated_at DESC
                   ) AS rn
            FROM forecasts
            WHERE asset_symbol = ANY(:symbols)
        ) f
        WHERE f.rn = 1
    """)
    result = await session.execute(stmt, {"symbols": symbols})
    rows = result.mappings().all()

    out: dict[tuple[str, int], Forecast] = {}
    for row in rows:
        fc = Forecast()
        fc.id = row["id"]
        fc.asset_symbol = row["asset_symbol"]
        fc.horizon_days = row["horizon_days"]
        fc.direction = row["direction"]
        fc.probability = row["probability"]
        fc.confidence = row["confidence"]
        fc.expected_min_price = row["expected_min_price"]
        fc.expected_max_price = row["expected_max_price"]
        fc.base_price = row["base_price"]
        fc.generated_at = row["generated_at"]
        fc.created_at = row["created_at"]
        out[(row["asset_symbol"], row["horizon_days"])] = fc

    return out


# ── latest explanation per asset+horizon (batch) ──────────────────────────────

async def _fetch_latest_explanations_batch(
    session: AsyncSession,
    forecast_ids: list[Any],
) -> dict[Any, ForecastExplanation]:
    """
    Fetch explanations for a list of forecast UUIDs in one query.
    Returns {forecast_id: ForecastExplanation}.
    """
    if not forecast_ids:
        return {}

    result = await session.execute(
        select(ForecastExplanation).where(ForecastExplanation.forecast_id.in_(forecast_ids))
    )
    rows = result.scalars().all()
    return {row.forecast_id: row for row in rows}


# ── public: dashboard ─────────────────────────────────────────────────────────

async def get_dashboard(session: AsyncSession) -> list[dict[str, Any]]:
    """
    Return one entry per asset with latest price (+ daily change) and
    all available latest forecasts (7d/30d/90d).
    """
    assets_result = await session.execute(select(Asset).order_by(Asset.symbol))
    assets: list[Asset] = list(assets_result.scalars().all())
    if not assets:
        return []

    symbols = [a.symbol for a in assets]

    prices_map, forecasts_map = await _fetch_two_parallel(session, symbols)

    out = []
    for asset in assets:
        sym = asset.symbol

        # ── latest price ─────────────────────────────────────────────────────
        latest_price = None
        pair = prices_map.get(sym)
        if pair:
            latest, prev = pair
            latest_price = {
                "date":       latest.date.isoformat(),
                "close":      float(latest.close),
                "change_pct": float(_change_pct(latest.close, prev.close if prev else None) or 0)
                              if prev else None,
            }

        # ── forecasts ────────────────────────────────────────────────────────
        forecasts = []
        for h in (7, 30, 90):
            fc = forecasts_map.get((sym, h))
            if fc:
                forecasts.append({
                    "horizon_days":        fc.horizon_days,
                    "direction":           fc.direction,
                    "probability":         float(fc.probability),
                    "confidence":          float(fc.confidence),
                    "expected_min_price":  float(fc.expected_min_price) if fc.expected_min_price else None,
                    "expected_max_price":  float(fc.expected_max_price) if fc.expected_max_price else None,
                    "generated_at":        fc.generated_at.isoformat(),
                })

        out.append({
            "symbol":       asset.symbol,
            "name":         asset.name,
            "asset_type":   asset.type,
            "latest_price": latest_price,
            "forecasts":    forecasts,
        })

    return out


async def _fetch_two_parallel(
    session: AsyncSession,
    symbols: list[str],
) -> tuple[dict, dict]:
    """Run price and forecast batch fetches sequentially (same session)."""
    prices_map = await _fetch_latest_prices_batch(session, symbols)
    forecasts_map = await _fetch_latest_forecasts_batch(session, symbols)
    return prices_map, forecasts_map


# ── public: asset detail ──────────────────────────────────────────────────────

async def get_asset_detail(
    session: AsyncSession,
    symbol: str,
    from_date: date | None = None,
    to_date: date | None = None,
    horizon_days: int | None = None,
) -> dict[str, Any] | None:
    """
    Return full detail for a single asset: price history, all 3 forecast
    horizons (or filtered to one), and matching explanations.
    """
    asset_result = await session.execute(select(Asset).where(Asset.symbol == symbol))
    asset = asset_result.scalar_one_or_none()
    if not asset:
        return None

    # ── price history ─────────────────────────────────────────────────────────
    price_stmt = (
        select(Price)
        .where(Price.asset_symbol == symbol)
        .order_by(Price.date.asc())
    )
    if from_date:
        price_stmt = price_stmt.where(Price.date >= from_date)
    if to_date:
        price_stmt = price_stmt.where(Price.date <= to_date)

    prices_result = await session.execute(price_stmt)
    prices: list[Price] = list(prices_result.scalars().all())

    # Latest price + daily change
    latest_price = None
    if prices:
        latest = prices[-1]
        prev = prices[-2] if len(prices) >= 2 else None
        latest_price = {
            "date":       latest.date.isoformat(),
            "close":      float(latest.close),
            "change_pct": float(_change_pct(latest.close, prev.close if prev else None) or 0)
                          if prev else None,
        }

    price_history = [_price_dict(p) for p in prices]

    # ── forecasts ─────────────────────────────────────────────────────────────
    horizons = [horizon_days] if horizon_days else [7, 30, 90]
    forecasts_by_horizon: dict[int, Forecast] = {}

    for h in horizons:
        fc_result = await session.execute(
            select(Forecast)
            .where(Forecast.asset_symbol == symbol, Forecast.horizon_days == h)
            .order_by(Forecast.generated_at.desc())
            .limit(1)
        )
        fc = fc_result.scalar_one_or_none()
        if fc:
            forecasts_by_horizon[h] = fc

    # ── explanations ──────────────────────────────────────────────────────────
    forecast_ids = [fc.id for fc in forecasts_by_horizon.values()]
    explanations_map = await _fetch_latest_explanations_batch(session, forecast_ids)

    explanations_by_horizon: dict[int, ForecastExplanation] = {
        h: explanations_map[fc.id]
        for h, fc in forecasts_by_horizon.items()
        if fc.id in explanations_map
    }

    # ── factor relations ──────────────────────────────────────────────────────
    fr_result = await session.execute(
        select(FactorRelation)
        .where(FactorRelation.asset_symbol == symbol)
        .order_by(FactorRelation.weight.desc())
    )
    factor_relations = list(fr_result.scalars().all())
    impact_map = {"positive": "bullish", "negative": "bearish", "mixed": "uncertain"}
    factors = [
        {
            "factor_key":        fr.factor_key,
            "relationship_type": fr.relationship_type,
            "weight":            float(fr.weight),
            "impact":            impact_map.get(fr.relationship_type, fr.relationship_type),
            "description":       fr.description or "",
        }
        for fr in factor_relations
    ]

    def _fc_out(h: int) -> dict[str, Any] | None:
        fc = forecasts_by_horizon.get(h)
        if not fc:
            return None
        return {
            "horizon_days":       fc.horizon_days,
            "direction":          fc.direction,
            "probability":        float(fc.probability),
            "confidence":         float(fc.confidence),
            "expected_min_price": float(fc.expected_min_price) if fc.expected_min_price else None,
            "expected_max_price": float(fc.expected_max_price) if fc.expected_max_price else None,
            "generated_at":       fc.generated_at.isoformat(),
        }

    def _exp_out(h: int) -> dict[str, Any] | None:
        exp = explanations_by_horizon.get(h)
        if not exp:
            return None
        return {
            "id":               str(exp.id),
            "forecast_id":      str(exp.forecast_id),
            "asset_symbol":     exp.asset_symbol,
            "summary":          exp.summary,
            "key_drivers":      exp.key_drivers,
            "risks":            exp.risks,
            "confidence_notes": exp.confidence_notes,
            "created_at":       exp.created_at.isoformat(),
        }

    recent_events = await get_recent_events_for_asset(session, symbol, days=7, limit=10)

    # Data quality for this asset (latest check only — never blocks).
    data_quality: dict | None = None
    try:
        from app.services.data_quality_service import get_latest_quality_check  # noqa: PLC0415
        dq = await get_latest_quality_check(session, symbol)
        if dq:
            data_quality = {
                "freshness_score":    float(dq.freshness_score),
                "completeness_score": float(dq.completeness_score),
                "reliability_score":  float(dq.reliability_score),
                "issues":             dq.issues,
                "checked_at":         dq.checked_at.isoformat(),
            }
    except Exception:
        pass

    # Decision notes for this asset (never blocks).
    decision_notes: list[dict] = []
    try:
        from app.services.decision_note_service import get_notes_for_asset  # noqa: PLC0415
        decision_notes = await get_notes_for_asset(session, symbol, limit=10)
    except Exception:
        pass

    return {
        "symbol":        asset.symbol,
        "name":          asset.name,
        "asset_type":    asset.type,
        "latest_price":  latest_price,
        "price_history": price_history,
        "forecast_7d":   _fc_out(7),
        "forecast_30d":  _fc_out(30),
        "forecast_90d":  _fc_out(90),
        "explanation_7d":  _exp_out(7),
        "explanation_30d": _exp_out(30),
        "explanation_90d": _exp_out(90),
        "factors":       factors,
        "recent_events": recent_events,
        "data_quality":  data_quality,
        "decision_notes": decision_notes,
    }


# ── public: latest snapshot (single asset) ───────────────────────────────────

async def get_latest_snapshot(
    session: AsyncSession,
    symbol: str,
) -> dict[str, Any] | None:
    """
    Lightweight snapshot for a single asset: latest price + all 3 forecasts.
    """
    asset_result = await session.execute(select(Asset).where(Asset.symbol == symbol))
    asset = asset_result.scalar_one_or_none()
    if not asset:
        return None

    pair_map = await _fetch_latest_prices_batch(session, [symbol])
    fc_map = await _fetch_latest_forecasts_batch(session, [symbol])

    latest_price = None
    pair = pair_map.get(symbol)
    if pair:
        latest, prev = pair
        latest_price = {
            "date":       latest.date.isoformat(),
            "close":      float(latest.close),
            "change_pct": float(_change_pct(latest.close, prev.close if prev else None) or 0)
                          if prev else None,
        }

    def _fc_out(h: int) -> dict[str, Any] | None:
        fc = fc_map.get((symbol, h))
        if not fc:
            return None
        return {
            "horizon_days":       fc.horizon_days,
            "direction":          fc.direction,
            "probability":        float(fc.probability),
            "confidence":         float(fc.confidence),
            "expected_min_price": float(fc.expected_min_price) if fc.expected_min_price else None,
            "expected_max_price": float(fc.expected_max_price) if fc.expected_max_price else None,
            "generated_at":       fc.generated_at.isoformat(),
        }

    return {
        "symbol":       asset.symbol,
        "name":         asset.name,
        "asset_type":   asset.type,
        "latest_price": latest_price,
        "forecast_7d":  _fc_out(7),
        "forecast_30d": _fc_out(30),
        "forecast_90d": _fc_out(90),
    }
