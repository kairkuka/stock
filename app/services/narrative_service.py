"""NarrativeService — build a structured market narrative for an asset.

The narrative explains BTC/ETH behavior through the standard chain:
  Macro → Liquidity → Risk Appetite → Crypto structure → BTC/ETH impact

It is deterministic and data-driven: every claim ties back to a concrete
metric (FRED series, score, price momentum). If a claim cannot be backed by
data, it is simply omitted — never invented.

Public API
----------
build_market_narrative(session, asset_symbol) → dict
"""
from __future__ import annotations

import logging
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.services.crypto_market_service import get_crypto_overview
from app.services.crypto_regime_service import detect_crypto_regime
from app.services.liquidity_service import compute_liquidity_overview
from app.services.macro_reader import get_macro_latest, get_macro_yoy_change, get_price_momentum
from app.services.risk_appetite_service import compute_risk_overview

logger = logging.getLogger(__name__)


# Per-driver direction map: (factor_key, "up"|"down") → ("tailwind"|"headwind", text template)
# A "tailwind" supports BTC/ETH, a "headwind" pressures it.
_DRIVER_RULES: dict[tuple[str, str], tuple[str, str]] = {
    ("dxy", "down"):           ("tailwind", "DXY weakened — easier global financial conditions"),
    ("dxy", "up"):             ("headwind", "DXY strengthened — tighter global financial conditions"),
    ("real_yields", "down"):   ("tailwind", "real yields softened — lower opportunity cost of holding crypto"),
    ("real_yields", "up"):     ("headwind", "real yields rose — higher hurdle for non-yielding assets"),
    ("us10y", "down"):         ("tailwind", "10Y yield eased — duration premium compressed"),
    ("us10y", "up"):           ("headwind", "10Y yield rose — higher discount rate for risk assets"),
    ("fed_rate", "down"):      ("tailwind", "Fed funds eased — looser monetary stance"),
    ("fed_rate", "up"):        ("headwind", "Fed funds rose — tighter monetary stance"),
    ("vix", "down"):           ("tailwind", "VIX compressed — risk premia narrowing"),
    ("vix", "up"):             ("headwind", "VIX expanded — risk-off pressure rising"),
    ("nasdaq_mom", "up"):      ("tailwind", "NASDAQ momentum positive — risk-on backdrop"),
    ("nasdaq_mom", "down"):    ("headwind", "NASDAQ momentum negative — equities pressuring crypto"),
    ("liquidity_score", "up"): ("tailwind", "liquidity conditions improved"),
    ("liquidity_score", "down"):("headwind","liquidity conditions tightened"),
    ("risk_score", "up"):      ("tailwind", "risk-appetite score rising"),
    ("risk_score", "down"):    ("headwind", "risk-appetite score falling"),
    ("btc_etf_flows", "up"):   ("tailwind", "ETF inflows accelerating"),
    ("btc_etf_flows", "down"): ("headwind", "ETF outflows pressuring spot demand"),
    ("stablecoin_supply", "up"):("tailwind","stablecoin supply expanding — fresh dry powder on chain"),
    ("stablecoin_supply", "down"):("headwind","stablecoin supply contracting — capital leaving crypto"),
}


def _trend_dir_from_change(change: float | None, eps: float = 0.0001) -> str | None:
    if change is None: return None
    if change > eps:   return "up"
    if change < -eps:  return "down"
    return None


def _trend_dir_from_score_history(curr: float | None, baseline: float = 50.0, eps: float = 2.0) -> str | None:
    """For composite scores, "up" if above neutral, "down" if below — used when we
    don't have a previous-period score to compare against."""
    if curr is None: return None
    if curr > baseline + eps: return "up"
    if curr < baseline - eps: return "down"
    return None


