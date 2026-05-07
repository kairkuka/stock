"""LiquidityService — computes a composite dollar-liquidity score.

Inputs (all from macro_factors via FRED):
  M2 (M2SL), Fed balance sheet (WALCL), Reverse Repo (RRPONTSYD),
  Bank reserves (WRESBAL), Broad dollar (DTWEXBGS).

Score in [0, 100]:
  +30  M2 YoY change (positive expands)
  +25  Fed BS YoY change (positive expands; QT contracts)
  -15  RRP YoY change (positive drains liquidity)
  +15  Bank reserves YoY change (positive expands)
  -15  DXY YoY change (stronger USD tightens global liquidity)

Components missing data are skipped and the remaining weights are renormalised.
If everything is missing, score is None and `missing_data` lists the gaps.
"""
from __future__ import annotations

import logging
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.services.macro_reader import (
    MacroLatest,
    _scale01,
    get_macro_latest,
    get_macro_yoy_change,
)

logger = logging.getLogger(__name__)


_KEYS = ["m2", "fed_balance_sheet", "reverse_repo", "bank_reserves", "dxy"]
_WEIGHTS = {"m2": 0.30, "fed_balance_sheet": 0.25, "reverse_repo": -0.15,
            "bank_reserves": 0.15, "dxy": -0.15}

# YoY change ranges that map to score = 0 / 1 (clipped outside).
# All in percent.
_RANGES = {
    "m2":                ( -5.0,  10.0),
    "fed_balance_sheet": ( -8.0,   8.0),
    "reverse_repo":      ( -50.0, 50.0),
    "bank_reserves":     ( -15.0, 15.0),
    "dxy":               ( -10.0, 10.0),
}


async def compute_liquidity_overview(session: AsyncSession) -> dict[str, Any]:
    """Build the full liquidity overview dict including the composite score."""
    components: dict[str, Any] = {}
    missing: list[str] = []

    score_num = 0.0
    weight_sum = 0.0

    for key in _KEYS:
        latest: MacroLatest = await get_macro_latest(session, key)
        yoy = await get_macro_yoy_change(session, key) if not latest.missing else None

        components[key] = {
            "value": latest.value,
            "as_of": latest.as_of.isoformat() if latest.as_of else None,
            "yoy_pct": yoy,
            "trend": latest.trend,
            "missing": latest.missing,
        }
        if latest.missing or yoy is None:
            missing.append(key)
            continue

        lo, hi = _RANGES[key]
        norm = _scale01(yoy, lo, hi)  # 0..1
        weight = _WEIGHTS[key]
        # For negative-weight components (RRP, DXY), invert the score contribution
        contribution = norm if weight >= 0 else (1 - norm)
        score_num += contribution * abs(weight)
        weight_sum += abs(weight)

    score = (score_num / weight_sum * 100.0) if weight_sum > 0 else None

    if score is None:
        explanation = (
            "Liquidity score unavailable — no FRED inputs ingested yet. "
            "Run the macro backfill to populate M2, WALCL, RRP, reserves, and DXY."
        )
        regime_label = "unknown"
    else:
        if score >= 65:
            regime_label = "expansive"
        elif score >= 50:
            regime_label = "neutral_expansive"
        elif score >= 35:
            regime_label = "neutral_tight"
        else:
            regime_label = "tight"
        bits = []
        m2_yoy = components["m2"]["yoy_pct"]
        fbs_yoy = components["fed_balance_sheet"]["yoy_pct"]
        rrp_yoy = components["reverse_repo"]["yoy_pct"]
        dxy_yoy = components["dxy"]["yoy_pct"]
        if m2_yoy is not None:
            bits.append(f"M2 YoY {m2_yoy:+.1f}%")
        if fbs_yoy is not None:
            bits.append(f"Fed BS YoY {fbs_yoy:+.1f}%")
        if rrp_yoy is not None:
            bits.append(f"RRP YoY {rrp_yoy:+.1f}%")
        if dxy_yoy is not None:
            bits.append(f"DXY YoY {dxy_yoy:+.1f}%")
        explanation = (
            f"Composite dollar-liquidity score = {score:.0f}/100 ({regime_label}). "
            + " · ".join(bits)
            + ". Higher scores indicate ample liquidity for risk assets including BTC/ETH."
        )
        if missing:
            explanation += f" Missing inputs: {', '.join(missing)}."

    return {
        "liquidity_score": score,
        "regime": regime_label,
        "components": components,
        "missing_data": missing,
        "explanation": explanation,
    }


async def compute_liquidity_score(session: AsyncSession) -> dict[str, Any]:
    """Return only the score + explanation (lighter response)."""
    full = await compute_liquidity_overview(session)
    return {
        "liquidity_score": full["liquidity_score"],
        "regime": full["regime"],
        "missing_data": full["missing_data"],
        "explanation": full["explanation"],
    }
