"""
Scenario (what-if) simulation engine.

Reuses the exact signal + forecast maths from the prediction engine without any
DB writes.  The only DB reads are the same ones the prediction engine does:
  - price history
  - factor relations

Override semantics
------------------
Each override value is a *relative delta*: `{"fed_rate": +0.01}` means
"simulate as if the fed_rate factor is 1 % higher than today".

The adjusted factor score is computed by re-weighting each relation:

    adjusted_contribution = sign(rel.type) × rel.weight × (1 + delta) / total_weight

A +1 % change on a *negative* relation (e.g. fed_rate → BTC) therefore shifts
the factor score further negative; a +1 % change on a *positive* relation
shifts it further positive.  Momentum is left unchanged (it is price-derived
and not affected by macro-factor overrides).

Confidence penalty
------------------
Each override adds a small epistemic penalty (0.03 per key, capped at 0.15)
because the scenario is counterfactual and less certain than the baseline.
"""

import dataclasses
import logging
from dataclasses import replace

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.asset import Asset
from app.schemas.scenario import ScenarioOut, ScenarioRequest, ForecastSnapshot, ScenarioDelta
from app.services.prediction import (
    _HORIZON_BLEND,
    _MAX_VOL_PENALTY,
    _VOL_PENALTY_SCALE,
    _MAX_DATA_PENALTY,
    _BASE_CONFIDENCE,
    _NO_FACTORS_PENALTY,
    _DIRECTION_THRESHOLD,
    _PROB_SENSITIVITY,
    build_forecast_calc,
)
from app.services.signals import SignalContext, build_signal_context
from sqlalchemy import select

logger = logging.getLogger(__name__)

# Epistemic penalty per override key applied to scenario confidence.
_OVERRIDE_CONFIDENCE_PENALTY = 0.03
_MAX_OVERRIDE_PENALTY = 0.15

_SIGN_MAP = {"positive": 1.0, "negative": -1.0, "mixed": 0.0}

# Human-readable labels (mirrors explanation.py without importing it).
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
    "geopolitical_risk":      "geopolitical risk",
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
    "recession_risk":         "recession probability",
    "unemployment":           "US unemployment rate",
    "wage_growth":            "US wage growth",
    "gdp_growth":             "GDP growth rate",
}


def _factor_label(key: str) -> str:
    return _FACTOR_LABELS.get(key, key.replace("_", " "))


# ── override application ──────────────────────────────────────────────────────

def _apply_overrides(ctx: SignalContext, overrides: dict[str, float], horizon_days: int) -> SignalContext:
    """
    Return a new SignalContext with factor_score and combined_score recomputed
    after applying overrides.  Momentum is untouched.
    """
    relations = ctx.relations
    total_weight = sum(float(r.weight) for r in relations)

    if total_weight > 0 and relations:
        adjusted = sum(
            _SIGN_MAP[r.relationship_type] * float(r.weight) * (1.0 + overrides.get(r.factor_key, 0.0))
            for r in relations
        )
        new_factor_score = round(adjusted / total_weight, 4)
    else:
        new_factor_score = 0.0

    w_mom, w_fac = _HORIZON_BLEND[horizon_days]
    new_combined = round(w_mom * ctx.momentum_score + w_fac * new_factor_score, 4)

    return replace(ctx, factor_score=new_factor_score, combined_score=new_combined)


# ── confidence adjustment ─────────────────────────────────────────────────────

def _scenario_confidence(baseline_confidence: float, n_overrides: int) -> float:
    """Apply epistemic penalty for counterfactual uncertainty."""
    penalty = min(_MAX_OVERRIDE_PENALTY, n_overrides * _OVERRIDE_CONFIDENCE_PENALTY)
    return round(max(0.05, baseline_confidence - penalty), 4)


# ── impact explanation ────────────────────────────────────────────────────────

