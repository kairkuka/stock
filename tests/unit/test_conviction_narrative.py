"""Unit tests for conviction, narrative, and regime-transition services.

Mocks the macro_reader + forecast lookup so these tests don't touch the DB.
"""
from __future__ import annotations

from datetime import date
from decimal import Decimal
from unittest.mock import AsyncMock, patch

import pytest

from app.services.macro_reader import MacroLatest


# ── helpers ───────────────────────────────────────────────────────────────────

def _ml(key: str, value: float | None = None, prev: float | None = None,
        change: float | None = None) -> MacroLatest:
    if value is None:
        return MacroLatest.missing_for(key)
    actual_change = change if change is not None else ((value - prev) if prev is not None else None)
    return MacroLatest(
        factor_key=key, value=value, previous_value=prev,
        change=actual_change, change_pct=None,
        trend="up" if (actual_change or 0) > 0 else "down" if (actual_change or 0) < 0 else "flat",
        as_of=date(2026, 5, 1), missing=False,
    )


class _FakeForecast:
    """Minimal duck-typed Forecast for tests."""
    def __init__(self, direction="up", probability=0.7, confidence=0.6,
                 confidence_breakdown=None):
        self.id = "f1"
        self.direction = direction
        self.probability = Decimal(str(probability))
        self.confidence = Decimal(str(confidence))
        self.confidence_breakdown = confidence_breakdown or {"momentum": 0.7, "factor": 0.65}


# ── conviction: aligned signals → high score ──────────────────────────────────

@pytest.mark.asyncio
async def test_conviction_high_when_signals_aligned():
    """Bullish forecast + bullish macro/liquidity/risk → high conviction."""
    from app.services import conviction_service as cs

    fake_forecast = _FakeForecast(direction="up", confidence_breakdown={"momentum": 0.78, "factor": 0.72})

    async def fake_get_forecast(*_a, **_kw):
        return fake_forecast

    async def fake_macro_latest(_session, key):
        # All "neg-for-BTC" factors falling → bullish for BTC
        if key in {"dxy", "real_yields", "us10y", "fed_rate", "vix"}:
            return _ml(key, value=100.0, prev=102.0)  # change = -2
        if key == "nasdaq":
            return _ml(key, value=15000.0, prev=14000.0)  # rising
        return _ml(key)

    async def fake_price_momentum(_session, sym, ld):
        if sym == "BTC": return 8.0
        return None

    async def fake_liquidity(_session):
        return {"liquidity_score": 75.0, "regime": "expansive", "missing_data": []}

    async def fake_risk(_session):
        return {"risk_score": 78.0, "regime": "risk_on", "missing_data": []}

    async def fake_derivs(_session):
        return {"leverage_risk_score": 25.0}  # low risk = good positioning

    async def fake_events(_session, sym, days=7, limit=10):
        return [{"sentiment": "positive"}, {"sentiment": "positive"}]

    async def fake_dq(_session, sym):
        class DQ:
            freshness_score = Decimal("0.9")
            completeness_score = Decimal("0.85")
            reliability_score = Decimal("0.8")
        return DQ()

    async def fake_regime(_session):
        return {"regime_key": "risk_on", "label": "Risk-On", "confidence": 0.85}

    with patch.object(cs, "_get_latest_forecast", side_effect=fake_get_forecast), \
         patch("app.services.macro_reader.get_macro_latest", side_effect=fake_macro_latest), \
         patch("app.services.conviction_service.get_price_momentum", side_effect=fake_price_momentum), \
         patch("app.services.conviction_service.compute_liquidity_score", side_effect=fake_liquidity), \
         patch("app.services.conviction_service.compute_risk_score", side_effect=fake_risk), \
         patch("app.services.crypto_derivatives_service.get_derivatives_overview", new=AsyncMock(side_effect=fake_derivs)), \
         patch("app.services.event_service.get_recent_events_for_asset", new=AsyncMock(side_effect=fake_events)), \
         patch("app.services.data_quality_service.get_latest_quality_check", new=AsyncMock(side_effect=fake_dq)), \
         patch("app.services.conviction_service.detect_crypto_regime", side_effect=fake_regime), \
         patch("app.services.agents.orchestrator.gather_context", new=AsyncMock(side_effect=Exception("agents disabled"))):
        out = await cs.build_conviction_score(session=None, asset_symbol="BTC", horizon_days=7)

    assert out["conviction_score"] >= 60
    assert out["conviction_level"] in ("high", "extreme")
    assert "Forecast: up" in out["conviction_explanation"]
    # Components are populated (no all-missing)
    assert out["components"]["macro_alignment"] is not None
    assert out["components"]["liquidity_alignment"] is not None


