"""
Rule-based explanation engine.

For a given Forecast, produces:
  - summary: one to two plain-English sentences
  - key_drivers: ranked list of factors with impact and description
  - risks: active risk flags (volatility, missing data, conflicting signals, etc.)
  - confidence_notes: plain-English notes on forecast reliability

All logic is deterministic — no LLM, no randomness.
"""

import logging
import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.forecast import Forecast
from app.models.forecast_explanation import ForecastExplanation
from app.services.signals import (
    SignalContext,
    build_signal_context,
    compute_factor_score,
    compute_momentum,
    fetch_factor_relations,
    fetch_prices,
)

logger = logging.getLogger(__name__)

# Horizon blend must match prediction.py exactly so recomputed signals agree.
_HORIZON_BLEND: dict[int, tuple[float, float]] = {
    7:  (0.70, 0.30),
    30: (0.50, 0.50),
    90: (0.30, 0.70),
}

# ── factor copy-writing ───────────────────────────────────────────────────────

_FACTOR_LABELS: dict[str, str] = {
    "fed_rate":               "Federal Reserve rate policy",
    "us10y":                  "US 10-year Treasury yields",
    "usd_index":              "US Dollar Index (DXY)",
    "sp500":                  "S&P 500 equity performance",
    "market_sentiment":       "overall market sentiment",
    "btc":                    "Bitcoin price action",
    "network_activity":       "on-chain network activity",
    "global_demand":          "global economic demand",
    "opec_supply":            "OPEC+ supply decisions",
    "inventories":            "crude oil inventory levels",
    "geopolitical_risk":      "geopolitical risk and supply disruptions",
    "real_yields":            "real (inflation-adjusted) bond yields",
    "inflation":              "consumer price inflation",
    "earnings_growth":        "corporate earnings growth",
    "ai_sentiment":           "AI and technology sector sentiment",
    "brent":                  "Brent crude oil price",
    "kz_inflation":           "Kazakhstan domestic inflation",
    "nbrk_rate":              "NBRK policy rate",
    "trade_balance":          "Kazakhstan trade balance",
    "ecb_rate":               "ECB policy rate",
    "us_inflation":           "US consumer price inflation",
    "eu_growth":              "Eurozone economic growth",
    "inflation_expectations": "market inflation expectations",
    "treasury_supply":        "US Treasury bond issuance",
    "recession_risk":         "probability of economic recession",
    "unemployment":           "US unemployment rate",
    "wage_growth":            "US wage growth",
    "gdp_growth":             "GDP growth rate",
}

_RELATIONSHIP_DESCRIPTIONS: dict[str, str] = {
    "positive": "historically acts as a tailwind for {asset}.",
    "negative": "historically creates headwinds for {asset}.",
    "mixed":    "has historically shown mixed effects on {asset}.",
}


def _factor_label(key: str) -> str:
    return _FACTOR_LABELS.get(key, key.replace("_", " "))


def _factor_description(factor_key: str, relationship_type: str, asset_symbol: str) -> str:
    template = _RELATIONSHIP_DESCRIPTIONS.get(relationship_type, "affects {asset}.")
    label = _factor_label(factor_key).capitalize()
    return f"{label} {template.format(asset=asset_symbol)}"


# ── key drivers ───────────────────────────────────────────────────────────────

def _build_key_drivers(ctx: SignalContext, asset_symbol: str) -> list[dict[str, Any]]:
    """Return all factor relations ranked by weight, each annotated with impact."""
    impact_map = {"positive": "bullish", "negative": "bearish", "mixed": "uncertain"}
    drivers = []
    for rel in sorted(ctx.relations, key=lambda r: float(r.weight), reverse=True):
        drivers.append({
            "factor_key":        rel.factor_key,
            "relationship_type": rel.relationship_type,
            "weight":            float(rel.weight),
            "impact":            impact_map[rel.relationship_type],
            "description":       _factor_description(rel.factor_key, rel.relationship_type, asset_symbol),
        })
    return drivers


# ── risks ─────────────────────────────────────────────────────────────────────

