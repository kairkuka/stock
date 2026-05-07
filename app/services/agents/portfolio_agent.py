"""Portfolio agent — discusses ONLY portfolio composition, exposures, weights."""
from __future__ import annotations

from typing import Any

from app.services.agents.base import Agent, AgentResult


_SYSTEM_PROMPT = (
    "You are PortfolioAgent, a portfolio specialist on a multi-agent research "
    "team. Discuss ONLY:\n"
    "  • position weights and concentration\n"
    "  • asset-class and factor exposures within the portfolio\n"
    "  • portfolio-level risk drivers\n"
    "Do NOT comment on individual macro indicators, single-asset directional "
    "calls, or recent news — other agents cover those."
)


class PortfolioAgent(Agent):
    name = "portfolio_agent"
    system_prompt = _SYSTEM_PROMPT
    timeout_seconds = 6.0

    def is_relevant(self, context: dict[str, Any]) -> bool:
        pa = context.get("portfolio_analysis") or {}
        return bool(pa.get("positions"))

    def _trimmed_context(self, context: dict[str, Any]) -> dict[str, Any]:
        return {
            "portfolio_analysis": context.get("portfolio_analysis"),
            "market_regime": context.get("market_regime"),
        }

    def deterministic_fallback(self, question: str, context: dict[str, Any]) -> AgentResult:
        pa = context.get("portfolio_analysis") or {}
        positions = pa.get("positions") or []

        if not positions:
            return AgentResult(
                agent=self.name,
                summary="No portfolio positions provided — portfolio analysis unavailable.",
                risks=["Cannot assess concentration without position data."],
                confidence=0.2,
            )

        name = pa.get("portfolio_name", "the portfolio")
        risk = (pa.get("overall_risk") or "unknown").upper()
        drivers = pa.get("risk_drivers") or []

        # Concentration check
        weights = [(p.get("asset_symbol"), float(p.get("weight") or 0.0)) for p in positions]
        weights.sort(key=lambda x: x[1], reverse=True)
        top_sym, top_w = weights[0] if weights else (None, 0.0)

        risks = list(drivers)
        opps: list[str] = []
        if top_w > 0.5:
            risks.append(f"High concentration: {top_sym} is {int(top_w * 100)}% of {name}.")
        elif top_w > 0.3:
            risks.append(f"Notable concentration: {top_sym} is {int(top_w * 100)}% of {name}.")
        else:
            opps.append("Position weights are reasonably diversified.")

        summary = (
            f"{name}: {len(positions)} position(s), overall risk {risk}, "
            f"largest holding {top_sym} ({int(top_w * 100)}%)."
        )

        return AgentResult(
            agent=self.name,
            summary=summary,
            risks=risks[:5] or ["No portfolio-level risk drivers flagged."],
            opportunities=opps[:3],
            confidence=0.6,
        )
