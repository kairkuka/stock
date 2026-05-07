"""Multi-agent orchestrator + consensus aggregation.

Public API
----------
gather_context(session, request) → dict
    Build the structured context used by every agent. Single DB hit per source.

run_agents(question, context, agents=None) → dict
    Run all relevant agents in parallel, build a consensus, return both.

build_consensus(results) → dict
    Pure function: aggregate already-computed AgentResult list. Easy to test.
"""
from __future__ import annotations

import asyncio
import logging
import time
import uuid
from typing import Any, Iterable

from sqlalchemy.ext.asyncio import AsyncSession

from app.services.agents.base import Agent, AgentResult

logger = logging.getLogger(__name__)


# ── Context gathering ─────────────────────────────────────────────────────────

async def gather_context(
    session: AsyncSession,
    question: str,
    asset_symbol: str | None,
    portfolio_id: uuid.UUID | None,
    region_key: str = "global",
) -> dict[str, Any]:
    """Build the shared structured context dict for all agents.

    Reuses the analyst service's _fetch_context + _build_sources so that the
    agents see the same data shape as the existing /analyst/ask endpoint.
    Adds macro_overview which agents (especially MacroAgent) want.
    """
    from app.services.analyst_service import _build_sources, _fetch_context  # noqa: PLC0415

    # Ask the analyst service to gather the standard slice; we don't care about
    # question_type since each agent uses its own slice.
    ctx = await _fetch_context(
        session,
        asset_symbol=asset_symbol,
        portfolio_id=portfolio_id,
        question_type="outlook",
        region_key=region_key,
    )
    sources = _build_sources(ctx)

    # Add macro overview (separate query, kept lightweight).
    macro_overview: list[dict[str, Any]] = []
    try:
        from sqlalchemy import text  # noqa: PLC0415
        result = await session.execute(text("""
            WITH ranked AS (
                SELECT factor_key, date, value::float AS value, source,
                       ROW_NUMBER() OVER (PARTITION BY factor_key ORDER BY date DESC) AS rn
                FROM macro_factors
            ),
            latest AS (
                SELECT factor_key, value AS latest_value, date AS latest_value_date, source
                FROM ranked WHERE rn = 1
            ),
            prev AS (
                SELECT factor_key, value AS previous_value FROM ranked WHERE rn = 2
            )
            SELECT f.factor_key, f.name, f.category, f.unit, l.source,
                   l.latest_value, l.latest_value_date, p.previous_value
            FROM factors f
            JOIN latest l ON f.factor_key = l.factor_key
            LEFT JOIN prev p ON f.factor_key = p.factor_key
        """))
        for row in result.mappings().all():
            lv, pv = row["latest_value"], row["previous_value"]
            change = (lv - pv) if lv is not None and pv is not None else None
            trend = "flat"
            if change is not None:
                trend = "up" if change > 0.001 else "down" if change < -0.001 else "flat"
            macro_overview.append({
                "factor_key": row["factor_key"],
                "name": row["name"],
                "category": row["category"],
                "unit": row["unit"],
                "source": row["source"],
                "latest_value": lv,
                "latest_value_date": row["latest_value_date"].isoformat() if row["latest_value_date"] else None,
                "previous_value": pv,
                "change": change,
                "trend": trend,
            })
    except Exception:
        logger.debug("[agents] macro_overview query failed", exc_info=True)

    return {
        "question": question,
        "asset_symbol": asset_symbol,
        "asset_type": (ctx.asset.asset_type if ctx.asset else None),
        "region_key": region_key,
        "macro_overview": macro_overview,
        **sources,
    }


# ── Orchestration ─────────────────────────────────────────────────────────────

async def _run_one(agent: Agent, question: str, context: dict[str, Any]) -> AgentResult:
    """Wrapper that catches *anything* — orchestration must never raise."""
    try:
        return await agent.run(question, context)
    except Exception as exc:
        logger.exception("[agents] %s.run() raised — recording fallback", agent.name)
        r = agent.deterministic_fallback(question, context).clamp()
        r.error = type(exc).__name__
        return r


async def run_agents(
    question: str,
    context: dict[str, Any],
    agents: Iterable[Agent] | None = None,
) -> dict[str, Any]:
    """Run relevant agents in parallel, return {agents, consensus}."""
    from app.services.agents import ALL_AGENTS  # local import avoids cycle  # noqa: PLC0415

    pool = list(agents) if agents is not None else list(ALL_AGENTS.values())
    selected = [a for a in pool if a.is_relevant(context)]

    if not selected:
        # Always run macro + risk as a baseline so the response is never empty.
        selected = [ALL_AGENTS["macro_agent"], ALL_AGENTS["risk_agent"]]

    t0 = time.monotonic()
    results: list[AgentResult] = await asyncio.gather(
        *[_run_one(a, question, context) for a in selected],
        return_exceptions=False,  # _run_one is itself bullet-proof
    )
    elapsed_ms = int((time.monotonic() - t0) * 1000)
    logger.info(
        "[agents] ran %d agents in %dms (modes=%s)",
        len(results), elapsed_ms,
        {r.agent: r.mode for r in results},
    )

    consensus = build_consensus(results)
    return {"agents": results, "consensus": consensus}


# ── Consensus aggregation ─────────────────────────────────────────────────────

def _dedupe_keep_order(items: Iterable[str], limit: int) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for it in items:
        key = it.strip().lower()
        if key and key not in seen:
            seen.add(key)
            out.append(it.strip())
            if len(out) >= limit:
                break
    return out


def build_consensus(results: list[AgentResult]) -> dict[str, Any]:
    """Aggregate per-agent outputs into a single consensus dict.

    - combined_confidence: simple mean of confidences
    - agreement: based on confidence spread (max - min)
    - key_risks/opportunities: deduplicated, top-N across all agents
    - summary: machine-built — never invents content
    """
    if not results:
        return {
            "summary": "No agents produced output.",
            "agreement": "agreement",
            "key_risks": [],
            "key_opportunities": [],
            "combined_confidence": 0.0,
            "agent_count": 0,
            "confidence_spread": 0.0,
        }

    confs = [r.confidence for r in results]
    spread = max(confs) - min(confs)
    if spread < 0.20:
        agreement = "agreement"
    elif spread < 0.40:
        agreement = "partial"
    else:
        agreement = "disagreement"

    risks = _dedupe_keep_order((r for res in results for r in res.risks), limit=6)
    opps = _dedupe_keep_order((o for res in results for o in res.opportunities), limit=6)

    bits: list[str] = []
    for r in results:
        if r.summary:
            bits.append(f"[{r.agent}] {r.summary}")
    summary = " ".join(bits)[:1600] if bits else "Agents returned no summaries."

    return {
        "summary": summary,
        "agreement": agreement,
        "key_risks": risks,
        "key_opportunities": opps,
        "combined_confidence": sum(confs) / len(confs),
        "agent_count": len(results),
        "confidence_spread": spread,
    }
