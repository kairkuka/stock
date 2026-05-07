"""ConvictionService — composite conviction score for a forecasted setup.

Conviction goes beyond probability/confidence: it asks "how aligned is the
underlying picture?" We grade alignment across macro, liquidity, risk
appetite, derivatives, events, data quality, regime confidence, and agent
agreement, and combine them into a single 0..100 score with a discrete level.

Missing inputs WEAKEN conviction (they contribute 0 to the numerator) but
never break the output. Score is always defined.

Public API
----------
build_conviction_score(session, asset_symbol, horizon_days=7) → dict
"""
from __future__ import annotations

import logging
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.forecast import Forecast
from app.services.crypto_regime_service import detect_crypto_regime
from app.services.liquidity_service import compute_liquidity_score
from app.services.macro_reader import get_price_momentum
from app.services.risk_appetite_service import compute_risk_score

logger = logging.getLogger(__name__)


# Per-component weights (sum doesn't have to == 1; we normalise by present-weight).
_WEIGHTS = {
    "consensus_agreement":  0.15,
    "macro_alignment":      0.15,
    "liquidity_alignment":  0.15,
    "risk_alignment":       0.15,
    "derivatives_alignment":0.05,
    "event_alignment":      0.05,
    "data_quality":         0.10,
    "regime_confidence":    0.10,
    "agent_agreement":      0.10,
}


def _level(score: float) -> str:
    if score < 20: return "very_low"
    if score < 40: return "low"
    if score < 60: return "medium"
    if score < 80: return "high"
    return "extreme"


def _direction_sign(direction: str | None) -> int:
    if direction in ("up", "bullish", "positive"): return 1
    if direction in ("down", "bearish", "negative"): return -1
    return 0


async def _get_latest_forecast(session: AsyncSession, asset_symbol: str, horizon_days: int) -> Forecast | None:
    stmt = (
        select(Forecast)
        .where(Forecast.asset_symbol == asset_symbol, Forecast.horizon_days == horizon_days)
        .order_by(Forecast.generated_at.desc())
        .limit(1)
    )
    return (await session.execute(stmt)).scalar_one_or_none()


async def _consensus_agreement(session: AsyncSession, forecast: Forecast | None) -> float | None:
    """Higher when forecast model components agree.

    Uses forecast.confidence_breakdown — the spread of component scores is a
    direct proxy for disagreement. Lower spread = higher agreement.
    """
    if forecast is None or not forecast.confidence_breakdown:
        return None
    vals = [float(v) for v in forecast.confidence_breakdown.values() if v is not None]
    if len(vals) < 2:
        return None
    spread = max(vals) - min(vals)
    return max(0.0, min(1.0, 1.0 - spread))


async def _macro_alignment(session: AsyncSession, forecast_dir: int, asset_symbol: str) -> float | None:
    """How well do the key macro factors align with the forecast direction?

    For BTC/ETH we use BTC's macro-dominant relations:
      - DXY ↓, real_yields ↓, us10y ↓, fed_rate ↓, vix ↓ → bullish
      - NASDAQ ↑ → bullish
    Returns 0..1 representing % of factors trending in direction.
    """
    from app.services.macro_reader import get_macro_latest  # noqa: PLC0415

    keys_neg_for_btc = ["dxy", "real_yields", "us10y", "fed_rate", "vix"]
    keys_pos_for_btc = ["nasdaq"]

    aligned = 0
    total = 0
    for k in keys_neg_for_btc:
        latest = await get_macro_latest(session, k)
        if latest.missing or latest.change is None:
            continue
        total += 1
        contributing_dir = -1 if latest.change > 0 else 1  # rising "neg-for-BTC" = bearish for BTC
        if forecast_dir == 0 or contributing_dir == forecast_dir:
            aligned += 1

    for k in keys_pos_for_btc:
        latest = await get_macro_latest(session, k)
        if latest.missing or latest.change is None:
            continue
        total += 1
        contributing_dir = 1 if latest.change > 0 else -1
        if forecast_dir == 0 or contributing_dir == forecast_dir:
            aligned += 1

    # Also consider price momentum of the asset itself (proxy for macro vs price agreement)
    mom = await get_price_momentum(session, asset_symbol, 30)
    if mom is not None:
        total += 1
        mom_dir = 1 if mom > 0 else -1
        if forecast_dir == 0 or mom_dir == forecast_dir:
            aligned += 1

    if total == 0:
        return None
    return aligned / total


