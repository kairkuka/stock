"""
Market regime detection service.

Algorithm
---------
Each of the six regimes is scored independently using available signals.
Signals that are missing (None) are silently skipped — they neither add
nor subtract from a regime's score.  The regime with the highest score
above the NEUTRAL_THRESHOLD wins.  If no regime clears the threshold, or
if all signals are missing, the result is "neutral".

Confidence = raw score, clamped to [0.10, 0.95].

Signal sources
--------------
- Price momentum: prices table (SP500, NASDAQ, GOLD, BTC)
- Macro values:   macro_factors table (inflation, us10y, unemployment,
                  fed_rate, recession_risk, gdp_growth)
- Volatility:     derived from SP500 daily returns; falls back to BTC

All reads are read-only.  Every detection creates a new market_regimes row.
"""

import logging
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.market_regime import MarketRegime, regime_description, regime_label
from app.services.signals import compute_momentum, fetch_prices

logger = logging.getLogger(__name__)

# ── thresholds ────────────────────────────────────────────────────────────────
_NEUTRAL_THRESHOLD = 0.25   # min score for a non-neutral regime to win


# ── macro value fetch ─────────────────────────────────────────────────────────

async def _fetch_latest_macro(
    session: AsyncSession,
    keys: list[str],
) -> dict[str, float]:
    """Latest value per factor_key from macro_factors."""
    if not keys:
        return {}
    stmt = text("""
        SELECT m.factor_key, m.value
        FROM (
            SELECT *,
                   ROW_NUMBER() OVER (PARTITION BY factor_key ORDER BY date DESC) AS rn
            FROM macro_factors
            WHERE factor_key = ANY(:keys)
        ) m
        WHERE m.rn = 1
    """)
    result = await session.execute(stmt, {"keys": keys})
    return {row.factor_key: float(row.value) for row in result.mappings()}


# ── individual regime scorers ─────────────────────────────────────────────────
# Each returns a float in [0, 1].  None signals are skipped.

def _score_risk_on(s: dict[str, Any]) -> float:
    score = 0.0
    sp500_mom = s.get("sp500_momentum")
    nasdaq_mom = s.get("nasdaq_momentum")
    btc_mom = s.get("btc_momentum")
    vol = s.get("equity_volatility") or s.get("btc_volatility")

    # Positive equity momentum is the primary signal
    if sp500_mom is not None:
        if sp500_mom > 0.08:   score += 0.35
        elif sp500_mom > 0.03: score += 0.18
    if nasdaq_mom is not None:
        if nasdaq_mom > 0.08:   score += 0.30
        elif nasdaq_mom > 0.03: score += 0.15
    # Low volatility confirms risk-on
    if vol is not None:
        if vol < 0.010:   score += 0.20
        elif vol < 0.018: score += 0.10
    # Crypto as supplementary risk-appetite proxy
    if btc_mom is not None:
        if btc_mom > 0.10: score += 0.15
        elif btc_mom > 0.03: score += 0.07

    return min(1.0, score)


def _score_risk_off(s: dict[str, Any]) -> float:
    score = 0.0
    sp500_mom = s.get("sp500_momentum")
    nasdaq_mom = s.get("nasdaq_momentum")
    gold_mom = s.get("gold_momentum")
    vol = s.get("equity_volatility") or s.get("btc_volatility")

    if sp500_mom is not None:
        if sp500_mom < -0.08:   score += 0.35
        elif sp500_mom < -0.03: score += 0.18
    if nasdaq_mom is not None:
        if nasdaq_mom < -0.08:   score += 0.30
        elif nasdaq_mom < -0.03: score += 0.15
    if gold_mom is not None:
        if gold_mom > 0.05: score += 0.25
        elif gold_mom > 0.02: score += 0.12
    if vol is not None:
        if vol > 0.025: score += 0.10
        elif vol > 0.018: score += 0.05

    return min(1.0, score)


def _score_inflationary(s: dict[str, Any]) -> float:
    score = 0.0
    inflation  = s.get("inflation")
    us10y      = s.get("us10y")
    fed_rate   = s.get("fed_rate")
    brent_mom  = s.get("brent_momentum")

    if inflation is not None:
        if inflation > 6.0:  score += 0.40
        elif inflation > 4.0: score += 0.25
        elif inflation > 2.5: score += 0.10
    if us10y is not None:
        if us10y > 5.0:  score += 0.25
        elif us10y > 4.0: score += 0.15
        elif us10y > 3.5: score += 0.08
    if fed_rate is not None:
        if fed_rate > 5.0:  score += 0.20
        elif fed_rate > 4.0: score += 0.12
        elif fed_rate > 3.0: score += 0.06
    if brent_mom is not None:
        if brent_mom > 0.08: score += 0.15
        elif brent_mom > 0.03: score += 0.07

    return min(1.0, score)


def _score_recessionary(s: dict[str, Any]) -> float:
    score = 0.0
    unemployment   = s.get("unemployment")
    gdp_growth     = s.get("gdp_growth")
    recession_risk = s.get("recession_risk")
    sp500_mom      = s.get("sp500_momentum")

    if unemployment is not None:
        if unemployment > 6.0:  score += 0.35
        elif unemployment > 5.0: score += 0.20
        elif unemployment > 4.5: score += 0.10
    if gdp_growth is not None:
        if gdp_growth < 0.0:  score += 0.30
        elif gdp_growth < 1.0: score += 0.15
    if recession_risk is not None:
        # recession_risk stored as probability 0–1 or 0–100; normalise
        p = recession_risk if recession_risk <= 1.0 else recession_risk / 100.0
        if p > 0.50:  score += 0.25
        elif p > 0.30: score += 0.15
        elif p > 0.15: score += 0.07
    if sp500_mom is not None and sp500_mom < -0.05:
        score += 0.10

    return min(1.0, score)


