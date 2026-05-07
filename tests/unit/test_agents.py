"""Unit tests for the multi-agent system.

These deliberately avoid the DB and OpenAI: agents are exercised with the
deterministic-fallback path (OPENAI_ENABLED=False or simply because the
provided context is enough to short-circuit).
"""
from __future__ import annotations

import asyncio
from unittest.mock import patch

import pytest

from app.services.agents import (
    ALL_AGENTS,
    CryptoAgent,
    EventAgent,
    MacroAgent,
    PortfolioAgent,
    RiskAgent,
    build_consensus,
    run_agents,
)
from app.services.agents.base import AgentResult


# ── deterministic fallbacks ───────────────────────────────────────────────────

def test_macro_agent_fallback_with_data():
    ctx = {
        "asset_symbol": "BTC",
        "macro_overview": [
            {"factor_key": "fed_rate", "name": "Fed Funds", "trend": "up", "latest_value": 5.5},
            {"factor_key": "us10y", "name": "US 10Y", "trend": "up", "latest_value": 4.5},
            {"factor_key": "gdp_growth", "name": "GDP", "trend": "up", "latest_value": 2.1},
        ],
        "market_regime": {"label": "Risk-On", "confidence": 0.7},
        "factor_relations": [],
    }
    r = MacroAgent().deterministic_fallback("What's the macro setup?", ctx).clamp()
    assert r.agent == "macro_agent"
    assert r.summary  # non-empty
    # Rising Fed Funds and US 10Y should each generate a "Rising X" risk
    assert any("Fed Funds" in x and "Rising" in x for x in r.risks)
    assert any("US 10Y" in x and "Rising" in x for x in r.risks)
    # Rising GDP should appear as opportunity
    assert any("growth" in x.lower() for x in r.opportunities)
    assert 0.0 <= r.confidence <= 1.0


def test_risk_agent_fallback_uses_breakdown():
    ctx = {
        "asset_symbol": "BTC",
        "forecast": {
            "direction": "up",
            "probability": 0.65,
            "confidence": 0.55,
            "confidence_breakdown": {"momentum_signal": 0.3, "factor_signal": 0.8},
        },
        "explanation": {"risks": [{"description": "Volatility regime shift"}]},
        "data_quality": {"freshness_score": 0.5, "completeness_score": 0.4, "reliability_score": 0.4},
    }
    r = RiskAgent().deterministic_fallback("Risks?", ctx).clamp()
    assert "Volatility regime shift" in r.risks
    # weakest component should be flagged
    assert any("momentum" in x.lower() for x in r.risks)
    # data quality below 0.6 → flagged
    assert any("data quality" in x.lower() for x in r.risks)
    # risk agent never produces opportunities
    assert r.opportunities == []


def test_portfolio_agent_concentration_flag():
    ctx = {
        "portfolio_analysis": {
            "portfolio_name": "Demo",
            "overall_risk": "high",
            "risk_drivers": ["Concentrated in crypto"],
            "positions": [
                {"asset_symbol": "BTC", "weight": 0.7},
                {"asset_symbol": "ETH", "weight": 0.3},
            ],
        }
    }
    r = PortfolioAgent().deterministic_fallback("How risky is my book?", ctx).clamp()
    assert any("BTC" in x and "70%" in x for x in r.risks)
    assert "Demo" in r.summary


def test_event_agent_balances_sentiment():
    ctx = {
        "asset_symbol": "BTC",
        "recent_events": [
            {"title": "ETF inflows record", "sentiment": "positive"},
            {"title": "ETF inflows continue", "sentiment": "positive"},
            {"title": "Exchange hack", "sentiment": "negative"},
        ],
    }
    r = EventAgent().deterministic_fallback("Any news?", ctx).clamp()
    assert "3 recent event" in r.summary
    assert any("Exchange hack" in x for x in r.risks)
    assert any("ETF" in x for x in r.opportunities)


def test_event_agent_empty_events():
    r = EventAgent().deterministic_fallback("Any news?", {"asset_symbol": "BTC", "recent_events": []}).clamp()
    assert "No recent" in r.summary
    assert r.risks == [] and r.opportunities == []


def test_crypto_agent_relevant_only_for_crypto():
    ca = CryptoAgent()
    assert ca.is_relevant({"asset_symbol": "BTC"}) is True
    assert ca.is_relevant({"asset_symbol": "GOLD"}) is False
    assert ca.is_relevant({"asset_symbol": None, "question": "what's bitcoin doing?"}) is True
    assert ca.is_relevant({"asset_symbol": None, "question": "rates?"}) is False


