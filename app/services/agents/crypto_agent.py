"""Crypto agent — discusses ONLY crypto-specific dynamics.

Activates only for crypto assets or when the question references crypto.
"""
from __future__ import annotations

from typing import Any

from app.services.agents.base import Agent, AgentResult


_SYSTEM_PROMPT = (
    "You are CryptoAgent, a digital-asset specialist on a multi-agent research "
    "team. Discuss ONLY:\n"
    "  • crypto-specific drivers (BTC dominance, on-chain activity, hash rate)\n"
    "  • spot/derivatives market structure for digital assets\n"
    "  • regulatory or protocol-level catalysts for crypto\n"
    "  • crypto correlation regimes vs. equities and gold\n"
    "Do NOT discuss equities, commodities, FX, or general macro — other agents "
    "cover those. Stay strictly inside the crypto domain."
)

_CRYPTO_SYMBOLS = {"BTC", "ETH", "SOL", "ADA", "BNB", "XRP", "DOGE", "DOT", "LINK"}
_CRYPTO_KEYWORDS = {"crypto", "bitcoin", "btc", "ethereum", "eth", "altcoin", "on-chain", "hash rate"}


class CryptoAgent(Agent):
    name = "crypto_agent"
    system_prompt = _SYSTEM_PROMPT
    timeout_seconds = 6.0

    def is_relevant(self, context: dict[str, Any]) -> bool:
        sym = (context.get("asset_symbol") or "").upper()
        if sym in _CRYPTO_SYMBOLS:
            return True
        atype = (context.get("asset_type") or "").lower()
        if atype == "crypto":
            return True
        q = (context.get("question") or "").lower()
        return any(kw in q for kw in _CRYPTO_KEYWORDS)

    def _trimmed_context(self, context: dict[str, Any]) -> dict[str, Any]:
        return {
            "asset_symbol": context.get("asset_symbol"),
            "asset_type": context.get("asset_type"),
            "forecast": context.get("forecast"),
            "factor_relations": [
                r for r in context.get("factor_relations", [])
                if r.get("factor_key") in {"network_activity", "hash_rate", "btc", "market_sentiment"}
            ],
            "recent_events": [
                e for e in context.get("recent_events", [])
                if (e.get("asset_symbol") or "").upper() in _CRYPTO_SYMBOLS
            ],
        }

    def deterministic_fallback(self, question: str, context: dict[str, Any]) -> AgentResult:
        sym = context.get("asset_symbol") or "the asset"
        fc = context.get("forecast") or {}

        if not fc:
            return AgentResult(
                agent=self.name,
                summary=f"No active crypto forecast for {sym}; cannot infer near-term direction.",
                risks=["Forecast unavailable — direction and confidence are unknown."],
                opportunities=[],
                confidence=0.25,
            )

        direction = fc.get("direction", "neutral")
        prob = float(fc.get("probability", 0.0))
        conf = float(fc.get("confidence", 0.0))

        summary = (
            f"{sym} 7-day model leans {direction} with {int(prob * 100)}% probability "
            f"(model confidence {int(conf * 100)}%)."
        )

        risks = ["Crypto markets remain high-vol; forecast confidence narrows on regime shifts."]
        opps: list[str] = []
        if direction == "up":
            opps.append(f"Probability skew favours {sym} continuation if liquidity stays supportive.")
        elif direction == "down":
            risks.append(f"Drawdown risk elevated while {sym} signal is bearish.")

        return AgentResult(
            agent=self.name,
            summary=summary,
            risks=risks,
            opportunities=opps,
            confidence=max(0.3, min(0.85, conf)),
        )
