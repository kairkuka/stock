from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import get_db
from app.limiter import limiter
from app.schemas.agents import (
    AgentAnalyzeRequest,
    AgentAnalyzeResponse,
    AgentResponseOut,
    ConsensusOut,
)
from app.services.agents import ALL_AGENTS, run_agents
from app.services.agents.orchestrator import gather_context

router = APIRouter(prefix="/agents", tags=["agents"])


@router.post("/analyze", response_model=AgentAnalyzeResponse)
@limiter.limit(settings.RATE_LIMIT_ANALYST)
async def analyze(
    request: Request,
    body: AgentAnalyzeRequest,
    session: Annotated[AsyncSession, Depends(get_db)],
):
    # Build the shared context once. 404 the asset if it was specified but missing.
    if body.asset_symbol:
        from sqlalchemy import select  # noqa: PLC0415
        from app.models.asset import Asset  # noqa: PLC0415
        result = await session.execute(select(Asset).where(Asset.symbol == body.asset_symbol))
        if result.scalar_one_or_none() is None:
            raise HTTPException(status_code=404, detail=f"Asset '{body.asset_symbol}' not found.")

    context = await gather_context(
        session,
        question=body.question,
        asset_symbol=body.asset_symbol,
        portfolio_id=body.portfolio_id,
        region_key=body.region_key,
    )

    # Optional explicit agent subset.
    selected_agents = None
    if body.agents:
        unknown = [a for a in body.agents if a not in ALL_AGENTS]
        if unknown:
            raise HTTPException(
                status_code=400,
                detail=f"Unknown agents: {', '.join(unknown)}. Known: {', '.join(ALL_AGENTS)}",
            )
        selected_agents = [ALL_AGENTS[a] for a in body.agents]

    result = await run_agents(body.question, context, agents=selected_agents)

    return AgentAnalyzeResponse(
        question=body.question,
        consensus=ConsensusOut(**result["consensus"]),
        agents=[AgentResponseOut(**r.__dict__) for r in result["agents"]],
        context_summary={
            "asset_symbol": context.get("asset_symbol"),
            "asset_type": context.get("asset_type"),
            "region_key": context.get("region_key"),
            "has_forecast": context.get("forecast") is not None,
            "macro_factor_count": len(context.get("macro_overview", [])),
            "recent_event_count": len(context.get("recent_events", [])),
            "has_portfolio": context.get("portfolio_analysis") is not None,
        },
    )


@router.get("")
async def list_agents() -> dict:
    """Introspection: return the registered agents and their roles."""
    return {
        "agents": [
            {
                "name": a.name,
                "timeout_seconds": a.timeout_seconds,
                "system_prompt_preview": a.system_prompt.split("\n")[0],
            }
            for a in ALL_AGENTS.values()
        ]
    }
