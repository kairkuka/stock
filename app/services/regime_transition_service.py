"""RegimeTransitionService — heuristic detection of regime turns.

We don't (yet) persist regime detections, so transitions are detected by
contrasting recent and older macro signals. Each transition pair has its
own signal-firing logic; "transition_strength" measures how many of the
expected signals are firing.

Tracked transitions:
  liquidity_tightening → liquidity_expansion
  liquidity_expansion  → liquidity_tightening
  risk_off             → risk_on
  risk_on              → risk_off
  dollar_strength      → dollar_weakness
  dollar_weakness      → dollar_strength
  inflation_shock      → stabilization

A transition increases "attention" because regime turns historically precede
larger moves. Output includes a `historical_rarity` indicator.

Public API
----------
detect_regime_transition(session) → dict
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.macro_factor import MacroFactor
from app.services.macro_reader import get_macro_yoy_change, get_price_momentum

logger = logging.getLogger(__name__)


@dataclass
class _Window:
    """Average value of a macro factor over a date window."""
    factor_key: str
    value: float | None


async def _avg_in_window(
    session: AsyncSession, factor_key: str, days_back_from: int, days_back_to: int,
) -> float | None:
    """Average value of `factor_key` over [today - days_back_from, today - days_back_to]."""
    today = date.today()
    start = today - timedelta(days=days_back_from)
    end = today - timedelta(days=days_back_to)
    rows = (await session.execute(
        select(MacroFactor.value)
        .where(MacroFactor.factor_key == factor_key, MacroFactor.date >= start, MacroFactor.date <= end)
    )).all()
    if not rows:
        return None
    vals = [float(r[0]) for r in rows]
    return sum(vals) / len(vals)


async def _delta_recent_vs_older(
    session: AsyncSession, factor_key: str,
    recent_window: tuple[int, int] = (30, 0),
    older_window: tuple[int, int] = (90, 60),
) -> float | None:
    """Diff = recent_avg - older_avg. Positive = factor rose, negative = fell."""
    recent = await _avg_in_window(session, factor_key, *recent_window)
    older = await _avg_in_window(session, factor_key, *older_window)
    if recent is None or older is None:
        return None
    return recent - older


_TRANSITION_LABELS = {
    "liquidity_tightening_to_expansion": "Liquidity Tightening → Expansion",
    "liquidity_expansion_to_tightening": "Liquidity Expansion → Tightening",
    "risk_off_to_risk_on":               "Risk-Off → Risk-On",
    "risk_on_to_risk_off":               "Risk-On → Risk-Off",
    "dollar_strength_to_weakness":       "Dollar Strength → Weakness",
    "dollar_weakness_to_strength":       "Dollar Weakness → Strength",
    "inflation_shock_to_stabilization":  "Inflation Shock → Stabilization",
}

# Approximate historical rarity, used to bump attention when a turn fires.
_RARITY = {
    "liquidity_tightening_to_expansion": "rare",
    "liquidity_expansion_to_tightening": "uncommon",
    "risk_off_to_risk_on":               "common",
    "risk_on_to_risk_off":               "common",
    "dollar_strength_to_weakness":       "uncommon",
    "dollar_weakness_to_strength":       "uncommon",
    "inflation_shock_to_stabilization":  "rare",
}


async def detect_regime_transition(session: AsyncSession) -> dict[str, Any]:
    """Detect the most likely active regime transition (if any).

    Returns the transition with the highest signal-firing rate. If nothing fires
    above threshold, returns a "no transition" record (transition_strength=0).
    """
    # ── pull deltas / momenta we'll use across multiple transition rules ───
    rrp_yoy = await get_macro_yoy_change(session, "reverse_repo")
    m2_yoy = await get_macro_yoy_change(session, "m2")
    fbs_yoy = await get_macro_yoy_change(session, "fed_balance_sheet")
    dxy_delta = await _delta_recent_vs_older(session, "dxy")
    vix_delta = await _delta_recent_vs_older(session, "vix")
    real_yields_delta = await _delta_recent_vs_older(session, "real_yields")
    us10y_delta = await _delta_recent_vs_older(session, "us10y")
    cpi_delta = await _delta_recent_vs_older(session, "cpi")
    core_cpi_delta = await _delta_recent_vs_older(session, "core_cpi")
    btc_30 = await get_price_momentum(session, "BTC", 30)
    nasdaq_30 = await get_price_momentum(session, "NASDAQ", 30)
    sp500_30 = await get_price_momentum(session, "SP500", 30)

    candidates: list[dict[str, Any]] = []

    # ── liquidity_tightening_to_expansion ───────────────────────────────────
    fired = []
    expected = 0
    if m2_yoy is not None:
        expected += 1
        if m2_yoy > 0: fired.append(f"M2 YoY positive ({m2_yoy:+.1f}%)")
    if fbs_yoy is not None:
        expected += 1
        if fbs_yoy > 0: fired.append(f"Fed BS YoY positive ({fbs_yoy:+.1f}%)")
    if rrp_yoy is not None:
        expected += 1
        if rrp_yoy < -10: fired.append(f"RRP draining ({rrp_yoy:+.1f}%)")
    if dxy_delta is not None:
        expected += 1
        if dxy_delta < 0: fired.append(f"DXY rolling lower ({dxy_delta:+.2f})")
    if expected > 0:
        candidates.append({
            "transition_key": "liquidity_tightening_to_expansion",
            "transition_direction": "easing",
            "fired": fired, "expected": expected,
        })

    # ── liquidity_expansion_to_tightening ───────────────────────────────────
    fired = []; expected = 0
    if m2_yoy is not None:
        expected += 1
        if m2_yoy < 0: fired.append(f"M2 YoY negative ({m2_yoy:+.1f}%)")
    if fbs_yoy is not None:
        expected += 1
        if fbs_yoy < 0: fired.append(f"Fed BS YoY negative ({fbs_yoy:+.1f}%)")
    if rrp_yoy is not None:
        expected += 1
        if rrp_yoy > 10: fired.append(f"RRP rising ({rrp_yoy:+.1f}%)")
    if real_yields_delta is not None:
        expected += 1
        if real_yields_delta > 0.05: fired.append(f"Real yields up ({real_yields_delta:+.2f})")
    if expected > 0:
        candidates.append({
            "transition_key": "liquidity_expansion_to_tightening",
            "transition_direction": "tightening",
            "fired": fired, "expected": expected,
        })

    # ── risk_off_to_risk_on ─────────────────────────────────────────────────
    fired = []; expected = 0
    if vix_delta is not None:
        expected += 1
        if vix_delta < 0: fired.append(f"VIX dropping ({vix_delta:+.2f})")
    if dxy_delta is not None:
        expected += 1
        if dxy_delta < 0: fired.append(f"DXY softening ({dxy_delta:+.2f})")
    if nasdaq_30 is not None:
        expected += 1
        if nasdaq_30 > 0: fired.append(f"NASDAQ +{nasdaq_30:.1f}% 30d")
    if btc_30 is not None:
        expected += 1
        if btc_30 > 0: fired.append(f"BTC +{btc_30:.1f}% 30d")
    if expected > 0:
        candidates.append({
            "transition_key": "risk_off_to_risk_on",
            "transition_direction": "risk-on",
            "fired": fired, "expected": expected,
        })

    # ── risk_on_to_risk_off ─────────────────────────────────────────────────
    fired = []; expected = 0
    if vix_delta is not None:
        expected += 1
        if vix_delta > 0: fired.append(f"VIX rising ({vix_delta:+.2f})")
    if dxy_delta is not None:
        expected += 1
        if dxy_delta > 0: fired.append(f"DXY strengthening ({dxy_delta:+.2f})")
    if sp500_30 is not None:
        expected += 1
        if sp500_30 < 0: fired.append(f"SP500 {sp500_30:+.1f}% 30d")
    if btc_30 is not None:
        expected += 1
        if btc_30 < 0: fired.append(f"BTC {btc_30:+.1f}% 30d")
    if expected > 0:
        candidates.append({
            "transition_key": "risk_on_to_risk_off",
            "transition_direction": "risk-off",
            "fired": fired, "expected": expected,
        })

    # ── dollar_strength_to_weakness ─────────────────────────────────────────
    if dxy_delta is not None:
        candidates.append({
            "transition_key": "dollar_strength_to_weakness",
            "transition_direction": "USD weaker",
            "fired": [f"DXY rolling lower ({dxy_delta:+.2f})"] if dxy_delta < -0.5 else [],
            "expected": 1,
        })
        candidates.append({
            "transition_key": "dollar_weakness_to_strength",
            "transition_direction": "USD stronger",
            "fired": [f"DXY rising ({dxy_delta:+.2f})"] if dxy_delta > 0.5 else [],
            "expected": 1,
        })

    # ── inflation_shock_to_stabilization ────────────────────────────────────
    fired = []; expected = 0
    if cpi_delta is not None:
        expected += 1
        if cpi_delta < 0: fired.append(f"CPI cooling ({cpi_delta:+.2f})")
    if core_cpi_delta is not None:
        expected += 1
        if core_cpi_delta < 0: fired.append(f"Core CPI cooling ({core_cpi_delta:+.2f})")
    if us10y_delta is not None:
        expected += 1
        if us10y_delta < 0: fired.append(f"10Y yields easing ({us10y_delta:+.2f})")
    if expected > 0:
        candidates.append({
            "transition_key": "inflation_shock_to_stabilization",
            "transition_direction": "disinflation",
            "fired": fired, "expected": expected,
        })

    # ── pick the strongest ──────────────────────────────────────────────────
    def _strength(c: dict) -> float:
        return (len(c["fired"]) / c["expected"]) if c["expected"] else 0.0

    # Discard candidates with too few available inputs — a single firing signal
    # shouldn't hit 100% strength when most inputs are missing. We keep the
    # one-input-by-design dollar transitions on a separate path.
    SINGLE_INPUT = {"dollar_strength_to_weakness", "dollar_weakness_to_strength"}
    candidates = [c for c in candidates if c["transition_key"] in SINGLE_INPUT or c["expected"] >= 2]

    if not candidates:
        return _no_transition(reason="No macro inputs available.")

    candidates.sort(key=_strength, reverse=True)
    best = candidates[0]
    strength = _strength(best)
    THRESHOLD = 0.5  # >= 50% of expected signals firing

    if strength < THRESHOLD:
        return _no_transition(reason="No transition signals above threshold.",
                              best_candidate={"transition_key": best["transition_key"],
                                              "fired": best["fired"], "expected": best["expected"]})

    key = best["transition_key"]
    return {
        "transition_key":       key,
        "label":                _TRANSITION_LABELS[key],
        "transition_direction": best["transition_direction"],
        "transition_strength":  round(strength, 2),
        "historical_rarity":    _RARITY[key],
        "signals":              best["fired"],
        "explanation":          (
            f"{_TRANSITION_LABELS[key]}: {len(best['fired'])} of {best['expected']} expected "
            f"signals firing (strength {strength:.0%}, rarity: {_RARITY[key]}). "
            f"Regime turns historically precede larger moves — increase attention."
        ),
    }


def _no_transition(reason: str, best_candidate: dict | None = None) -> dict[str, Any]:
    return {
        "transition_key":       None,
        "label":                None,
        "transition_direction": None,
        "transition_strength":  0.0,
        "historical_rarity":    "n/a",
        "signals":              [],
        "best_candidate":       best_candidate,
        "explanation":          reason,
    }
