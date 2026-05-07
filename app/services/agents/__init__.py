"""
Multi-agent research system.

Each agent is a thin role-specialised wrapper around GPT with a deterministic
fallback path. The orchestrator runs all relevant agents in parallel and
builds a consensus across their outputs.

Public API
----------
ALL_AGENTS               — registry of agent instances by name
run_agents(question, ctx) — orchestrator entry point
build_consensus(results)  — pure aggregation helper (also tested in isolation)
"""

from app.services.agents.base import Agent, AgentResult
from app.services.agents.crypto_agent import CryptoAgent
from app.services.agents.event_agent import EventAgent
from app.services.agents.macro_agent import MacroAgent
from app.services.agents.orchestrator import build_consensus, run_agents
from app.services.agents.portfolio_agent import PortfolioAgent
from app.services.agents.risk_agent import RiskAgent

ALL_AGENTS: dict[str, Agent] = {
    a.name: a
    for a in (
        MacroAgent(),
        CryptoAgent(),
        RiskAgent(),
        PortfolioAgent(),
        EventAgent(),
    )
}

__all__ = [
    "ALL_AGENTS",
    "Agent",
    "AgentResult",
    "MacroAgent",
    "CryptoAgent",
    "RiskAgent",
    "PortfolioAgent",
    "EventAgent",
    "run_agents",
    "build_consensus",
]
