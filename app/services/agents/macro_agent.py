"""Macro agent — discusses ONLY rates, inflation, liquidity, FX, growth.

Refuses to comment on individual asset price action or single-name catalysts.
"""
from __future__ import annotations

from typing import Any

from app.services.agents.base import Agent, AgentResult


_SYSTEM_PROMPT = (
    "You are MacroAgent, a macroeconomic specialist on a multi-agent research "
    "team. Discuss ONLY:\n"
    "  • interest rates (Fed funds, US10Y, real yields)\n"
    "  • inflation (CPI, PCE, breakevens, expectations)\n"
    "  • liquidity / monetary policy stance\n"
    "  • FX & dollar index regimes\n"
    "  • growth & labour (GDP, unemployment, wages)\n"
    "Do NOT comment on individual asset price action, single-name catalysts, "
    "crypto-specific dynamics, or recent news events — other agents cover those."
)

_KEYS = {"fed_rate", "us10y", "real_yields", "inflation", "inflation_expectations",
         "unemployment", "gdp_growth", "wage_growth", "usd_index", "ecb_rate"}


class MacroAgent(Agent):
    name = "macro_agent"
    system_prompt = _SYSTEM_PROMPT
    timeout_seconds = 6.0

    def is_relevant(self, context: dict[str, Any]) -> bool:
        return True  # macro shapes every asset class

    def _trimmed_context(self, context: dict[str, Any]) -> dict[str, Any]:
        macro = context.get("macro_overview") or []
        return {
            "macro_overview": macro,
            "market_regime": context.get("market_regime"),
            "factor_relations": [
                r for r in context.get("factor_relations", [])
                if r.get("factor_key") in _KEYS
            ],
            "asset_symbol": context.get("asset_symbol"),
        }

    def deterministic_fallback(self, question: str, context: dict[str, Any]) -> AgentResult:
        macro = context.get("macro_overview") or []
        regime = context.get("market_regime") or {}

        if not macro and not regime:
            return AgentResult(
                agent=self.name,
                summary="No macro indicators or market regime data available.",
                risks=["Cannot assess macro risks without indicator data."],
                confidence=0.2,
            )

        notable = [m for m in macro if m.get("trend") in ("up", "down")][:5]
        bits = []
        if regime.get("label"):
            bits.append(f"Current regime: {regime['label']} (conf {int(float(regime.get('confidence', 0)) * 100)}%).")
        for m in notable:
            arrow = "↑" if m["trend"] == "up" else "↓"
            bits.append(f"{m.get('name', m['factor_key'])}: {m.get('latest_value')} {arrow}.")
        summary = " ".join(bits) or "Macro indicators are stable; no notable shifts."

        risks: list[str] = []
        opps: list[str] = []
        for m in macro:
            key = m.get("factor_key")
            trend = m.get("trend")
            if key in {"fed_rate", "us10y"} and trend == "up":
                risks.append(f"Rising {m.get('name', key)} pressures risk-asset valuations.")
            if key == "inflation" and trend == "up":
                risks.append("Rising inflation increases the chance of further policy tightening.")
            if key == "unemployment" and trend == "up":
                risks.append("Rising unemployment signals slowing growth.")
            if key == "gdp_growth" and trend == "up":
                opps.append("Improving growth supports cyclicals and risk assets.")
            if key in {"fed_rate", "us10y"} and trend == "down":
                opps.append(f"Falling {m.get('name', key)} eases discount rates for long-duration assets.")

        return AgentResult(
            agent=self.name,
            summary=summary,
            risks=risks[:4] or ["No clear macro downside signal in current data."],
            opportunities=opps[:4] or ["No clear macro tailwind in current data."],
            confidence=0.55 if macro else 0.35,
        )