def _build_risks(
    ctx: SignalContext,
    confidence: float,
    breakdown: dict[str, float] | None = None,
) -> list[dict[str, Any]]:
    risks: list[dict[str, Any]] = []
    price_count = len(ctx.prices)
    vol = ctx.daily_volatility

    # --- volatility ---
    if vol > 0.04:
        risks.append({
            "type":        "volatility",
            "level":       "high",
            "description": f"Daily price volatility of {vol * 100:.1f}% is elevated, significantly widening the forecast range.",
        })
    elif vol > 0.02:
        risks.append({
            "type":        "volatility",
            "level":       "medium",
            "description": f"Daily price volatility of {vol * 100:.1f}% adds meaningful uncertainty to the price range.",
        })

    # --- missing data ---
    if price_count == 0:
        risks.append({
            "type":        "missing_data",
            "level":       "high",
            "description": "No recent price history is available. The forecast relies on structural factors only and has low reliability.",
        })
    elif ctx.data_coverage < 0.33:
        risks.append({
            "type":        "missing_data",
            "level":       "high",
            "description": f"Only {price_count} day(s) of price history available. Momentum signals are unreliable.",
        })
    elif ctx.data_coverage < 0.67:
        risks.append({
            "type":        "missing_data",
            "level":       "medium",
            "description": f"Limited price history ({price_count} days of ~30 ideal). Momentum signals may not be fully representative.",
        })

    # --- conflicting signals ---
    mom, fac = ctx.momentum_score, ctx.factor_score
    if abs(mom) > 0.15 and abs(fac) > 0.15 and (mom > 0) != (fac > 0):
        mom_dir = "positive" if mom > 0 else "negative"
        fac_dir = "positive" if fac > 0 else "negative"
        risks.append({
            "type":        "conflicting_signals",
            "level":       "medium",
            "description": (
                f"Momentum is {mom_dir} ({mom:+.2f}) while the structural factor score is {fac_dir} ({fac:+.2f}). "
                "Opposing signals increase forecast uncertainty."
            ),
        })

    # --- low confidence ---
    if confidence < 0.45:
        risks.append({
            "type":        "low_confidence",
            "level":       "high",
            "description": f"Overall forecast confidence is low ({confidence * 100:.0f}%). Treat this forecast with significant caution.",
        })
    elif confidence < 0.60:
        risks.append({
            "type":        "low_confidence",
            "level":       "medium",
            "description": f"Forecast confidence is moderate ({confidence * 100:.0f}%). Additional data or analysis is recommended before acting.",
        })

    # --- consensus disagreement ---
    if breakdown:
        disagreement = breakdown.get("disagreement_score", 0)
        if disagreement > 0.20:
            risks.append({
                "type":        "component_disagreement",
                "level":       "high" if disagreement > 0.28 else "medium",
                "description": (
                    f"Forecast components show notable disagreement (score: {disagreement:.2f}). "
                    "Momentum, factor, regime, and event signals point in different directions, "
                    "making the consensus direction less reliable."
                ),
            })

    return risks


# ── confidence notes ──────────────────────────────────────────────────────────

_BREAKDOWN_LABELS: dict[str, str] = {
    "data_quality":           "data quality",
    "price_history_coverage": "price history coverage",
    "volatility_stability":   "volatility stability",
    "factor_coverage":        "factor coverage",
    "signal_alignment":       "signal alignment",
    "regime_confidence":      "regime confidence",
}

# Threshold below which a component is flagged as weak.
_WEAK_COMPONENT_THRESHOLD = 0.60