def _score_crisis(s: dict[str, Any]) -> float:
    score = 0.0
    sp500_mom  = s.get("sp500_momentum")
    sp500_r7   = s.get("sp500_r7")       # raw 7-day return (steeper drawdown signal)
    gold_mom   = s.get("gold_momentum")
    vol        = s.get("equity_volatility") or s.get("btc_volatility")

    # Sharp drawdown is the primary crisis signal
    raw_return = sp500_r7 if sp500_r7 is not None else sp500_mom
    if raw_return is not None:
        if raw_return < -0.15:  score += 0.40
        elif raw_return < -0.08: score += 0.25
        elif raw_return < -0.05: score += 0.10
    if vol is not None:
        if vol > 0.04:   score += 0.30
        elif vol > 0.03:  score += 0.18
        elif vol > 0.025: score += 0.08
    if gold_mom is not None:
        if gold_mom > 0.08: score += 0.20
        elif gold_mom > 0.04: score += 0.10
    if sp500_mom is not None and sp500_mom < -0.10:
        score += 0.10   # extra weight for sustained negative momentum

    return min(1.0, score)


# ── regime classifier ─────────────────────────────────────────────────────────

def _classify(signals: dict[str, Any]) -> tuple[str, float]:
    """Return (regime_key, confidence) given a signals dict."""
    scores = {
        "risk_on":      _score_risk_on(signals),
        "risk_off":     _score_risk_off(signals),
        "inflationary": _score_inflationary(signals),
        "recessionary": _score_recessionary(signals),
        "crisis":       _score_crisis(signals),
    }

    best_key = max(scores, key=scores.__getitem__)
    best_score = scores[best_key]

    logger.debug("[regime] scores=%s", {k: round(v, 3) for k, v in scores.items()})

    if best_score < _NEUTRAL_THRESHOLD:
        return "neutral", max(0.10, 0.50 - best_score)

    return best_key, min(0.95, best_score)


# ── signal builder ────────────────────────────────────────────────────────────

async def _build_signals(session: AsyncSession) -> dict[str, Any]:
    """
    Collect all available signals.  Any individual fetch failure is caught and
    logged; the field is set to None so scoring gracefully skips it.
    """
    signals: dict[str, Any] = {}

    # Price-based momentum (uses existing fetch_prices + compute_momentum)
    for symbol, prefix in [
        ("SP500",  "sp500"),
        ("NASDAQ", "nasdaq"),
        ("GOLD",   "gold"),
        ("BRENT",  "brent"),
        ("BTC",    "btc"),
    ]:
        try:
            prices = await fetch_prices(session, symbol, days=30)
            if len(prices) >= 2:
                mom, vol, _, r7, _ = compute_momentum(prices)
                signals[f"{prefix}_momentum"] = round(mom, 4)
                signals[f"{prefix}_volatility"] = round(vol, 6)
                signals[f"{prefix}_r7"] = round(r7, 6)
            else:
                signals[f"{prefix}_momentum"] = None
                signals[f"{prefix}_volatility"] = None
                signals[f"{prefix}_r7"] = None
        except Exception:
            logger.warning("[regime] failed to fetch prices for %s", symbol)
            signals[f"{prefix}_momentum"] = None
            signals[f"{prefix}_volatility"] = None
            signals[f"{prefix}_r7"] = None

    # Macro values
    macro_keys = ["inflation", "us10y", "unemployment", "fed_rate",
                  "recession_risk", "gdp_growth"]
    try:
        macro = await _fetch_latest_macro(session, macro_keys)
        for k in macro_keys:
            signals[k] = macro.get(k)
    except Exception:
        logger.warning("[regime] failed to fetch macro factors")
        for k in macro_keys:
            signals[k] = None

    # Convenience alias for equity volatility (prefer SP500, fall back to BTC)
    signals["equity_volatility"] = signals.get("sp500_volatility")

    return signals


# ── public: detect and persist ────────────────────────────────────────────────

async def detect_and_store_regime(session: AsyncSession) -> MarketRegime:
    """
    Run regime detection and persist the result.  Returns the new row.
    """
    signals = await _build_signals(session)
    regime_key, confidence = _classify(signals)

    row = MarketRegime(
        regime_key  = regime_key,
        label       = regime_label(regime_key),
        description = regime_description(regime_key),
        detected_at = datetime.now(tz=timezone.utc),
        confidence  = Decimal(str(round(confidence, 4))),
        signals     = signals,
    )
    session.add(row)
    await session.commit()
    await session.refresh(row)

    logger.info(
        "[regime] detected %s  confidence=%.2f  signals_available=%d",
        regime_key, confidence,
        sum(1 for v in signals.values() if v is not None),
    )
    return row


# ── public: load latest ───────────────────────────────────────────────────────

async def get_latest_regime(session: AsyncSession) -> MarketRegime | None:
    result = await session.execute(
        select(MarketRegime).order_by(MarketRegime.detected_at.desc()).limit(1)
    )
    return result.scalar_one_or_none()


async def get_regime_history(session: AsyncSession, limit: int = 30) -> list[MarketRegime]:
    result = await session.execute(
        select(MarketRegime).order_by(MarketRegime.detected_at.desc()).limit(limit)
    )
    return list(result.scalars().all())