@pytest.mark.asyncio
async def test_conviction_low_when_signals_conflict():
    """Bullish forecast but bearish macro/liquidity → low conviction."""
    from app.services import conviction_service as cs

    fake_forecast = _FakeForecast(
        direction="up",
        confidence_breakdown={"momentum": 0.3, "factor": 0.85},  # big spread → low agreement
    )

    async def fake_get_forecast(*_a, **_kw):
        return fake_forecast

    async def fake_macro_latest(_session, key):
        # All "neg-for-BTC" factors RISING → bearish for BTC despite up forecast
        if key in {"dxy", "real_yields", "us10y", "fed_rate", "vix"}:
            return _ml(key, value=102.0, prev=100.0)  # change = +2
        if key == "nasdaq":
            return _ml(key, value=14000.0, prev=15000.0)  # falling
        return _ml(key)

    async def fake_price_momentum(_session, sym, ld):
        return -8.0 if sym == "BTC" else None

    async def fake_liquidity(_session):
        return {"liquidity_score": 25.0, "regime": "tight", "missing_data": []}

    async def fake_risk(_session):
        return {"risk_score": 22.0, "regime": "risk_off", "missing_data": []}

    async def fake_derivs(_session):
        return {"leverage_risk_score": 80.0}

    async def fake_events(_session, sym, days=7, limit=10):
        return [{"sentiment": "negative"}, {"sentiment": "negative"}]

    async def fake_dq(_session, sym):
        return None

    async def fake_regime(_session):
        return {"regime_key": "risk_off", "label": "Risk-Off", "confidence": 0.7}

    with patch.object(cs, "_get_latest_forecast", side_effect=fake_get_forecast), \
         patch("app.services.macro_reader.get_macro_latest", side_effect=fake_macro_latest), \
         patch("app.services.conviction_service.get_price_momentum", side_effect=fake_price_momentum), \
         patch("app.services.conviction_service.compute_liquidity_score", side_effect=fake_liquidity), \
         patch("app.services.conviction_service.compute_risk_score", side_effect=fake_risk), \
         patch("app.services.crypto_derivatives_service.get_derivatives_overview", new=AsyncMock(side_effect=fake_derivs)), \
         patch("app.services.event_service.get_recent_events_for_asset", new=AsyncMock(side_effect=fake_events)), \
         patch("app.services.data_quality_service.get_latest_quality_check", new=AsyncMock(side_effect=fake_dq)), \
         patch("app.services.conviction_service.detect_crypto_regime", side_effect=fake_regime), \
         patch("app.services.agents.orchestrator.gather_context", new=AsyncMock(side_effect=Exception("agents disabled"))):
        out = await cs.build_conviction_score(session=None, asset_symbol="BTC", horizon_days=7)

    assert out["conviction_score"] < 50
    assert out["conviction_level"] in ("very_low", "low", "medium")
    # Disagreement should be visible in components
    assert out["components"]["consensus_agreement"] is not None
    assert out["components"]["consensus_agreement"] < 0.5  # 1 - 0.55 spread = 0.45


@pytest.mark.asyncio
async def test_conviction_missing_data_weakens_score():
    """All inputs missing → low score with high missing penalty, not crash."""
    from app.services import conviction_service as cs

    async def fake_get_forecast(*_a, **_kw):
        return None  # no forecast at all

    async def fake_macro_latest(_session, key):
        return MacroLatest.missing_for(key)

    async def fake_price_momentum(_session, sym, ld):
        return None

    async def fake_liquidity(_session):
        return {"liquidity_score": None, "regime": "unknown", "missing_data": ["m2"]}

    async def fake_risk(_session):
        return {"risk_score": None, "regime": "unknown", "missing_data": ["vix"]}

    async def fake_derivs(_session):
        return {"leverage_risk_score": None}

    async def fake_events(_session, sym, days=7, limit=10):
        return []

    async def fake_dq(_session, sym):
        return None

    async def fake_regime(_session):
        return {"regime_key": "neutral", "label": "Neutral", "confidence": 0.0}

    with patch.object(cs, "_get_latest_forecast", side_effect=fake_get_forecast), \
         patch("app.services.macro_reader.get_macro_latest", side_effect=fake_macro_latest), \
         patch("app.services.conviction_service.get_price_momentum", side_effect=fake_price_momentum), \
         patch("app.services.conviction_service.compute_liquidity_score", side_effect=fake_liquidity), \
         patch("app.services.conviction_service.compute_risk_score", side_effect=fake_risk), \
         patch("app.services.crypto_derivatives_service.get_derivatives_overview", new=AsyncMock(side_effect=fake_derivs)), \
         patch("app.services.event_service.get_recent_events_for_asset", new=AsyncMock(side_effect=fake_events)), \
         patch("app.services.data_quality_service.get_latest_quality_check", new=AsyncMock(side_effect=fake_dq)), \
         patch("app.services.conviction_service.detect_crypto_regime", side_effect=fake_regime), \
         patch("app.services.agents.orchestrator.gather_context", new=AsyncMock(side_effect=Exception("agents disabled"))):
        out = await cs.build_conviction_score(session=None, asset_symbol="BTC", horizon_days=7)

    # Doesn't crash, returns a low-conviction record
    assert out["conviction_score"] >= 0  # sane number
    assert out["missing_penalty"] > 0
    assert len(out["missing_components"]) >= 5  # most components missing
    assert out["forecast"] is None


