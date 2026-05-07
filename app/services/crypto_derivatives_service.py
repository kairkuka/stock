"""CryptoDerivativesService — funding, OI, liquidations, leverage risk.

Reads whatever is in macro_factors for the derivatives keys. If no data has
been ingested (no provider configured), returns null with a clear missing_data
reason instead of fabricating values.
"""
from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.services.macro_reader import get_macro_latest


_DERIVATIVE_KEYS = [
    "btc_funding_rate", "eth_funding_rate",
    "btc_open_interest", "eth_open_interest",
    "liquidations", "long_short_ratio",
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


async def get_derivatives_overview(session: AsyncSession) -> dict[str, Any]:
    components: dict[str, Any] = {}
    missing: list[str] = []
    for key in _DERIVATIVE_KEYS:
        latest = await get_macro_latest(session, key)
        components[key] = _component(latest)
        if components[key]["missing"]:
            missing.append(key)

    # Leverage risk score: high funding + rising OI => higher risk
    risk_score: float | None = None
    funding = components["btc_funding_rate"].get("value")
    oi = components["btc_open_interest"]
    if funding is not None and oi.get("value") is not None:
        f_norm = max(0.0, min(1.0, abs(funding) / 0.05))      # 5bp / day = max
        oi_change = oi.get("change") or 0.0
        oi_norm = max(0.0, min(1.0, max(0.0, oi_change) / 5.0))
        risk_score = round((0.6 * f_norm + 0.4 * oi_norm) * 100.0, 1)

    return {
        "components": components,
        "leverage_risk_score": risk_score,
        "missing_data": missing,
        "explanation": (
            "No derivatives provider configured — funding, open interest, "
            "liquidations and long/short data are unavailable. Add an exchange "
            "API integration to populate these fields."
        ) if len(missing) == len(_DERIVATIVE_KEYS) else
        f"{len(_DERIVATIVE_KEYS) - len(missing)} of {len(_DERIVATIVE_KEYS)} derivatives metrics available; remainder missing.",
    }


async def get_funding_rates(session: AsyncSession, asset: str) -> dict[str, Any]:
    key = "btc_funding_rate" if asset.upper() == "BTC" else "eth_funding_rate"
    latest = await get_macro_latest(session, key)
    return {"asset": asset.upper(), "factor_key": key, **_component(latest)}


async def get_open_interest(session: AsyncSession, asset: str) -> dict[str, Any]:
    key = "btc_open_interest" if asset.upper() == "BTC" else "eth_open_interest"
    latest = await get_macro_latest(session, key)
    return {"asset": asset.upper(), "factor_key": key, **_component(latest)}


async def get_liquidations(session: AsyncSession) -> dict[str, Any]:
    latest = await get_macro_latest(session, "liquidations")
    return {"factor_key": "liquidations", **_component(latest)}