def _build_confidence_notes(
    ctx: SignalContext,
    confidence: float,
    breakdown: dict[str, float] | None = None,
) -> list[dict[str, Any]]:
    notes: list[dict[str, Any]] = []

    if confidence >= 0.70:
        notes.append({
            "level": "good",
            "note":  "Adequate price history and low volatility support a reasonably reliable forecast.",
        })
    elif confidence >= 0.50:
        notes.append({
            "level": "moderate",
            "note":  "Forecast reliability is acceptable. Results should be treated as indicative, not precise.",
        })
    else:
        notes.append({
            "level": "low",
            "note":  "Low confidence. Limited data or elevated volatility significantly reduces forecast precision.",
        })

    if len(ctx.prices) == 0:
        notes.append({
            "level": "warning",
            "note":  "No price data found. Price range and momentum signals could not be computed.",
        })
    elif ctx.data_coverage < 0.67:
        ideal = 30
        notes.append({
            "level": "warning",
            "note":  f"{len(ctx.prices)} days of price history available (ideal: {ideal}). Gathering more data will improve accuracy.",
        })

    if ctx.daily_volatility > 0.03:
        notes.append({
            "level": "warning",
            "note":  (
                f"Daily volatility of {ctx.daily_volatility * 100:.1f}% is above typical levels. "
                "The expected price range is correspondingly wide."
            ),
        })

    if not ctx.relations:
        notes.append({
            "level": "warning",
            "note":  "No factor relations defined for this asset. The forecast is based on momentum signals only.",
        })

    # ── breakdown-driven note: name the weakest components ───────────────────
    if breakdown:
        weak = sorted(
            [(k, v) for k, v in breakdown.items() if v < _WEAK_COMPONENT_THRESHOLD],
            key=lambda x: x[1],
        )
        if weak:
            labels = [_BREAKDOWN_LABELS.get(k, k) for k, _ in weak[:2]]
            if len(labels) == 1:
                msg = f"Confidence is reduced mainly because {labels[0]} is low."
            else:
                msg = (
                    f"Confidence is reduced mainly because {labels[0]} is low "
                    f"and {labels[1]} is limited."
                )
            notes.append({"level": "breakdown", "note": msg})

    return notes


# ── summary ───────────────────────────────────────────────────────────────────

def _strength_adverb(probability: float) -> str:
    dist = abs(probability - 0.5)
    if dist >= 0.20:
        return "strongly"
    if dist >= 0.12:
        return "moderately"
    if dist >= 0.05:
        return "slightly"
    return ""


def _momentum_phrase(score: float, r7: float) -> str:
    pct = abs(r7) * 100
    if score > 0.30:
        return f"Recent price momentum is strong and positive (+{pct:.1f}% over the past 7 days)"
    if score > 0.08:
        return f"Recent price momentum is mildly positive (+{pct:.1f}% over the past 7 days)"
    if score < -0.30:
        return f"Recent price momentum is negative ({pct:.1f}% decline over the past 7 days)"
    if score < -0.08:
        return f"Recent price momentum is mildly negative ({pct:.1f}% decline over the past 7 days)"
    return "Recent price action is relatively flat"


def _build_summary(
    asset_symbol: str,
    horizon_days: int,
    direction: str,
    probability: float,
    confidence: float,
    ctx: SignalContext,
) -> str:
    horizon_phrase = f"{horizon_days}-day"
    strength = _strength_adverb(probability)

    bullish_drivers = [r for r in ctx.relations if r.relationship_type == "positive"]
    bearish_drivers = [r for r in ctx.relations if r.relationship_type == "negative"]
    top_bearish_label = (
        _factor_label(max(bearish_drivers, key=lambda r: float(r.weight)).factor_key)
        if bearish_drivers else None
    )
    top_bullish_label = (
        _factor_label(max(bullish_drivers, key=lambda r: float(r.weight)).factor_key)
        if bullish_drivers else None
    )

    has_prices = len(ctx.prices) > 0

    # ── neutral ───────────────────────────────────────────────────────────────
    if direction == "neutral":
        if not has_prices and not ctx.relations:
            return (
                f"{asset_symbol} has a neutral {horizon_phrase} outlook. "
                "Insufficient data to determine a directional bias."
            )
        if abs(ctx.momentum_score) < 0.08 and abs(ctx.factor_score) < 0.08:
            return (
                f"{asset_symbol} has a neutral {horizon_phrase} outlook. "
                "Neither momentum nor structural factors produce a clear directional signal."
            )
        return (
            f"{asset_symbol} has a neutral {horizon_phrase} outlook. "
            "Mixed or offsetting drivers prevent a strong directional forecast."
        )

    direction_word = "bullish" if direction == "up" else "bearish"
    prefix = f"{strength} " if strength else ""
    headline = f"{asset_symbol} has a {prefix}{direction_word} {horizon_phrase} outlook."

    # ── no price history ──────────────────────────────────────────────────────
    if not has_prices:
        dominant = top_bearish_label if direction == "down" else top_bullish_label
        factor_clause = f" Structural factors — particularly {dominant} — drive this signal." if dominant else ""
        return (
            f"{headline}{factor_clause} "
            f"Note: no recent price history is available, limiting confidence."
        )

    # ── with price history ────────────────────────────────────────────────────
    mom_clause = _momentum_phrase(ctx.momentum_score, ctx.r7)

    if direction == "up":
        if top_bearish_label:
            risk_clause = f"while {top_bearish_label} remains a key structural headwind"
        else:
            risk_clause = "with no major structural headwinds identified"
        return f"{headline} {mom_clause}, {risk_clause}."

    else:  # down
        w_mom, w_fac = _HORIZON_BLEND[horizon_days]
        # Is the factor score the dominant reason, or is momentum?
        if w_fac >= w_mom and ctx.factor_score < -0.1:
            dominant = top_bearish_label or "structural factors"
            return (
                f"{headline} {dominant.capitalize()} dominate the outlook. "
                f"{mom_clause}."
            )
        else:
            if top_bullish_label:
                offset_clause = f", though {top_bullish_label} provides partial support"
            else:
                offset_clause = ""
            return f"{headline} {mom_clause}{offset_clause}."