# ── narrative: data-driven, no fabrication ────────────────────────────────────

@pytest.mark.asyncio
async def test_narrative_extracts_drivers_correctly():
    """DXY ↓ + real_yields ↓ → tailwinds; VIX ↑ → headwind."""
    from app.services import narrative_service as ns

    async def fake_macro_latest(_session, key):
        if key == "dxy":         return _ml(key, value=100.0, prev=102.0)  # falling → tailwind
        if key == "real_yields": return _ml(key, value=2.0, prev=2.3)      # falling → tailwind
        if key == "us10y":       return _ml(key, value=4.0, prev=4.0)       # flat
        if key == "fed_rate":    return _ml(key, value=5.0, prev=5.0)       # flat
        if key == "vix":         return _ml(key, value=22.0, prev=18.0)     # rising → headwind
        return _ml(key)

    async def fake_yoy(_session, key, lookback_days=365):
        return None

    async def fake_momentum(_session, sym, ld):
        if sym == "NASDAQ": return 5.0
        if sym == "BTC":    return 8.0
        if sym == "ETH":    return 6.0
        return None

    async def fake_liquidity(_session):
        return {"liquidity_score": 70.0, "regime": "expansive", "missing_data": []}

    async def fake_risk(_session):
        return {"risk_score": 65.0, "regime": "risk_on", "missing_data": []}

    async def fake_regime(_session):
        return {"regime_key": "liquidity_expansion", "label": "Liquidity Expansion", "confidence": 0.75}

    async def fake_overview(_session):
        return {
            "btc": {"close": 65000.0, "momentum_30d_pct": 8.0},
            "eth": {"close": 3500.0, "momentum_30d_pct": 6.0},
            "missing_data": [],
        }

    async def fake_transition(_session):
        return {"transition_key": None, "label": None, "transition_strength": 0.0,
                "transition_direction": None, "historical_rarity": "n/a",
                "signals": [], "explanation": "No active transition"}

    with patch("app.services.narrative_service.get_macro_latest", side_effect=fake_macro_latest), \
         patch("app.services.narrative_service.get_macro_yoy_change", side_effect=fake_yoy), \
         patch("app.services.narrative_service.get_price_momentum", side_effect=fake_momentum), \
         patch("app.services.narrative_service.compute_liquidity_overview", side_effect=fake_liquidity), \
         patch("app.services.narrative_service.compute_risk_overview", side_effect=fake_risk), \
         patch("app.services.narrative_service.detect_crypto_regime", side_effect=fake_regime), \
         patch("app.services.narrative_service.get_crypto_overview", side_effect=fake_overview), \
         patch("app.services.regime_transition_service.detect_regime_transition", side_effect=fake_transition):
        out = await ns.build_market_narrative(session=None, asset_symbol="BTC")

    # Tailwinds include DXY weakening + real yields softening + NASDAQ momentum
    assert any("DXY" in t for t in out["tailwinds"])
    assert any("real yields" in t for t in out["tailwinds"])
    # VIX expanding is a headwind
    assert any("VIX" in h for h in out["headwinds"])
    # No fabricated drivers
    for d in out["drivers"]:
        assert d["factor_key"] in {"dxy", "real_yields", "us10y", "fed_rate", "vix",
                                    "nasdaq_mom", "liquidity_score", "risk_score",
                                    "btc_etf_flows", "stablecoin_supply"}
    # Strength is non-trivial because we have several drivers
    assert out["narrative_strength"] >= 30
    # Summary mentions BTC and a regime
    assert "BTC" in out["summary"]
    assert "Liquidity Expansion" in out["summary"]


