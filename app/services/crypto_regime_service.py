"""CryptoRegimeService — 9-regime crypto-macro classifier.

Regimes:
  liquidity_expansion   — M2 ↑, Fed BS ↑, RRP ↓, DXY ↓
  liquidity_tightening  — M2 ↓, Fed BS ↓, RRP ↑, real_yields ↑
  risk_on               — NASDAQ ↑, SP500 ↑, VIX ↓, BTC ↑
  risk_off              — NASDAQ ↓, SP500 ↓, VIX ↑, DXY ↑
  inflation_shock       — CPI/Core CPI ↑, US10Y ↑, real_yields ↑
  dollar_strength       — DXY ↑ sharply
  dollar_weakness       — DXY ↓ sharply
  leverage_flush        — liquidations spike + OI drops + funding normalises
  neutral               — none of the above

Each regime is scored on its supporting signals; the highest-scoring regime
above a threshold wins (otherwise neutral).
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.services.macro_reader import (
    get_macro_latest,
    get_macro_yoy_change,
    get_price_momentum,
)

logger = logging.getLogger(__name__)


REGIME_LABELS = {
    "liquidity_expansion":  "Liquidity Expansion",
    "liquidity_tightening": "Liquidity Tightening",
    "risk_on":              "Risk-On",
    "risk_off":             "Risk-Off",
    "inflation_shock":      "Inflation Shock",
    "dollar_strength":      "Dollar Strength",
    "dollar_weakness":      "Dollar Weakness",
    "leverage_flush":       "Leverage Flush",
    "neutral":              "Neutral",
}

REGIME_DESCRIPTIONS = {
    "liquidity_expansion": (
        "Dollar liquidity is expanding. M2 and the Fed balance sheet are growing while "
        "the reverse repo facility is being drawn down. Historically supportive for BTC/ETH."
    ),
    "liquidity_tightening": (
        "Dollar liquidity is contracting via QT, falling reserves, and rising real yields. "
        "Risk assets typically face headwinds in this environment."
    ),
    "risk_on": (
        "Equities are advancing, volatility is suppressed, and BTC is participating. "
        "Crypto correlation to NASDAQ is elevated; momentum strategies tend to work."
    ),
    "risk_off": (
        "Equities are declining, volatility is rising, and the dollar is bid as a safe haven. "
        "BTC/ETH typically underperform with elevated drawdown risk."
    ),
    "inflation_shock": (
        "Inflation prints are surprising to the upside, pulling nominal yields and real "
        "yields higher. Tightening expectations pressure long-duration risk including crypto."
    ),
    "dollar_strength": (
        "The broad dollar is rallying, tightening global financial conditions. "
        "Direct headwind to dollar-priced risk including BTC/ETH."
    ),
    "dollar_weakness": (
        "The broad dollar is weakening, easing global financial conditions and supporting "
        "dollar-priced assets including crypto."
    ),
    "leverage_flush": (
        "Spike in liquidations alongside falling open interest and normalising funding rates. "
        "Often marks a local capitulation in derivatives positioning."
    ),
    "neutral": (
        "No dominant macro/crypto signal. Factor weights remain at baseline."
    ),
}


@dataclass
class RegimeScore:
    key: str
    score: float
    signals: list[str]


def _signal(value: float | None, op: str, threshold: float) -> bool:
    if value is None:
        return False
    if op == ">":
        return value > threshold
    if op == "<":
        return value < threshold
    if op == ">=":
        return value >= threshold
    if op == "<=":
        return value <= threshold
    return False


async def detect_crypto_regime(session: AsyncSession) -> dict[str, Any]:
    """Run the regime classifier and return the winning regime + alternates."""
    # Pull all the inputs once.
    m2_yoy = await get_macro_yoy_change(session, "m2")
    fbs_yoy = await get_macro_yoy_change(session, "fed_balance_sheet")
    rrp_yoy = await get_macro_yoy_change(session, "reverse_repo")
    bank_reserves_yoy = await get_macro_yoy_change(session, "bank_reserves")
    dxy_yoy = await get_macro_yoy_change(session, "dxy")
    real_yields_change = (await get_macro_latest(session, "real_yields")).change
    cpi_yoy = await get_macro_yoy_change(session, "cpi")
    core_cpi_yoy = await get_macro_yoy_change(session, "core_cpi")
    us10y_change = (await get_macro_latest(session, "us10y")).change
    vix_latest = await get_macro_latest(session, "vix")
    nasdaq_30 = await get_price_momentum(session, "NASDAQ", 30)
    sp500_30 = await get_price_momentum(session, "SP500", 30)
    btc_30 = await get_price_momentum(session, "BTC", 30)

    # Crypto derivatives — currently no provider. Scored as 0 if missing.
    liq_latest = await get_macro_latest(session, "liquidations")
    oi_latest = await get_macro_latest(session, "btc_open_interest")
    funding_latest = await get_macro_latest(session, "btc_funding_rate")

    scores: list[RegimeScore] = []

    # liquidity_expansion: M2 ↑, Fed BS ↑, RRP ↓, DXY ↓
    sig: list[str] = []
    s = 0.0
    if _signal(m2_yoy, ">", 2.0):     s += 1; sig.append(f"M2 YoY {m2_yoy:+.1f}%")
    if _signal(fbs_yoy, ">", 1.0):    s += 1; sig.append(f"Fed BS YoY {fbs_yoy:+.1f}%")
    if _signal(rrp_yoy, "<", -10.0):  s += 1; sig.append(f"RRP YoY {rrp_yoy:+.1f}%")
    if _signal(dxy_yoy, "<", -2.0):   s += 1; sig.append(f"DXY YoY {dxy_yoy:+.1f}%")
    scores.append(RegimeScore("liquidity_expansion", s / 4.0, sig))

    # liquidity_tightening: M2 ↓, Fed BS ↓, RRP ↑, real_yields ↑
    sig, s = [], 0.0
    if _signal(m2_yoy, "<", 0.0):     s += 1; sig.append(f"M2 YoY {m2_yoy:+.1f}%")
    if _signal(fbs_yoy, "<", -1.0):   s += 1; sig.append(f"Fed BS YoY {fbs_yoy:+.1f}%")
    if _signal(rrp_yoy, ">", 10.0):   s += 1; sig.append(f"RRP YoY {rrp_yoy:+.1f}%")
    if _signal(real_yields_change, ">", 0.05):
        s += 1; sig.append(f"Real yields ↑ ({real_yields_change:+.2f})")
    scores.append(RegimeScore("liquidity_tightening", s / 4.0, sig))

    # risk_on: NASDAQ ↑, SP500 ↑, VIX low, BTC ↑
    sig, s = [], 0.0
    if _signal(nasdaq_30, ">", 3.0):  s += 1; sig.append(f"NASDAQ 30d {nasdaq_30:+.1f}%")
    if _signal(sp500_30, ">", 2.0):   s += 1; sig.append(f"SP500 30d {sp500_30:+.1f}%")
    if vix_latest.value is not None and vix_latest.value < 18:
        s += 1; sig.append(f"VIX {vix_latest.value:.1f}")
    if _signal(btc_30, ">", 5.0):     s += 1; sig.append(f"BTC 30d {btc_30:+.1f}%")
    scores.append(RegimeScore("risk_on", s / 4.0, sig))

    # risk_off: NASDAQ ↓, SP500 ↓, VIX high, DXY ↑
    sig, s = [], 0.0
    if _signal(nasdaq_30, "<", -3.0): s += 1; sig.append(f"NASDAQ 30d {nasdaq_30:+.1f}%")
    if _signal(sp500_30, "<", -2.0):  s += 1; sig.append(f"SP500 30d {sp500_30:+.1f}%")
    if vix_latest.value is not None and vix_latest.value > 25:
        s += 1; sig.append(f"VIX {vix_latest.value:.1f}")
    if _signal(dxy_yoy, ">", 2.0):    s += 1; sig.append(f"DXY YoY {dxy_yoy:+.1f}%")
    scores.append(RegimeScore("risk_off", s / 4.0, sig))

    # inflation_shock
    sig, s = [], 0.0
    if _signal(cpi_yoy, ">", 4.0):    s += 1; sig.append(f"CPI YoY {cpi_yoy:+.1f}%")
    if _signal(core_cpi_yoy, ">", 4.0): s += 1; sig.append(f"Core CPI YoY {core_cpi_yoy:+.1f}%")
    if _signal(us10y_change, ">", 0.10): s += 1; sig.append(f"US10Y ↑ ({us10y_change:+.2f})")
    if _signal(real_yields_change, ">", 0.10): s += 1; sig.append(f"Real yields ↑")
    scores.append(RegimeScore("inflation_shock", s / 4.0, sig))

    # dollar_strength: DXY YoY > 5%
    sig, s = [], 0.0
    if _signal(dxy_yoy, ">", 5.0):   s = 1.0; sig.append(f"DXY YoY {dxy_yoy:+.1f}%")
    elif _signal(dxy_yoy, ">", 3.0): s = 0.5; sig.append(f"DXY YoY {dxy_yoy:+.1f}%")
    scores.append(RegimeScore("dollar_strength", s, sig))

    # dollar_weakness
    sig, s = [], 0.0
    if _signal(dxy_yoy, "<", -5.0):  s = 1.0; sig.append(f"DXY YoY {dxy_yoy:+.1f}%")
    elif _signal(dxy_yoy, "<", -3.0): s = 0.5; sig.append(f"DXY YoY {dxy_yoy:+.1f}%")
    scores.append(RegimeScore("dollar_weakness", s, sig))

    # leverage_flush — needs derivatives data (currently missing → score 0)
    sig, s = [], 0.0
    if liq_latest.value is not None and liq_latest.value > 500:
        s += 0.5; sig.append(f"Liquidations spike (${liq_latest.value:.0f}M)")
    if oi_latest.change is not None and oi_latest.change < -2:
        s += 0.3; sig.append("Open interest dropping")
    if funding_latest.value is not None and abs(funding_latest.value) < 0.01:
        s += 0.2; sig.append("Funding normalising")
    scores.append(RegimeScore("leverage_flush", min(s, 1.0), sig))

    # Pick best
    scores.sort(key=lambda r: r.score, reverse=True)
    winner = scores[0]
    THRESHOLD = 0.5
    chosen_key = winner.key if winner.score >= THRESHOLD else "neutral"
    chosen = next(r for r in scores if r.key == chosen_key) if chosen_key != "neutral" else RegimeScore("neutral", 0.0, [])

    return {
        "regime_key":  chosen_key,
        "label":       REGIME_LABELS[chosen_key],
        "description": REGIME_DESCRIPTIONS[chosen_key],
        "confidence":  round(chosen.score, 2),
        "signals":     chosen.signals,
        "alternates": [
            {"regime_key": r.key, "label": REGIME_LABELS[r.key],
             "score": round(r.score, 2), "signals": r.signals}
            for r in scores if r.key != chosen_key and r.score > 0
        ][:4],
        "detected_at": datetime.now(timezone.utc).isoformat(),
    }
