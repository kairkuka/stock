"""FRED (Federal Reserve Economic Data) provider for macro time series.

Free API key: https://fred.stlouisfed.org/docs/api/api_key.html

Series used:
  us10y     → DGS10   — 10-Year Treasury Constant Maturity Rate (daily, %)
  fed_rate  → DFF     — Effective Federal Funds Rate (daily, %)
  inflation → T10YIE  — 10-Year Breakeven Inflation Rate (daily, %)
                         This gives market-implied inflation expectations as a %,
                         consistent with the scale of the former mock CPI data.
"""
from __future__ import annotations

import logging
from datetime import date, timedelta

import httpx

from app.services.providers.base import MacroProvider, MacroRow

logger = logging.getLogger(__name__)

_BASE = "https://api.stlouisfed.org/fred/series/observations"
_TIMEOUT = 15.0

# Internal factor key → FRED series ID
FRED_SERIES: dict[str, str] = {
    "us10y":    "DGS10",
    "fed_rate": "DFF",
    "inflation": "T10YIE",
}


class FREDProvider(MacroProvider):
    name = "fred"

    def __init__(self, api_key: str) -> None:
        self._key = api_key

    async def fetch_series(self, factor_key: str, series_id: str, days: int) -> list[MacroRow]:
        """Fetch a FRED series. Missing values (represented as '.') are skipped."""
        if not self._key:
            raise RuntimeError("FRED_API_KEY not configured")

        start_dt = date.today() - timedelta(days=days + 5)

        params: dict[str, str] = {
            "series_id":          series_id,
            "observation_start":  start_dt.isoformat(),
            "observation_end":    date.today().isoformat(),
            "api_key":            self._key,
            "file_type":          "json",
            "sort_order":         "asc",
            "limit":              "10000",
        }

        async with httpx.AsyncClient(timeout=_TIMEOUT) as client:
            resp = await client.get(_BASE, params=params)
            resp.raise_for_status()
            data = resp.json()

        if "error_message" in data:
            raise RuntimeError(f"FRED [{series_id}]: {data['error_message']}")

        rows: list[MacroRow] = []
        for obs in data.get("observations", []):
            try:
                val = obs["value"]
                if val in (".", "", None):
                    continue
                rows.append(MacroRow(date=obs["date"], value=float(val)))
            except (KeyError, ValueError, TypeError) as exc:
                logger.warning("FRED [%s]: malformed observation — %s", series_id, exc)

        logger.debug("FRED: %s (%s) → %d rows", factor_key, series_id, len(rows))
        return rows