@pytest.mark.asyncio
async def test_narrative_missing_inputs_does_not_invent():
    """If everything is missing, narrative is honest about it (no fabricated drivers)."""
    from app.services import narrative_service as ns

    async def fake_macro_latest(_session, key):
        return MacroLatest.missing_for(key)

    async def fake_yoy(_session, key, lookback_days=365):
        return None

    async def fake_momentum(_session, sym, ld):
        return None

    async def fake_liquidity(_session):
        return {"liquidity_score": None, "regime": "unknown", "missing_data": ["m2", "fed_balance_sheet"]}

    async def fake_risk(_session):
        return {"risk_score": None, "regime": "unknown", "missing_data": ["vix"]}

    async def fake_regime(_session):
        return {"regime_key": "neutral", "label": "Neutral", "confidence": 0.0}

    async def fake_overview(_session):
        return {"btc": {"close": None, "momentum_30d_pct": None}, "eth": {"close": None, "momentum_30d_pct": None}, "missing_data": ["BTC price", "ETH price"]}

    async def fake_transition(_session):
        return {"transition_key": None, "label": None, "transition_strength": 0.0,
                "transition_direction": None, "historical_rarity": "n/a",
                "signals": [], "explanation": "No active transition"}

    with patch("app.services.narrative_service.get_macro_latest", side_effect=fake_macro_latest), \
         patch("app.services.narrative_service.get_macro_yoy_change", side_effect=fake_yoy), \
         patch("app.services.narrative_service.get_price_momentum", side_effect=fake_momentum), \
         patch("app.services.narrative_service.compute_liquidity_overview", side_effect=fake_liquidity), \
         patch("app.services.narrative_service.compute_risk_overview", side_effect=fake_risk), \
         patch("app.services.narrative_service.detect_crypto_regime", side_effect=fake_regime), \
         patch("app.services.narrative_service.get_crypto_overview", side_effect=fake_overview), \
         patch("app.services.regime_transition_service.detect_regime_transition", side_effect=fake_transition):
        out = await ns.build_market_narrative(session=None, asset_symbol="BTC")

    assert out["drivers"] == []
    assert out["tailwinds"] == []
    assert out["headwinds"] == []
    assert out["narrative_strength"] == 0
    assert "insufficient" in out["summary"].lower() or "no clearly-trending" in out["summary"].lower()


# ── regime transitions ────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_transition_liquidity_tightening_to_expansion_fires():
    from app.services import regime_transition_service as rts

    async def fake_yoy(_session, key, lookback_days=365):
        return {"reverse_repo": -25.0, "m2": 5.0, "fed_balance_sheet": 3.0}.get(key)

    async def fake_avg(_session, factor_key, days_back_from, days_back_to):
        # DXY rolling lower
        if factor_key == "dxy":
            return 95.0 if days_back_from == 30 else 100.0
        return None

    async def fake_momentum(_session, sym, ld):
        return None

    with patch("app.services.regime_transition_service.get_macro_yoy_change", side_effect=fake_yoy), \
         patch("app.services.regime_transition_service._avg_in_window", side_effect=fake_avg), \
         patch("app.services.regime_transition_service.get_price_momentum", side_effect=fake_momentum):
        out = await rts.detect_regime_transition(session=None)

    assert out["transition_key"] == "liquidity_tightening_to_expansion"
    assert out["transition_strength"] >= 0.5
    assert out["historical_rarity"] == "rare"
    assert any("M2" in s for s in out["signals"])


@pytest.mark.asyncio
async def test_transition_no_signal_returns_no_transition():
    from app.services import regime_transition_service as rts

    async def fake_yoy(*_a, **_kw):
        return None

    async def fake_avg(*_a, **_kw):
        return None

    async def fake_momentum(*_a, **_kw):
        return None

    with patch("app.services.regime_transition_service.get_macro_yoy_change", side_effect=fake_yoy), \
         patch("app.services.regime_transition_service._avg_in_window", side_effect=fake_avg), \
         patch("app.services.regime_transition_service.get_price_momentum", side_effect=fake_momentum):
        out = await rts.detect_regime_transition(session=None)

    assert out["transition_key"] is None
    assert out["transition_strength"] == 0.0
    assert out["signals"] == []


@pytest.mark.asyncio
async def test_transition_risk_off_to_risk_on_fires():
    from app.services import regime_transition_service as rts

    async def fake_yoy(*_a, **_kw):
        return None  # liquidity transitions won't fire

    async def fake_avg(_session, factor_key, days_back_from, days_back_to):
        if factor_key == "vix":
            return 15.0 if days_back_from == 30 else 25.0  # VIX dropping
        if factor_key == "dxy":
            return 99.0 if days_back_from == 30 else 102.0  # DXY softening
        return None

    async def fake_momentum(_session, sym, ld):
        return {"NASDAQ": 8.0, "BTC": 12.0, "SP500": 5.0}.get(sym)

    with patch("app.services.regime_transition_service.get_macro_yoy_change", side_effect=fake_yoy), \
         patch("app.services.regime_transition_service._avg_in_window", side_effect=fake_avg), \
         patch("app.services.regime_transition_service.get_price_momentum", side_effect=fake_momentum):
        out = await rts.detect_regime_transition(session=None)

    assert out["transition_key"] == "risk_off_to_risk_on"
    assert out["transition_strength"] >= 0.5
    assert any("BTC" in s or "NASDAQ" in s or "VIX" in s for s in out["signals"])
