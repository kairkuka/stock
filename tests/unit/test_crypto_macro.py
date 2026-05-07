"""Unit tests for liquidity, risk-appetite and crypto regime services.

These mock the macro_reader helpers so they don't touch the database.
"""
from __future__ import annotations

from datetime import date
from unittest.mock import AsyncMock, patch

import pytest

from app.services.macro_reader import MacroLatest


def _ml(key: str, value: float | None = None, prev: float | None = None,
        change: float | None = None, as_of: date | None = None) -> MacroLatest:
    """Helper to build MacroLatest stubs."""
    if value is None:
        return MacroLatest.missing_for(key)
    actual_change = change if change is not None else (
        (value - prev) if prev is not None else None
    )
    return MacroLatest(
        factor_key=key,
        value=value,
        previous_value=prev,
        change=actual_change,
        change_pct=None,
        trend="up" if (actual_change or 0) > 0 else "down" if (actual_change or 0) < 0 else "flat",
        as_of=as_of or date(2026, 5, 1),
        missing=False,
    )


# ── liquidity service ─────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_liquidity_score_with_full_data():
    from app.services.liquidity_service import compute_liquidity_overview

    async def fake_latest(_session, key):
        # All inputs available
        return _ml(key, value=100.0, prev=99.0)

    async def fake_yoy(_session, key, lookback_days=365):
        return {
            "m2": 6.0,                  # +6% YoY → strongly expansive
            "fed_balance_sheet": 4.0,   # +4% YoY → expanding
            "reverse_repo": -30.0,      # drawing down → bullish
            "bank_reserves": 10.0,      # rising
            "dxy": -3.0,                # weaker dollar → bullish
        }[key]

    with patch("app.services.liquidity_service.get_macro_latest", side_effect=fake_latest), \
         patch("app.services.liquidity_service.get_macro_yoy_change", side_effect=fake_yoy):
        out = await compute_liquidity_overview(session=None)

    assert out["liquidity_score"] is not None
    assert out["liquidity_score"] > 70  # all bullish inputs → high score
    assert out["regime"] == "expansive"
    assert out["missing_data"] == []
    assert "Composite dollar-liquidity score" in out["explanation"]


@pytest.mark.asyncio
async def test_liquidity_score_with_missing_data():
    from app.services.liquidity_service import compute_liquidity_overview

    async def fake_latest(_session, key):
        return MacroLatest.missing_for(key)

    async def fake_yoy(_session, key, lookback_days=365):
        return None

    with patch("app.services.liquidity_service.get_macro_latest", side_effect=fake_latest), \
         patch("app.services.liquidity_service.get_macro_yoy_change", side_effect=fake_yoy):
        out = await compute_liquidity_overview(session=None)

    assert out["liquidity_score"] is None
    assert out["regime"] == "unknown"
    assert "no FRED inputs" in out["explanation"].lower() or "unavailable" in out["explanation"].lower()
    assert len(out["missing_data"]) == 5


@pytest.mark.asyncio
async def test_liquidity_score_partial_data():
    """Missing some inputs should still produce a score with renormalised weights."""
    from app.services.liquidity_service import compute_liquidity_overview

    async def fake_latest(_session, key):
        if key in ("reverse_repo", "bank_reserves"):
            return MacroLatest.missing_for(key)
        return _ml(key, value=100.0, prev=99.0)

    async def fake_yoy(_session, key, lookback_days=365):
        if key in ("reverse_repo", "bank_reserves"):
            return None
        return {"m2": 5.0, "fed_balance_sheet": 3.0, "dxy": -2.0}.get(key)

    with patch("app.services.liquidity_service.get_macro_latest", side_effect=fake_latest), \
         patch("app.services.liquidity_service.get_macro_yoy_change", side_effect=fake_yoy):
        out = await compute_liquidity_overview(session=None)

    assert out["liquidity_score"] is not None
    assert out["missing_data"] == ["reverse_repo", "bank_reserves"]


# ── risk appetite service ─────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_risk_score_risk_on():
    from app.services.risk_appetite_service import compute_risk_overview

    async def fake_latest(_session, key):
        # Bullish inputs: low VIX, weak DXY, low US10Y, tight HY spreads
        vals = {"vix": 12.0, "dxy": 95.0, "us10y": 3.5, "high_yield_spreads": 3.5}
        return _ml(key, value=vals[key])

    async def fake_momentum(_session, symbol, lookback_days):
        return {"NASDAQ": 8.0, "SP500": 5.0, "BTC": 12.0}.get(symbol)

    with patch("app.services.risk_appetite_service.get_macro_latest", side_effect=fake_latest), \
         patch("app.services.risk_appetite_service.get_price_momentum", side_effect=fake_momentum):
        out = await compute_risk_overview(session=None)

    assert out["risk_score"] is not None
    assert out["risk_score"] > 65
    assert out["regime"] == "risk_on"


@pytest.mark.asyncio
async def test_risk_score_risk_off():
    from app.services.risk_appetite_service import compute_risk_overview

    async def fake_latest(_session, key):
        # Bearish: high VIX, strong DXY, high US10Y, wide HY spreads
        vals = {"vix": 35.0, "dxy": 108.0, "us10y": 5.5, "high_yield_spreads": 7.5}
        return _ml(key, value=vals[key])

    async def fake_momentum(_session, symbol, lookback_days):
        return {"NASDAQ": -10.0, "SP500": -8.0, "BTC": -20.0}.get(symbol)

    with patch("app.services.risk_appetite_service.get_macro_latest", side_effect=fake_latest), \
         patch("app.services.risk_appetite_service.get_price_momentum", side_effect=fake_momentum):
        out = await compute_risk_overview(session=None)

    assert out["risk_score"] is not None
    assert out["risk_score"] < 35
    assert out["regime"] == "risk_off"


