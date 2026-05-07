"""Seed initial factor-relation definitions. Idempotent (upsert on conflict do nothing)."""

import asyncio
import logging
from decimal import Decimal

from sqlalchemy.dialects.postgresql import insert

from app.database import AsyncSessionLocal
from app.models.factor_relation import FactorRelation

logger = logging.getLogger(__name__)

FACTOR_RELATIONS = [
    # ── BTC (macro-dominant; halving included but not dominant) ─────────────
    dict(asset_symbol="BTC", factor_key="liquidity_score",     relationship_type="positive", weight=Decimal("0.18")),
    dict(asset_symbol="BTC", factor_key="dxy",                 relationship_type="negative", weight=Decimal("0.14")),
    dict(asset_symbol="BTC", factor_key="real_yields",         relationship_type="negative", weight=Decimal("0.12")),
    dict(asset_symbol="BTC", factor_key="us10y",               relationship_type="negative", weight=Decimal("0.10")),
    dict(asset_symbol="BTC", factor_key="fed_rate",            relationship_type="negative", weight=Decimal("0.08")),
    dict(asset_symbol="BTC", factor_key="vix",                 relationship_type="negative", weight=Decimal("0.08")),
    dict(asset_symbol="BTC", factor_key="nasdaq",              relationship_type="positive", weight=Decimal("0.08")),
    dict(asset_symbol="BTC", factor_key="stablecoin_supply",   relationship_type="positive", weight=Decimal("0.07")),
    dict(asset_symbol="BTC", factor_key="btc_etf_flows",       relationship_type="positive", weight=Decimal("0.07")),
    dict(asset_symbol="BTC", factor_key="btc_funding_rate",    relationship_type="mixed",    weight=Decimal("0.04")),
    dict(asset_symbol="BTC", factor_key="btc_open_interest",   relationship_type="mixed",    weight=Decimal("0.03")),
    dict(asset_symbol="BTC", factor_key="halving_cycle_phase", relationship_type="positive", weight=Decimal("0.01")),
    # ── ETH (BTC-following + macro layer) ──────────────────────────────────
    dict(asset_symbol="ETH", factor_key="btc",                 relationship_type="positive", weight=Decimal("0.16")),
    dict(asset_symbol="ETH", factor_key="liquidity_score",     relationship_type="positive", weight=Decimal("0.14")),
    dict(asset_symbol="ETH", factor_key="dxy",                 relationship_type="negative", weight=Decimal("0.12")),
    dict(asset_symbol="ETH", factor_key="real_yields",         relationship_type="negative", weight=Decimal("0.10")),
    dict(asset_symbol="ETH", factor_key="nasdaq",              relationship_type="positive", weight=Decimal("0.10")),
    dict(asset_symbol="ETH", factor_key="eth_btc_ratio",       relationship_type="positive", weight=Decimal("0.08")),
    dict(asset_symbol="ETH", factor_key="stablecoin_supply",   relationship_type="positive", weight=Decimal("0.08")),
    dict(asset_symbol="ETH", factor_key="eth_etf_flows",       relationship_type="positive", weight=Decimal("0.07")),
    dict(asset_symbol="ETH", factor_key="eth_funding_rate",    relationship_type="mixed",    weight=Decimal("0.05")),
    dict(asset_symbol="ETH", factor_key="eth_open_interest",   relationship_type="mixed",    weight=Decimal("0.04")),
    dict(asset_symbol="ETH", factor_key="network_activity",    relationship_type="positive", weight=Decimal("0.04")),
    dict(asset_symbol="ETH", factor_key="halving_cycle_phase", relationship_type="mixed",    weight=Decimal("0.02")),
    # ── BRENT ──────────────────────────────────────────────────────────────
    dict(asset_symbol="BRENT",  factor_key="global_demand",    relationship_type="positive", weight=Decimal("0.30")),
    dict(asset_symbol="BRENT",  factor_key="opec_supply",      relationship_type="negative", weight=Decimal("0.25")),
    dict(asset_symbol="BRENT",  factor_key="usd_index",        relationship_type="negative", weight=Decimal("0.20")),
    dict(asset_symbol="BRENT",  factor_key="inventories",      relationship_type="negative", weight=Decimal("0.15")),
    dict(asset_symbol="BRENT",  factor_key="geopolitical_risk",relationship_type="positive", weight=Decimal("0.10")),
    # ── GOLD ───────────────────────────────────────────────────────────────
    dict(asset_symbol="GOLD",   factor_key="real_yields",      relationship_type="negative", weight=Decimal("0.35")),
    dict(asset_symbol="GOLD",   factor_key="usd_index",        relationship_type="negative", weight=Decimal("0.25")),
    dict(asset_symbol="GOLD",   factor_key="inflation",        relationship_type="positive", weight=Decimal("0.20")),
    dict(asset_symbol="GOLD",   factor_key="geopolitical_risk",relationship_type="positive", weight=Decimal("0.15")),
    dict(asset_symbol="GOLD",   factor_key="fed_rate",         relationship_type="negative", weight=Decimal("0.05")),
    # ── SP500 ──────────────────────────────────────────────────────────────
    dict(asset_symbol="SP500",  factor_key="fed_rate",         relationship_type="negative", weight=Decimal("0.30")),
    dict(asset_symbol="SP500",  factor_key="us10y",            relationship_type="negative", weight=Decimal("0.25")),
    dict(asset_symbol="SP500",  factor_key="earnings_growth",  relationship_type="positive", weight=Decimal("0.20")),
    dict(asset_symbol="SP500",  factor_key="inflation",        relationship_type="negative", weight=Decimal("0.15")),
    dict(asset_symbol="SP500",  factor_key="market_sentiment", relationship_type="positive", weight=Decimal("0.10")),
    # ── NASDAQ ─────────────────────────────────────────────────────────────
    dict(asset_symbol="NASDAQ", factor_key="fed_rate",         relationship_type="negative", weight=Decimal("0.35")),
    dict(asset_symbol="NASDAQ", factor_key="us10y",            relationship_type="negative", weight=Decimal("0.30")),
    dict(asset_symbol="NASDAQ", factor_key="earnings_growth",  relationship_type="positive", weight=Decimal("0.15")),
    dict(asset_symbol="NASDAQ", factor_key="ai_sentiment",     relationship_type="positive", weight=Decimal("0.10")),
    dict(asset_symbol="NASDAQ", factor_key="market_sentiment", relationship_type="positive", weight=Decimal("0.10")),
    # ── USDKZT ─────────────────────────────────────────────────────────────
    dict(asset_symbol="USDKZT", factor_key="brent",            relationship_type="negative", weight=Decimal("0.35")),
    dict(asset_symbol="USDKZT", factor_key="usd_index",        relationship_type="positive", weight=Decimal("0.25")),
    dict(asset_symbol="USDKZT", factor_key="kz_inflation",     relationship_type="positive", weight=Decimal("0.15")),
    dict(asset_symbol="USDKZT", factor_key="nbrk_rate",        relationship_type="negative", weight=Decimal("0.15")),
    dict(asset_symbol="USDKZT", factor_key="trade_balance",    relationship_type="negative", weight=Decimal("0.10")),
    # ── EURUSD ─────────────────────────────────────────────────────────────
    dict(asset_symbol="EURUSD", factor_key="fed_rate",         relationship_type="negative", weight=Decimal("0.30")),
    dict(asset_symbol="EURUSD", factor_key="ecb_rate",         relationship_type="positive", weight=Decimal("0.30")),
    dict(asset_symbol="EURUSD", factor_key="us_inflation",     relationship_type="negative", weight=Decimal("0.15")),
    dict(asset_symbol="EURUSD", factor_key="eu_growth",        relationship_type="positive", weight=Decimal("0.15")),
    dict(asset_symbol="EURUSD", factor_key="usd_index",        relationship_type="negative", weight=Decimal("0.10")),
    # ── US10Y ──────────────────────────────────────────────────────────────
    dict(asset_symbol="US10Y",  factor_key="inflation_expectations", relationship_type="positive", weight=Decimal("0.35")),
    dict(asset_symbol="US10Y",  factor_key="fed_rate",         relationship_type="positive", weight=Decimal("0.30")),
    dict(asset_symbol="US10Y",  factor_key="treasury_supply",  relationship_type="positive", weight=Decimal("0.20")),
    dict(asset_symbol="US10Y",  factor_key="recession_risk",   relationship_type="negative", weight=Decimal("0.15")),
    # ── FED_RATE ───────────────────────────────────────────────────────────
    dict(asset_symbol="FED_RATE", factor_key="inflation",      relationship_type="positive", weight=Decimal("0.40")),
    dict(asset_symbol="FED_RATE", factor_key="unemployment",   relationship_type="negative", weight=Decimal("0.25")),
    dict(asset_symbol="FED_RATE", factor_key="wage_growth",    relationship_type="positive", weight=Decimal("0.20")),
    dict(asset_symbol="FED_RATE", factor_key="gdp_growth",     relationship_type="positive", weight=Decimal("0.15")),
]


async def seed_factor_relations() -> None:
    async with AsyncSessionLocal() as session:
        stmt = insert(FactorRelation).values(FACTOR_RELATIONS)
        stmt = stmt.on_conflict_do_update(
            index_elements=["asset_symbol", "factor_key", "region_key"],
            set_={
                "relationship_type": stmt.excluded.relationship_type,
                "weight": stmt.excluded.weight,
            },
        )
        result = await session.execute(stmt)
        await session.commit()
        logger.info("Seeded %d factor relations (%d upserted)", len(FACTOR_RELATIONS), result.rowcount)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    asyncio.run(seed_factor_relations())