def test_portfolio_agent_relevant_only_with_positions():
    pa = PortfolioAgent()
    assert pa.is_relevant({"portfolio_analysis": {"positions": [{"asset_symbol": "BTC"}]}}) is True
    assert pa.is_relevant({"portfolio_analysis": {"positions": []}}) is False
    assert pa.is_relevant({}) is False


# ── consensus aggregation ─────────────────────────────────────────────────────

def test_consensus_agreement_levels():
    high_agree = [
        AgentResult(agent="a", summary="x", confidence=0.7),
        AgentResult(agent="b", summary="y", confidence=0.75),
    ]
    assert build_consensus(high_agree)["agreement"] == "agreement"

    partial = [
        AgentResult(agent="a", summary="x", confidence=0.3),
        AgentResult(agent="b", summary="y", confidence=0.55),
    ]
    assert build_consensus(partial)["agreement"] == "partial"

    disagree = [
        AgentResult(agent="a", summary="x", confidence=0.2),
        AgentResult(agent="b", summary="y", confidence=0.85),
    ]
    assert build_consensus(disagree)["agreement"] == "disagreement"


def test_consensus_dedupes_risks_and_opps():
    res = [
        AgentResult(agent="a", summary="A", risks=["Vol up", "Rates rising"], opportunities=["Liquidity"]),
        AgentResult(agent="b", summary="B", risks=["Rates rising", "Concentration"], opportunities=["Liquidity"]),
    ]
    c = build_consensus(res)
    assert c["key_risks"] == ["Vol up", "Rates rising", "Concentration"]
    assert c["key_opportunities"] == ["Liquidity"]
    assert c["agent_count"] == 2


def test_consensus_combined_confidence_is_mean():
    res = [
        AgentResult(agent="a", summary="A", confidence=0.4),
        AgentResult(agent="b", summary="B", confidence=0.8),
    ]
    c = build_consensus(res)
    assert c["combined_confidence"] == pytest.approx(0.6)
    assert c["confidence_spread"] == pytest.approx(0.4)


def test_consensus_empty_results():
    c = build_consensus([])
    assert c["agent_count"] == 0
    assert c["combined_confidence"] == 0.0


# ── orchestrator: parallel + isolated failure ─────────────────────────────────

@pytest.mark.asyncio
async def test_run_agents_one_timeout_does_not_break_others():
    """A timeout in MacroAgent must not prevent other agents from returning."""
    ctx = {
        "asset_symbol": "BTC",
        "asset_type": "crypto",
        "question": "outlook for bitcoin",
        "macro_overview": [{"factor_key": "fed_rate", "name": "Fed", "trend": "up", "latest_value": 5.0}],
        "market_regime": {"label": "Risk-On", "confidence": 0.7},
        "factor_relations": [],
        "forecast": {"direction": "up", "probability": 0.6, "confidence": 0.55,
                     "confidence_breakdown": {"momentum": 0.5}},
        "explanation": None,
        "recent_events": [{"title": "ETF flows", "sentiment": "positive"}],
        "portfolio_analysis": None,
        "data_quality": None,
        "review_summary": None,
    }

    # Simulate OpenAI being enabled but the helper raising TimeoutError.
    async def boom(*_a, **_kw):
        raise asyncio.TimeoutError()

    with patch("app.config.settings.OPENAI_ENABLED", True), \
         patch("app.config.settings.OPENAI_API_KEY", "sk-test"), \
         patch("app.services.agents.base.call_gpt_json", side_effect=boom):
        out = await run_agents("outlook for bitcoin", ctx)

    # All relevant agents should still appear in the output.
    names = {a.agent for a in out["agents"]}
    assert {"macro_agent", "crypto_agent", "risk_agent", "event_agent"}.issubset(names)
    # Each should be in fallback mode and report the timeout error.
    for a in out["agents"]:
        assert a.mode == "fallback"
        assert a.error == "timeout"
        assert a.summary  # never empty
    # Consensus aggregates all of them.
    assert out["consensus"]["agent_count"] == len(out["agents"])
    assert out["consensus"]["combined_confidence"] >= 0.0


@pytest.mark.asyncio
async def test_run_agents_disabled_openai_uses_fallbacks():
    ctx = {
        "asset_symbol": None,
        "question": "macro?",
        "macro_overview": [],
        "market_regime": None,
        "factor_relations": [],
    }
    with patch("app.config.settings.OPENAI_ENABLED", False):
        out = await run_agents("macro?", ctx)

    assert out["agents"], "Should fall back to baseline (macro+risk) when nothing relevant"
    for a in out["agents"]:
        assert a.mode == "fallback"
        assert a.error is None  # not a forced failure, just disabled


def test_registry_contains_all_five_agents():
    assert set(ALL_AGENTS) == {
        "macro_agent", "crypto_agent", "risk_agent", "portfolio_agent", "event_agent",
    }
