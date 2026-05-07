"""CryptoFlowsService — ETF flows, exchange flows, stablecoin supply.

Same missing-data discipline as the derivatives service.
"""
from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.services.macro_reader import get_macro_latest


_FLOW_KEYS = [
    "btc_etf_flows", "eth_etf_flows",
    "exchange_inflows_btc", "exchange_outflows_btc",
    "exchange_inflows_eth", "exchange_outflows_eth",
    "stablecoin_supply",
]


def _component(latest) -> dict[str, Any]:
    if latest.missing or latest.value is None:
        return {"value": None, "missing": True, "reason": "no provider ingested"}
    return {
        "value": latest.value,
        "as_of": latest.as_of.isoformat() if latest.as_of else None,
        "trend": latest.trend,
        "change": latest.change,
        "missing": False,
    }


async def get_flows_overview(session: AsyncSession) -> dict[str, Any]:
    components: dict[str, Any] = {}
    missing: list[str] = []
    for key in _FLOW_KEYS:
        latest = await get_macro_latest(session, key)
        components[key] = _component(latest)
        if components[key]["missing"]:
            missing.append(key)

    # Flow score: stablecoin supply growth + ETF net inflows + exchange outflows > inflows
    flow_score: float | None = None
    bits: list[float] = []
    if components["stablecoin_supply"].get("value") is not None and components["stablecoin_supply"].get("change") is not None:
        bits.append(0.5 if components["stablecoin_supply"]["change"] > 0 else -0.5)
    if components["btc_etf_flows"].get("value") is not None:
        bits.append(0.5 if components["btc_etf_flows"]["value"] > 0 else -0.5)
    in_btc = components["exchange_inflows_btc"].get("value")
    out_btc = components["exchange_outflows_btc"].get("value")
    if in_btc is not None and out_btc is not None:
        bits.append(0.5 if out_btc > in_btc else -0.5)
    if bits:
        flow_score = round(50.0 + sum(bits) / len(bits) * 50.0, 1)

    return {
        "components": components,
        "flow_score": flow_score,
        "missing_data": missing,
        "explanation": (
            "No flows provider configured — ETF flows, exchange flows and stablecoin "
            "supply are unavailable. Add an ETF data feed and on-chain provider to "
            "populate these fields."
        ) if len(missing) == len(_FLOW_KEYS) else
        f"{len(_FLOW_KEYS) - len(missing)} of {len(_FLOW_KEYS)} flow metrics available.",
    }


async def get_etf_flows(session: AsyncSession) -> dict[str, Any]:
    btc = await get_macro_latest(session, "btc_etf_flows")
    eth = await get_macro_latest(session, "eth_etf_flows")
    return {
        "btc_etf_flows": _component(btc),
        "eth_etf_flows": _component(eth),
    }


async def get_exchange_flows(session: AsyncSession, asset: str) -> dict[str, Any]:
    suffix = "btc" if asset.upper() == "BTC" else "eth"
    inflows = await get_macro_latest(session, f"exchange_inflows_{suffix}")
    outflows = await get_macro_latest(session, f"exchange_outflows_{suffix}")
    net = None
    if inflows.value is not None and outflows.value is not None:
        net = outflows.value - inflows.value
    return {
        "asset": asset.upper(),
        "inflows": _component(inflows),
        "outflows": _component(outflows),
        "net_outflow": net,
    }


async def get_stablecoin_supply(session: AsyncSession) -> dict[str, Any]:
    latest = await get_macro_latest(session, "stablecoin_supply")
    return {"factor_key": "stablecoin_supply", **_component(latest)}