async def _scalar_alignment(score: float | None, forecast_dir: int) -> float | None:
    """Map a 0..100 condition score against the forecast direction.

    Higher score = bullish backdrop. If forecast is bullish, conviction tracks
    the score directly; if bearish, conviction tracks (100 - score).
    """
    if score is None:
        return None
    s = max(0.0, min(100.0, score)) / 100.0
    if forecast_dir == 1:    return s
    if forecast_dir == -1:   return 1.0 - s
    # neutral forecast: alignment is "moderate" by definition
    return 0.5


async def _derivatives_alignment(session: AsyncSession, forecast_dir: int) -> float | None:
    """Lower leverage_risk_score is better for sustained moves in either direction."""
    from app.services.crypto_derivatives_service import get_derivatives_overview  # noqa: PLC0415
    derivs = await get_derivatives_overview(session)
    risk = derivs.get("leverage_risk_score")
    if risk is None:
        return None
    # Risk score 0..100 (higher = worse positioning). Alignment = 1 - normalised risk.
    return max(0.0, min(1.0, 1.0 - (risk / 100.0)))


async def _event_alignment(session: AsyncSession, forecast_dir: int, asset_symbol: str) -> float | None:
    """How well does the recent-event sentiment match the forecast direction?"""
    try:
        from app.services.event_service import get_recent_events_for_asset  # noqa: PLC0415
        events = await get_recent_events_for_asset(session, asset_symbol, days=7, limit=10)
    except Exception:
        return None
    if not events:
        return None
    pos = sum(1 for e in events if (e.get("sentiment") or "").lower() == "positive")
    neg = sum(1 for e in events if (e.get("sentiment") or "").lower() == "negative")
    n = len(events)
    if n == 0:
        return None
    net = (pos - neg) / n  # in [-1, 1]
    if forecast_dir == 0:
        return 0.5
    return max(0.0, min(1.0, 0.5 + 0.5 * net * forecast_dir))


async def _data_quality(session: AsyncSession, asset_symbol: str) -> float | None:
    try:
        from app.services.data_quality_service import get_latest_quality_check  # noqa: PLC0415
        dq = await get_latest_quality_check(session, asset_symbol)
        if dq is None:
            return None
        return max(0.0, min(1.0,
            0.4 * float(dq.freshness_score)
            + 0.4 * float(dq.completeness_score)
            + 0.2 * float(dq.reliability_score)
        ))
    except Exception:
        return None


