"""Event agent — discusses ONLY recent market events / catalysts."""
from __future__ import annotations

from typing import Any

from app.services.agents.base import Agent, AgentResult


_SYSTEM_PROMPT = (
    "You are EventAgent, a news/catalyst specialist on a multi-agent research "
    "team. Discuss ONLY:\n"
    "  • recent market events from the provided list (last few days)\n"
    "  • event sentiment, source, and impact score as supplied\n"
    "  • how these specific events plausibly affect the named asset\n"
    "Do NOT extrapolate beyond the provided events. Do NOT cite events that "
    "are not in the input. If the event list is empty, say so clearly."
)


class EventAgent(Agent):
    name = "event_agent"
    system_prompt = _SYSTEM_PROMPT
    timeout_seconds = 6.0

    def is_relevant(self, context: dict[str, Any]) -> bool:
        events = context.get("recent_events") or []
        if events:
            return True
        q = (context.get("question") or "").lower()
        return any(kw in q for kw in ("news", "event", "catalyst", "headline"))

    def _trimmed_context(self, context: dict[str, Any]) -> dict[str, Any]:
        return {
            "asset_symbol": context.get("asset_symbol"),
            "recent_events": context.get("recent_events", []),
        }

    def deterministic_fallback(self, question: str, context: dict[str, Any]) -> AgentResult:
        sym = context.get("asset_symbol") or "the asset"
        events = context.get("recent_events") or []

        if not events:
            return AgentResult(
                agent=self.name,
                summary=f"No recent market events on file for {sym}.",
                risks=[],
                opportunities=[],
                confidence=0.3,
            )

        pos = [e for e in events if (e.get("sentiment") or "").lower() == "positive"]
        neg = [e for e in events if (e.get("sentiment") or "").lower() == "negative"]
        net = len(pos) - len(neg)

        bullets = []
        for e in events[:3]:
            title = e.get("title", "(untitled)")
            sent = e.get("sentiment", "neutral")
            bullets.append(f"{title} [{sent}]")

        summary = (
            f"{len(events)} recent event(s) for {sym}: {len(pos)} positive, "
            f"{len(neg)} negative. Top: " + "; ".join(bullets) + "."
        )

        risks = [f"Negative catalyst: {e.get('title')}" for e in neg[:3] if e.get("title")]
        opps = [f"Positive catalyst: {e.get('title')}" for e in pos[:3] if e.get("title")]

        # Confidence reflects how decisive the event balance is
        decisiveness = abs(net) / max(len(events), 1)
        confidence = 0.45 + 0.35 * decisiveness

        return AgentResult(
            agent=self.name,
            summary=summary,
            risks=risks,
            opportunities=opps,
            confidence=confidence,
        )