def _build_impact_explanation(
    asset_symbol: str,
    ctx: SignalContext,
    overrides: dict[str, float],
) -> list[str]:
    relation_by_key = {r.factor_key: r for r in ctx.relations}
    lines: list[str] = []

    for factor_key, delta in overrides.items():
        label = _factor_label(factor_key)
        pct = abs(delta) * 100
        direction_word = "higher" if delta > 0 else "lower"
        change_phrase = f"{direction_word} {label} ({delta * 100:+.1f}%)"

        rel = relation_by_key.get(factor_key)
        if rel is None:
            lines.append(
                f"{change_phrase}: {label} has no defined relationship with "
                f"{asset_symbol} — override has no effect on the factor score."
            )
            continue

        sign = _SIGN_MAP[rel.relationship_type]
        # Effective directional push: sign of (sign_of_relation × sign_of_delta)
        net_sign = sign * (1.0 if delta > 0 else -1.0)

        if rel.relationship_type == "mixed":
            lines.append(
                f"{change_phrase}: {label} has a mixed relationship with "
                f"{asset_symbol}; directional effect is ambiguous."
            )
        elif net_sign > 0:
            lines.append(
                f"{change_phrase}: {label} is a bullish driver for {asset_symbol} — "
                f"this shift adds positive pressure (weight {float(rel.weight):.2f})."
            )
        else:
            lines.append(
                f"{change_phrase}: {label} is a bearish driver for {asset_symbol} — "
                f"this shift adds negative pressure (weight {float(rel.weight):.2f})."
            )

    return lines


# ── snapshot helpers ──────────────────────────────────────────────────────────

def _snapshot(fc_calc, ctx: SignalContext) -> ForecastSnapshot:
    return ForecastSnapshot(
        direction=fc_calc.direction,
        probability=round(fc_calc.probability, 4),
        confidence=round(fc_calc.confidence, 4),
        expected_min_price=round(fc_calc.expected_min_price, 8) if fc_calc.expected_min_price else None,
        expected_max_price=round(fc_calc.expected_max_price, 8) if fc_calc.expected_max_price else None,
    )


# ── public entrypoint ─────────────────────────────────────────────────────────

async def simulate_scenario(
    session: AsyncSession,
    request: ScenarioRequest,
) -> ScenarioOut:
    # Asset existence check.
    asset_result = await session.execute(select(Asset).where(Asset.symbol == request.asset_symbol))
    if not asset_result.scalar_one_or_none():
        raise ValueError(f"Asset '{request.asset_symbol}' not found")

    # Build baseline signals — same DB queries as the prediction engine.
    baseline_ctx = await build_signal_context(
        session, request.asset_symbol, request.horizon_days, _HORIZON_BLEND
    )

    # Baseline forecast (no DB write).
    baseline_fc = build_forecast_calc(request.horizon_days, baseline_ctx)

    # Scenario: recomputed context with overrides applied.
    scenario_ctx = _apply_overrides(baseline_ctx, request.overrides, request.horizon_days)
    scenario_fc = build_forecast_calc(request.horizon_days, scenario_ctx)

    # Apply confidence penalty for counterfactual uncertainty.
    scenario_confidence = _scenario_confidence(baseline_fc.confidence, len(request.overrides))

    # Build output.
    baseline_snap = _snapshot(baseline_fc, baseline_ctx)
    scenario_snap = ForecastSnapshot(
        direction=scenario_fc.direction,
        probability=round(scenario_fc.probability, 4),
        confidence=scenario_confidence,
        expected_min_price=round(scenario_fc.expected_min_price, 8) if scenario_fc.expected_min_price else None,
        expected_max_price=round(scenario_fc.expected_max_price, 8) if scenario_fc.expected_max_price else None,
    )

    delta = ScenarioDelta(
        probability_change=round(scenario_snap.probability - baseline_snap.probability, 4),
        confidence_change=round(scenario_confidence - baseline_fc.confidence, 4),
        direction_changed=scenario_snap.direction != baseline_snap.direction,
    )

    impact = _build_impact_explanation(request.asset_symbol, baseline_ctx, request.overrides)

    logger.info(
        "[scenario] %s h=%dd  overrides=%d  baseline=%s(%.3f)  scenario=%s(%.3f)",
        request.asset_symbol, request.horizon_days, len(request.overrides),
        baseline_snap.direction, baseline_snap.probability,
        scenario_snap.direction, scenario_snap.probability,
    )

    return ScenarioOut(
        asset_symbol=request.asset_symbol,
        horizon_days=request.horizon_days,
        baseline=baseline_snap,
        scenario=scenario_snap,
        delta=delta,
        applied_overrides=request.overrides,
        impact_explanation=impact,
    )