async def build_conviction_score(
    session: AsyncSession,
    asset_symbol: str,
    horizon_days: int = 7,
) -> dict[str, Any]:
    forecast = await _get_latest_forecast(session, asset_symbol, horizon_days)
    forecast_dir = _direction_sign(forecast.direction if forecast else None)

    # Pull all components in sequence (not async-parallel because they share the session).
    consensus_agreement   = await _consensus_agreement(session, forecast)
    macro_alignment       = await _macro_alignment(session, forecast_dir, asset_symbol)

    liq = await compute_liquidity_score(session)
    liquidity_alignment = await _scalar_alignment(liq.get("liquidity_score"), forecast_dir)

    risk = await compute_risk_score(session)
    risk_alignment = await _scalar_alignment(risk.get("risk_score"), forecast_dir)

    derivatives_alignment = await _derivatives_alignment(session, forecast_dir)
    event_alignment       = await _event_alignment(session, forecast_dir, asset_symbol)
    data_quality          = await _data_quality(session, asset_symbol)

    regime = await detect_crypto_regime(session)
    regime_confidence = float(regime.get("confidence") or 0.0)

    # Agent agreement: 1 - normalised confidence_spread from a quick orchestrator run.
    agent_agreement: float | None = None
    try:
        from app.services.agents.orchestrator import gather_context, run_agents  # noqa: PLC0415
        ctx = await gather_context(session, "Conviction probe", asset_symbol, None, "global")
        ag = await run_agents(f"Outlook for {asset_symbol}", ctx)
        spread = float(ag["consensus"].get("confidence_spread") or 0.0)
        agent_agreement = max(0.0, min(1.0, 1.0 - spread))
    except Exception:
        # Agent orchestration is optional — never block conviction on it.
        agent_agreement = None

    components: dict[str, float | None] = {
        "consensus_agreement":   consensus_agreement,
        "macro_alignment":       macro_alignment,
        "liquidity_alignment":   liquidity_alignment,
        "risk_alignment":        risk_alignment,
        "derivatives_alignment": derivatives_alignment,
        "event_alignment":       event_alignment,
        "data_quality":          data_quality,
        "regime_confidence":     regime_confidence,
        "agent_agreement":       agent_agreement,
    }

    # Combine: weighted sum normalised by present-weight.
    score_num = 0.0
    weight_present = 0.0
    missing: list[str] = []
    for k, v in components.items():
        w = _WEIGHTS[k]
        if v is None:
            missing.append(k)
            continue
        score_num += v * w
        weight_present += w

    raw_score = (score_num / weight_present * 100.0) if weight_present > 0 else 0.0

    # Penalty for missing components: each missing input shaves a small amount,
    # because conviction in a partially-blind setup should not be high.
    penalty = min(25.0, len(missing) * 3.0)
    score = max(0.0, raw_score - penalty)
    level = _level(score)

    explanation = _explain_conviction(level, components, regime, forecast)

    return {
        "asset_symbol":         asset_symbol,
        "horizon_days":         horizon_days,
        "conviction_score":     round(score, 1),
        "conviction_level":     level,
        "conviction_explanation": explanation,
        "components":           {k: (round(v, 3) if v is not None else None) for k, v in components.items()},
        "weights":              _WEIGHTS,
        "missing_components":   missing,
        "missing_penalty":      round(penalty, 1),
        "regime":               {"key": regime.get("regime_key"), "label": regime.get("label"),
                                  "confidence": regime.get("confidence")},
        "forecast": (
            {"direction": forecast.direction, "probability": float(forecast.probability),
             "confidence": float(forecast.confidence)} if forecast else None
        ),
    }


def _explain_conviction(level: str, components: dict[str, float | None], regime: dict, forecast: Forecast | None) -> str:
    bits: list[str] = []
    if forecast is None:
        bits.append("No active forecast for this asset/horizon.")
    else:
        bits.append(
            f"Forecast: {forecast.direction} "
            f"({int(float(forecast.probability) * 100)}% prob, "
            f"{int(float(forecast.confidence) * 100)}% confidence)."
        )

    strong: list[str] = []
    weak:   list[str] = []
    LABEL = {
        "consensus_agreement":   "consensus agreement",
        "macro_alignment":       "macro alignment",
        "liquidity_alignment":   "liquidity alignment",
        "risk_alignment":        "risk-appetite alignment",
        "derivatives_alignment": "derivatives positioning",
        "event_alignment":       "event sentiment",
        "data_quality":          "data quality",
        "regime_confidence":     "regime confidence",
        "agent_agreement":       "agent agreement",
    }
    for k, v in components.items():
        if v is None:
            continue
        label = LABEL[k]
        if v >= 0.7:
            strong.append(label)
        elif v < 0.4:
            weak.append(label)

    if strong:
        bits.append("Supporting: " + ", ".join(strong) + ".")
    if weak:
        bits.append("Pushing back: " + ", ".join(weak) + ".")
    if regime.get("label") and regime.get("regime_key") != "neutral":
        bits.append(f"Regime: {regime['label']} (conf {int(float(regime.get('confidence') or 0) * 100)}%).")

    bits.append({
        "extreme":  "Extreme conviction — broad cross-signal alignment.",
        "high":     "High conviction — most signals point the same way.",
        "medium":   "Medium conviction — mixed but tilted setup.",
        "low":      "Low conviction — conflicting signals.",
        "very_low": "Very low conviction — weak or contradictory backdrop.",
    }[level])

    return " ".join(bits)
