"""RiskAppetiteService — composite 0..100 risk-on score.

Inputs:
  VIX (VIXCLS)              — inverse: high vol = risk off
  DXY (DTWEXBGS)            — inverse: strong dollar = risk off
  US10Y (DGS10)             — inverse: rising yields = risk off (for crypto)
  HY spreads (BAMLH0A0HYM2) — inverse: wide spreads = risk off
  NASDAQ momentum (30d)     — direct: rising = risk on
  SP500 momentum (30d)      — direct: rising = risk on
  BTC momentum (30d)        — direct: rising = risk on

Components missing data are skipped and weights renormalised.
"""
from __future__ import annotations

import logging
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.services.macro_reader import (
    _scale01,
    get_macro_latest,
    get_price_momentum,
)

logger = logging.getLogger(__name__)


# Per-input weight + (low, high, invert).
# `invert=True` means lower input = higher risk-on score (after normalisation).
_INPUTS = {
    # macro_factor inputs by raw value
    "vix":                ("level", 0.18, (10.0, 40.0), True),
    "dxy":                ("level", 0.15, (95.0, 110.0), True),
    "us10y":              ("level", 0.12, (3.0, 5.5), True),
    "high_yield_spreads": ("level", 0.15, (3.0, 8.0), True),
    # price-momentum inputs (30d % change)
    "nasdaq_mom":         ("momentum", 0.15, (-15.0, 15.0), False),
    "sp500_mom":          ("momentum", 0.10, (-10.0, 10.0), False),
    "btc_mom":            ("momentum", 0.15, (-25.0, 25.0), False),
}


async def compute_risk_overview(session: AsyncSession) -> dict[str, Any]:
    components: dict[str, Any] = {}
    missing: list[str] = []
    score_num = 0.0
    weight_sum = 0.0

    # Resolve raw values
    macro_keys = [k for k, (kind, _, _, _) in _INPUTS.items() if kind == "level"]
    macro_vals = {}
    for k in macro_keys:
        latest = await get_macro_latest(session, k)
        if latest.missing or latest.value is None:
            missing.append(k)
            macro_vals[k] = None
            components[k] = {"value": None, "missing": True}
        else:
            macro_vals[k] = latest.value
            components[k] = {
                "value": latest.value,
                "as_of": latest.as_of.isoformat() if latest.as_of else None,
                "trend": latest.trend,
                "missing": False,
            }

    # Momentum inputs
    nasdaq_mom = await get_price_momentum(session, "NASDAQ", 30)
    sp500_mom = await get_price_momentum(session, "SP500", 30)
    btc_mom = await get_price_momentum(session, "BTC", 30)

    momentum_vals = {"nasdaq_mom": nasdaq_mom, "sp500_mom": sp500_mom, "btc_mom": btc_mom}
    for k, v in momentum_vals.items():
        if v is None:
            missing.append(k)
            components[k] = {"value": None, "missing": True}
        else:
            components[k] = {"value": v, "missing": False}

    # Score
    for k, (kind, weight, (lo, hi), invert) in _INPUTS.items():
        v = macro_vals.get(k) if kind == "level" else momentum_vals.get(k)
        if v is None:
            continue
        norm = _scale01(v, lo, hi)
        contribution = (1.0 - norm) if invert else norm
        score_num += contribution * weight
        weight_sum += weight

    score = (score_num / weight_sum * 100.0) if weight_sum > 0 else None

    if score is None:
        regime = "unknown"
        explanation = (
            "Risk-appetite score unavailable — no inputs ingested yet. Run macro "
            "and price backfill (VIX, DXY, US10Y, NASDAQ, SP500, BTC)."
        )
    else:
        if score >= 65:
            regime = "risk_on"
        elif score >= 50:
            regime = "neutral_risk_on"
        elif score >= 35:
            regime = "neutral_risk_off"
        else:
            regime = "risk_off"
        bits = []
        if components.get("vix", {}).get("value") is not None:
            bits.append(f"VIX {components['vix']['value']:.1f}")
        if components.get("dxy", {}).get("value") is not None:
            bits.append(f"DXY {components['dxy']['value']:.1f}")
        if nasdaq_mom is not None:
            bits.append(f"NASDAQ 30d {nasdaq_mom:+.1f}%")
        if btc_mom is not None:
            bits.append(f"BTC 30d {btc_mom:+.1f}%")
        explanation = (
            f"Composite risk-appetite score = {score:.0f}/100 ({regime}). " +
            " · ".join(bits) +
            ". Higher scores indicate market conditions favourable for risk continuation."
        )
        if missing:
            explanation += f" Missing inputs: {', '.join(missing)}."

    return {
        "risk_score": score,
        "regime": regime,
        "components": components,
        "missing_data": missing,
        "explanation": explanation,
    }


async def compute_risk_score(session: AsyncSession) -> dict[str, Any]:
    full = await compute_risk_overview(session)
    return {
        "risk_score": full["risk_score"],
        "regime": full["regime"],
        "missing_data": full["missing_data"],
        "explanation": full["explanation"],
    }