# ── public entrypoint ─────────────────────────────────────────────────────────

async def generate_explanation(
    session: AsyncSession,
    forecast_id: uuid.UUID,
    ctx: SignalContext | None = None,
    events: list[dict] = (),
) -> ForecastExplanation:
    """
    Generate and persist an explanation for `forecast_id`.

    If an explanation already exists it is returned unchanged (idempotent).
    Pass `ctx` to reuse already-computed signals from the prediction step and
    avoid a second DB round-trip.
    Pass `events` to append a note about the highest-impact recent event
    (impact_score ≥ 0.7) to the explanation summary.
    """
    # Idempotency: return existing explanation without re-generating.
    existing = await session.execute(
        select(ForecastExplanation).where(ForecastExplanation.forecast_id == forecast_id)
    )
    if row := existing.scalar_one_or_none():
        logger.debug("[explanation] returning cached explanation for forecast %s", forecast_id)
        return row

    # Load the forecast row.
    fc_result = await session.execute(select(Forecast).where(Forecast.id == forecast_id))
    forecast = fc_result.scalar_one_or_none()
    if not forecast:
        raise ValueError(f"Forecast {forecast_id} not found")

    # Compute signals if not supplied.
    if ctx is None:
        ctx = await build_signal_context(
            session, forecast.asset_symbol, forecast.horizon_days, _HORIZON_BLEND
        )

    confidence = float(forecast.confidence)
    probability = float(forecast.probability)
    breakdown: dict | None = forecast.confidence_breakdown

    key_drivers    = _build_key_drivers(ctx, forecast.asset_symbol)
    risks          = _build_risks(ctx, confidence, breakdown)
    conf_notes     = _build_confidence_notes(ctx, confidence, breakdown)
    summary = _build_summary(
        forecast.asset_symbol,
        forecast.horizon_days,
        forecast.direction,
        probability,
        confidence,
        ctx,
    )

    # Append a brief note if there is a significant recent market event.
    if events:
        top = max(events, key=lambda e: e.get("impact_score", 0))
        if float(top.get("impact_score", 0)) >= 0.7:
            sentiment = top.get("sentiment", "neutral")
            sentiment_word = {"positive": "supportive", "negative": "adverse"}.get(
                sentiment, "notable"
            )
            summary += (
                f" Note: a recent {sentiment_word} market event "
                f"('{top['title']}') may have additional impact on this outlook."
            )

    logger.info(
        "[explanation] %s h=%dd  drivers=%d  risks=%d  summary=%r",
        forecast.asset_symbol, forecast.horizon_days,
        len(key_drivers), len(risks), summary[:80],
    )

    row = ForecastExplanation(
        forecast_id=forecast_id,
        asset_symbol=forecast.asset_symbol,
        summary=summary,
        key_drivers=key_drivers,
        risks=risks,
        confidence_notes=conf_notes,
    )
    session.add(row)
    try:
        await session.commit()
        await session.refresh(row)
    except IntegrityError:
        # Race condition: another request inserted first — fetch and return it.
        await session.rollback()
        result = await session.execute(
            select(ForecastExplanation).where(ForecastExplanation.forecast_id == forecast_id)
        )
        row = result.scalar_one()
    return row
