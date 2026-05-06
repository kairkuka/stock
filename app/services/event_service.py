"""
Market Event Service.

Handles ingestion, storage, and retrieval of market-moving news and events.
Events are structured context for forecasts, explanations, insights, and the
GPT Analyst — no events are synthesised or hallucinated; only stored rows are used.

Event-to-asset mapping
----------------------
When querying events by asset_symbol, the service expands the search to include
events whose factor_key is known to affect that asset.  For example, a Fed rate
event (factor_key='fed_rate') will appear in BTC, GOLD, SP500, and NASDAQ queries.

Public API
----------
create_event(session, data)                  → MarketEvent
list_events(session, *, asset_symbol, factor_key, event_type, sentiment, limit)
                                              → list[MarketEvent]
get_recent_events_for_asset(session, symbol, days, limit)
                                              → list[dict]  (serialised for embedding)
get_recent_events_for_factors(session, factor_keys, days, limit)
                                              → list[dict]
fetch_rss_events()                            → list  (placeholder — always empty)
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.market_event import MarketEvent
from app.schemas.market_event import MarketEventCreate

logger = logging.getLogger(__name__)

# ── event-to-asset reverse mapping ───────────────────────────────────────────
# For each asset, which factor_keys are relevant so we surface macro events.

_ASSET_RELEVANT_FACTORS: dict[str, list[str]] = {
    "BTC":    ["fed_rate", "us10y", "usd_index", "market_sentiment",
               "network_activity", "hash_rate", "btc"],
    "ETH":    ["fed_rate", "us10y", "usd_index", "market_sentiment",
               "network_activity"],
    "GOLD":   ["fed_rate", "us10y", "usd_index", "geopolitical_risk",
               "inflation", "real_yields", "gold"],
    "SP500":  ["fed_rate", "us10y", "earnings_growth", "market_sentiment",
               "gdp_growth", "recession_risk", "sp500"],
    "NASDAQ": ["fed_rate", "us10y", "ai_sentiment", "earnings_growth",
               "market_sentiment", "nasdaq"],
    "BRENT":  ["opec_supply", "global_demand", "geopolitical_risk",
               "usd_index", "brent"],
    "NATGAS": ["opec_supply", "global_demand", "geopolitical_risk"],
    "USDKZT": ["nbrk_rate", "brent", "usd_index", "kz_inflation", "trade_balance"],
    "COPPER": ["global_demand", "gdp_growth", "brent"],
    "KZT":    ["nbrk_rate", "kz_inflation", "trade_balance"],
}

# ── factor-to-asset forward mapping (for documentation / hints) ───────────────

FACTOR_TO_ASSETS: dict[str, list[str]] = {
    "fed_rate":         ["SP500", "NASDAQ", "BTC", "GOLD"],
    "us10y":            ["SP500", "NASDAQ", "GOLD"],
    "usd_index":        ["BTC", "GOLD", "BRENT", "USDKZT"],
    "opec_supply":      ["BRENT", "NATGAS", "USDKZT"],
    "brent":            ["BRENT", "NATGAS", "USDKZT"],
    "geopolitical_risk":["GOLD", "BRENT"],
    "market_sentiment": ["BTC", "SP500", "NASDAQ"],
    "network_activity": ["BTC", "ETH"],
    "earnings_growth":  ["SP500", "NASDAQ"],
    "inflation":        ["GOLD", "BTC"],
    "nbrk_rate":        ["USDKZT", "KZT"],
    "global_demand":    ["BRENT", "COPPER"],
}


def _relevant_factors_for(symbol: str) -> list[str]:
    return _ASSET_RELEVANT_FACTORS.get(symbol.upper(), [])


# ── serialisation helper ──────────────────────────────────────────────────────

def _event_dict(e: MarketEvent) -> dict[str, Any]:
    return {
        "id":           str(e.id),
        "asset_symbol": e.asset_symbol,
        "factor_key":   e.factor_key,
        "event_type":   e.event_type,
        "title":        e.title,
        "summary":      e.summary,
        "source":       e.source,
        "url":          e.url,
        "sentiment":    e.sentiment,
        "impact_score": float(e.impact_score),
        "occurred_at":  e.occurred_at.isoformat(),
    }


# ── ingestion ─────────────────────────────────────────────────────────────────

async def create_event(
    session: AsyncSession,
    data: MarketEventCreate,
) -> MarketEvent:
    row = MarketEvent(
        asset_symbol=data.asset_symbol,
        factor_key=data.factor_key,
        event_type=data.event_type,
        title=data.title,
        summary=data.summary,
        source=data.source,
        url=data.url,
        sentiment=data.sentiment,
        impact_score=data.impact_score,
        occurred_at=data.occurred_at,
    )
    session.add(row)
    await session.commit()
    await session.refresh(row)
    logger.info(
        "[events] created  type=%s  sentiment=%s  impact=%.2f  asset=%s  factor=%s  title=%r",
        row.event_type, row.sentiment, float(row.impact_score),
        row.asset_symbol, row.factor_key, row.title[:60],
    )
    return row


def fetch_rss_events() -> list:
    """
    RSS/news API placeholder.  Wire a real feed here when ready:
      - Reuters RSS: https://feeds.reuters.com/reuters/businessNews
      - Financial Modelling Prep news endpoint
      - Alpha Vantage NEWS_SENTIMENT
    Returns an empty list until implemented; callers must handle this gracefully.
    """
    logger.debug("[events] fetch_rss_events: no external feed configured")
    return []


# ── queries ───────────────────────────────────────────────────────────────────

async def list_events(
    session: AsyncSession,
    *,
    asset_symbol: str | None = None,
    factor_key: str | None = None,
    event_type: str | None = None,
    sentiment: str | None = None,
    limit: int = 50,
) -> list[MarketEvent]:
    stmt = (
        select(MarketEvent)
        .order_by(MarketEvent.occurred_at.desc())
        .limit(limit)
    )
    if asset_symbol:
        relevant = _relevant_factors_for(asset_symbol)
        if relevant:
            stmt = stmt.where(
                or_(
                    MarketEvent.asset_symbol == asset_symbol.upper(),
                    MarketEvent.factor_key.in_(relevant),
                )
            )
        else:
            stmt = stmt.where(MarketEvent.asset_symbol == asset_symbol.upper())
    if factor_key:
        stmt = stmt.where(MarketEvent.factor_key == factor_key.lower())
    if event_type:
        stmt = stmt.where(MarketEvent.event_type == event_type.lower())
    if sentiment:
        stmt = stmt.where(MarketEvent.sentiment == sentiment.lower())
    result = await session.execute(stmt)
    return list(result.scalars().all())


async def get_recent_events_for_asset(
    session: AsyncSession,
    symbol: str,
    days: int = 7,
    limit: int = 10,
) -> list[dict[str, Any]]:
    """
    Return serialised events relevant to an asset within the past `days` days,
    ordered by impact_score desc then occurred_at desc.
    Returns an empty list if no events exist — never raises.
    """
    try:
        cutoff = datetime.now(tz=timezone.utc) - timedelta(days=days)
        relevant = _relevant_factors_for(symbol)
        conditions = [MarketEvent.occurred_at >= cutoff]
        if relevant:
            conditions.append(
                or_(
                    MarketEvent.asset_symbol == symbol.upper(),
                    MarketEvent.factor_key.in_(relevant),
                )
            )
        else:
            conditions.append(MarketEvent.asset_symbol == symbol.upper())

        stmt = (
            select(MarketEvent)
            .where(*conditions)
            .order_by(
                MarketEvent.impact_score.desc(),
                MarketEvent.occurred_at.desc(),
            )
            .limit(limit)
        )
        result = await session.execute(stmt)
        return [_event_dict(e) for e in result.scalars().all()]
    except Exception:
        logger.exception("[events] get_recent_events_for_asset failed silently")
        return []


async def get_recent_events_for_factors(
    session: AsyncSession,
    factor_keys: list[str],
    days: int = 7,
    limit: int = 10,
) -> list[dict[str, Any]]:
    """
    Return serialised events matching any of the given factor_keys within `days` days.
    Returns an empty list if no events exist or factor_keys is empty.
    """
    if not factor_keys:
        return []
    try:
        cutoff = datetime.now(tz=timezone.utc) - timedelta(days=days)
        stmt = (
            select(MarketEvent)
            .where(
                MarketEvent.factor_key.in_([k.lower() for k in factor_keys]),
                MarketEvent.occurred_at >= cutoff,
            )
            .order_by(
                MarketEvent.impact_score.desc(),
                MarketEvent.occurred_at.desc(),
            )
            .limit(limit)
        )
        result = await session.execute(stmt)
        return [_event_dict(e) for e in result.scalars().all()]
    except Exception:
        logger.exception("[events] get_recent_events_for_factors failed silently")
        return []