@pytest.mark.asyncio
async def test_risk_score_no_data():
    from app.services.risk_appetite_service import compute_risk_overview

    async def fake_latest(_session, key):
        return MacroLatest.missing_for(key)

    async def fake_momentum(_session, symbol, lookback_days):
        return None

    with patch("app.services.risk_appetite_service.get_macro_latest", side_effect=fake_latest), \
         patch("app.services.risk_appetite_service.get_price_momentum", side_effect=fake_momentum):
        out = await compute_risk_overview(session=None)

    assert out["risk_score"] is None
    assert out["regime"] == "unknown"
    assert len(out["missing_data"]) == 7


# ── crypto regime service ─────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_crypto_regime_liquidity_expansion():
    from app.services.crypto_regime_service import detect_crypto_regime

    async def fake_yoy(_session, key, lookback_days=365):
        return {"m2": 6.0, "fed_balance_sheet": 3.0, "reverse_repo": -25.0,
                "dxy": -4.0}.get(key)

    async def fake_latest(_session, key):
        # Latest values shouldn't push us toward inflation_shock or risk_off
        if key in ("real_yields", "us10y"):
            return _ml(key, value=4.0, prev=4.05)  # tiny change
        if key in ("vix",):
            return _ml(key, value=22.0)
        return MacroLatest.missing_for(key)

    async def fake_momentum(_session, symbol, lookback_days):
        return None

    with patch("app.services.crypto_regime_service.get_macro_yoy_change", side_effect=fake_yoy), \
         patch("app.services.crypto_regime_service.get_macro_latest", side_effect=fake_latest), \
         patch("app.services.crypto_regime_service.get_price_momentum", side_effect=fake_momentum):
        out = await detect_crypto_regime(session=None)

    assert out["regime_key"] == "liquidity_expansion"
    assert out["confidence"] >= 0.5
    assert any("M2" in s for s in out["signals"])


@pytest.mark.asyncio
async def test_crypto_regime_neutral_when_no_signals():
    from app.services.crypto_regime_service import detect_crypto_regime

    async def fake_yoy(_session, key, lookback_days=365):
        return None  # nothing trending

    async def fake_latest(_session, key):
        return MacroLatest.missing_for(key)

    async def fake_momentum(_session, symbol, lookback_days):
        return None

    with patch("app.services.crypto_regime_service.get_macro_yoy_change", side_effect=fake_yoy), \
         patch("app.services.crypto_regime_service.get_macro_latest", side_effect=fake_latest), \
         patch("app.services.crypto_regime_service.get_price_momentum", side_effect=fake_momentum):
        out = await detect_crypto_regime(session=None)

    assert out["regime_key"] == "neutral"
    assert out["confidence"] == 0.0


@pytest.mark.asyncio
async def test_crypto_regime_risk_off():
    from app.services.crypto_regime_service import detect_crypto_regime

    async def fake_yoy(_session, key, lookback_days=365):
        return {"dxy": 4.0}.get(key)  # strong dollar

    async def fake_latest(_session, key):
        if key == "vix":
            return _ml(key, value=30.0)
        return MacroLatest.missing_for(key)

    async def fake_momentum(_session, symbol, lookback_days):
        return {"NASDAQ": -5.0, "SP500": -3.0, "BTC": -10.0}.get(symbol)

    with patch("app.services.crypto_regime_service.get_macro_yoy_change", side_effect=fake_yoy), \
         patch("app.services.crypto_regime_service.get_macro_latest", side_effect=fake_latest), \
         patch("app.services.crypto_regime_service.get_price_momentum", side_effect=fake_momentum):
        out = await detect_crypto_regime(session=None)

    assert out["regime_key"] == "risk_off"
    assert out["confidence"] >= 0.5


# ── crypto derivatives / flows: graceful missing-data ─────────────────────────

@pytest.mark.asyncio
async def test_derivatives_all_missing_returns_explanation():
    from app.services.crypto_derivatives_service import get_derivatives_overview

    async def fake_latest(_session, key):
        return MacroLatest.missing_for(key)

    with patch("app.services.crypto_derivatives_service.get_macro_latest", side_effect=fake_latest):
        out = await get_derivatives_overview(session=None)

    assert out["leverage_risk_score"] is None
    assert len(out["missing_data"]) == 6
    assert "no derivatives provider" in out["explanation"].lower()
    # All components must be flagged missing — not zero/fake values
    for key in ("btc_funding_rate", "btc_open_interest", "liquidations"):
        assert out["components"][key]["missing"] is True
        assert out["components"][key]["value"] is None


@pytest.mark.asyncio
async def test_flows_all_missing_returns_explanation():
    from app.services.crypto_flows_service import get_flows_overview

    async def fake_latest(_session, key):
        return MacroLatest.missing_for(key)

    with patch("app.services.crypto_flows_service.get_macro_latest", side_effect=fake_latest):
        out = await get_flows_overview(session=None)

    assert out["flow_score"] is None
    assert len(out["missing_data"]) == 7
    assert "no flows provider" in out["explanation"].lower()
