"""Agent base class + shared result type.

Every agent receives the same structured context dict and must respond with
{summary, risks, opportunities, confidence}. The base class wires up the GPT
call (with strict per-role system prompt and JSON-only output) plus a
deterministic fallback path so that timeouts or API failures cannot break the
overall response.
"""
from __future__ import annotations

import asyncio
import logging
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any

from app.services.agents.gpt_helpers import call_gpt_json

logger = logging.getLogger(__name__)


@dataclass
class AgentResult:
    """One agent's structured output."""
    agent: str
    summary: str
    risks: list[str] = field(default_factory=list)
    opportunities: list[str] = field(default_factory=list)
    confidence: float = 0.5
    mode: str = "fallback"          # "gpt" | "fallback"
    latency_ms: int = 0
    error: str | None = None

    def clamp(self) -> "AgentResult":
        """Clamp confidence to [0, 1] and trim text fields to safe sizes."""
        self.confidence = max(0.0, min(1.0, float(self.confidence)))
        self.summary = (self.summary or "").strip()[:1200]
        self.risks = [str(r).strip() for r in (self.risks or []) if str(r).strip()][:6]
        self.opportunities = [str(o).strip() for o in (self.opportunities or []) if str(o).strip()][:6]
        return self


class Agent(ABC):
    """Abstract role-specialised agent."""

    name: str = "base_agent"
    system_prompt: str = ""
    timeout_seconds: float = 6.0  # per-call upper bound

    def is_relevant(self, context: dict[str, Any]) -> bool:
        """Should this agent run for the given context? Default: yes."""
        return True

    @abstractmethod
    def deterministic_fallback(self, question: str, context: dict[str, Any]) -> AgentResult:
        """Build a structured result without calling GPT."""
        ...

    def _trimmed_context(self, context: dict[str, Any]) -> dict[str, Any]:
        """Subclass hook: pass a smaller/role-specific slice of context to GPT.

        Default: pass the full context. Subclasses override to keep the prompt
        small and on-topic, which improves both latency and answer quality.
        """
        return context

    async def run(self, question: str, context: dict[str, Any]) -> AgentResult:
        """Run the agent: GPT first, deterministic fallback on any failure.

        Bounded by self.timeout_seconds — never raises.
        """
        t0 = time.monotonic()
        gpt_ctx = self._trimmed_context(context)

        # Local imports keep this module test-friendly when openai isn't installed.
        from app.config import settings  # noqa: PLC0415

        if not (settings.OPENAI_ENABLED and settings.OPENAI_API_KEY):
            r = self.deterministic_fallback(question, context).clamp()
            r.latency_ms = int((time.monotonic() - t0) * 1000)
            return r

        try:
            data = await asyncio.wait_for(
                call_gpt_json(self.system_prompt, question, gpt_ctx),
                timeout=self.timeout_seconds,
            )
            r = AgentResult(
                agent=self.name,
                summary=data.get("summary", ""),
                risks=list(data.get("risks", []) or []),
                opportunities=list(data.get("opportunities", []) or []),
                confidence=float(data.get("confidence", 0.5)),
                mode="gpt",
            ).clamp()
            r.latency_ms = int((time.monotonic() - t0) * 1000)
            return r
        except asyncio.TimeoutError:
            logger.warning("[agent.%s] timeout after %.1fs", self.name, self.timeout_seconds)
            r = self.deterministic_fallback(question, context).clamp()
            r.error = "timeout"
            r.latency_ms = int((time.monotonic() - t0) * 1000)
            return r
        except Exception as exc:
            logger.warning("[agent.%s] gpt failed (%s) — falling back", self.name, type(exc).__name__)
            r = self.deterministic_fallback(question, context).clamp()
            r.error = type(exc).__name__
            r.latency_ms = int((time.monotonic() - t0) * 1000)
            return r
