"""Risk agent — discusses ONLY downside, drawdowns, model confidence."""
from __future__ import annotations

from typing import Any

from app.services.agents.base import Agent, AgentResult


_SYSTEM_PROMPT = (
    "You are RiskAgent, a risk specialist on a multi-agent research team. "
    "Discuss ONLY:\n"
    "  • downside scenarios and tail risks for the named asset/portfolio\n"
    "  • forecast confidence and the weakest model components\n"
    "  • data-quality and freshness concerns\n"
    "  • known model mistakes from the review summary\n"
    "Do NOT make directional or upside calls — opportunities are out of scope. "
    "Be quantitative when probabilities or scores are present."
)


class RiskAgent(Agent):
    name = "risk_agent"
    system_prompt = _SYSTEM_PROMPT
    timeout_seconds = 6.0

    def is_relevant(self, context: dict[str, Any]) -> bool:
        return True  # risk is always in scope

    def _trimmed_context(self, context: dict[str, Any]) -> dict[str, Any]:
        return {
            "asset_symbol": context.get("asset_symbol"),
            "forecast": context.get("forecast"),
            "explanation_risks": (context.get("explanation") or {}).get("risks"),
            "data_quality": context.get("data_quality"),
            "review_summary": context.get("review_summary"),
            "market_regime": context.get("market_regime"),
        }

    def deterministic_fallback(self, question: str, context: dict[str, Any]) -> AgentResult:
        sym = context.get("asset_symbol") or "the asset"
        fc = context.get("forecast") or {}
        exp = context.get("explanation") or {}
        dq = context.get("data_quality") or {}

        risks: list[str] = []
        for r in (exp.get("risks") or []):
            desc = r.get("description") if isinstance(r, dict) else str(r)
            if desc:
                risks.append(desc)

        conf = float(fc.get("confidence", 0.0)) if fc else 0.0
        if fc:
            risks.append(
                f"Model confidence is {int(conf * 100)}% — outcomes outside the projected range remain plausible."
            )
            breakdown = fc.get("confidence_breakdown") or {}
            if breakdown:
                weakest = min(breakdown, key=breakdown.__getitem__)
                risks.append(f"Weakest model component: {weakest.replace('_', ' ')}.")

        if dq:
            score = (
                0.4 * float(dq.get("freshness_score", 0))
                + 0.4 * float(dq.get("completeness_score", 0))
                + 0.2 * float(dq.get("reliability_score", 0))
            )
            if score < 0.6:
                risks.append(f"Data quality score for {sym} is low ({score:.2f}) — treat signals with caution.")

        review = context.get("review_summary") or {}
        for m in (review.get("common_mistakes") or [])[:2]:
            desc = m.get("description") if isinstance(m, dict) else str(m)
            if desc:
                risks.append(f"Recurring model pattern: {desc}")

        summary = (
            f"Risk posture for {sym}: " +
            (f"forecast confidence {int(conf * 100)}%. " if fc else "no active forecast. ") +
            f"{len(risks)} concrete risk item(s) identified."
        )

        return AgentResult(
            agent=self.name,
            summary=summary,
            risks=risks or ["No specific risk flags from current data."],
            opportunities=[],  # by design
            confidence=0.6 if (fc or risks) else 0.35,
        )