async def build_market_narrative(session: AsyncSession, asset_symbol: str) -> dict[str, Any]:
    sym = asset_symbol.upper()

    # ── pull inputs ─────────────────────────────────────────────────────────
    liq = await compute_liquidity_overview(session)
    risk = await compute_risk_overview(session)
    regime = await detect_crypto_regime(session)
    crypto_ov = await get_crypto_overview(session)

    # Macro series we comment on (only when we have a non-null change)
    macro_keys = ["dxy", "real_yields", "us10y", "fed_rate", "vix"]
    macro_latest = {k: await get_macro_latest(session, k) for k in macro_keys}

    # Crypto-flow series (often missing)
    btc_etf = await get_macro_latest(session, "btc_etf_flows")
    stables = await get_macro_latest(session, "stablecoin_supply")

    # NASDAQ momentum
    nasdaq_mom = await get_price_momentum(session, "NASDAQ", 30)

    # ── classify each input as tailwind/headwind ────────────────────────────
    drivers: list[dict[str, Any]] = []
    tailwinds: list[str] = []
    headwinds: list[str] = []

    def _add(factor: str, dir_: str | None, value: Any | None = None, change: Any | None = None) -> None:
        if dir_ is None:
            return
        rule = _DRIVER_RULES.get((factor, dir_))
        if not rule:
            return
        kind, text = rule
        drivers.append({
            "factor_key": factor,
            "direction": dir_,
            "value": value,
            "change": change,
            "kind": kind,
            "text": text,
        })
        (tailwinds if kind == "tailwind" else headwinds).append(text)

    for k, ml in macro_latest.items():
        if ml.missing:
            continue
        _add(k, _trend_dir_from_change(ml.change), ml.value, ml.change)

    if nasdaq_mom is not None:
        _add("nasdaq_mom", "up" if nasdaq_mom > 0 else "down" if nasdaq_mom < 0 else None,
             value=nasdaq_mom, change=None)

    _add("liquidity_score", _trend_dir_from_score_history(liq.get("liquidity_score")),
         value=liq.get("liquidity_score"))
    _add("risk_score", _trend_dir_from_score_history(risk.get("risk_score")),
         value=risk.get("risk_score"))

    if not btc_etf.missing and btc_etf.value is not None:
        _add("btc_etf_flows", "up" if btc_etf.value > 0 else "down", btc_etf.value, btc_etf.change)
    if not stables.missing:
        _add("stablecoin_supply", _trend_dir_from_change(stables.change), stables.value, stables.change)

    # ── narrative summary ───────────────────────────────────────────────────
    btc_close = (crypto_ov.get("btc") or {}).get("close")
    btc_30d = (crypto_ov.get("btc") or {}).get("momentum_30d_pct")
    eth_30d = (crypto_ov.get("eth") or {}).get("momentum_30d_pct")
    asset_30d = btc_30d if sym == "BTC" else eth_30d if sym == "ETH" else None

    direction_word = (
        "strengthening" if (asset_30d or 0) > 1 else
        "weakening"     if (asset_30d or 0) < -1 else
        "consolidating"
    )

    bits: list[str] = []
    if asset_30d is not None:
        bits.append(f"{sym} is {direction_word} (30-day move: {asset_30d:+.1f}%).")
    elif btc_close is not None and sym in ("BTC", "ETH"):
        bits.append(f"{sym} action under review.")
    else:
        bits.append(f"{sym}: insufficient price data for a directional read.")

    if regime.get("regime_key") and regime["regime_key"] != "neutral":
        bits.append(f"Crypto-macro regime: {regime['label']} (conf {int(float(regime.get('confidence') or 0) * 100)}%).")

    if tailwinds:
        bits.append("Supporting: " + "; ".join(tailwinds[:4]) + ".")
    if headwinds:
        bits.append("Pushing back: " + "; ".join(headwinds[:4]) + ".")

    if not tailwinds and not headwinds:
        bits.append("No clearly-trending macro/liquidity inputs in current data.")

    summary = " ".join(bits)

    # ── narrative_strength: how concrete is this story? ─────────────────────
    # 10 points per driver, 10 if regime is non-neutral, 10 if we have BTC/ETH momentum.
    strength = 10 * len(drivers) + (10 if regime.get("regime_key") != "neutral" else 0) + (10 if asset_30d is not None else 0)
    strength = max(0.0, min(100.0, strength))

    # ── regime_transition: lazy import to avoid circular ───────────────────
    try:
        from app.services.regime_transition_service import detect_regime_transition  # noqa: PLC0415
        trans = await detect_regime_transition(session)
    except Exception:
        trans = {"transition_key": None, "label": None, "transition_strength": 0.0,
                 "transition_direction": None, "historical_rarity": "unknown",
                 "signals": [], "explanation": "Transition detection unavailable."}

    return {
        "asset_symbol":      sym,
        "summary":           summary,
        "drivers":           drivers,
        "tailwinds":         tailwinds,
        "headwinds":         headwinds,
        "regime":            {"key": regime.get("regime_key"), "label": regime.get("label"),
                              "confidence": regime.get("confidence")},
        "regime_transition": trans,
        "narrative_strength": round(strength, 1),
        "missing_data":      list({
            *liq.get("missing_data", []),
            *risk.get("missing_data", []),
            *crypto_ov.get("missing_data", []),
        }),
    }
