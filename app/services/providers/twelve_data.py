"""TwelveData REST API provider.

Free tier: 800 API credits/day, 8 requests/minute.
Supports commodities, equity indices, FX pairs, and crypto.

Ticker conventions used by this codebase:
  Commodities  BZ (Brent), XAU/USD (Gold), NG (NatGas), HG (Copper)
  Indices      SPX (S&P 500), IXIC (NASDAQ Composite)
  FX           EUR/USD, USD/KZT
"""
from __future__ import annotations

import logging
from datetime import date, timedelta

import httpx

from app.services.providers.base import OHLCVRow, PriceProvider

logger = logging.getLogger(__name__)

_BASE = "https://api.twelvedata.com"
_TIMEOUT = 15.0


class TwelveDataProvider(PriceProvider):
    name = "twelve_data"

    def __init__(self, api_key: str) -> None:
        self._key = api_key

    async def fetch_ohlcv(self, symbol: str, ticker: str, days: int) -> list[OHLCVRow]:
        if not self._key:
            raise RuntimeError("TWELVE_DATA_API_KEY not configured")

        end_dt = date.today()
        start_dt = end_dt - timedelta(days=days + 5)  # small buffer for weekends

        params: dict[str, str] = {
            "symbol":     ticker,
            "interval":   "1day",
            "start_date": start_dt.isoformat(),
            "end_date":   end_dt.isoformat(),
            "outputsize": str(days + 5),
            "apikey":     self._key,
        }

        async with httpx.AsyncClient(timeout=_TIMEOUT) as client:
            resp = await client.get(f"{_BASE}/time_series", params=params)
            resp.raise_for_status()
            data = resp.json()

        if data.get("status") == "error":
            msg = data.get("message", "unknown error")
            raise RuntimeError(f"TwelveData [{ticker}]: {msg}")

        rows: list[OHLCVRow] = []
        for v in data.get("values", []):
            try:
                vol_raw = v.get("volume")
                rows.append(OHLCVRow(
                    date=v["datetime"][:10],
                    open=float(v["open"]),
                    high=float(v["high"]),
                    low=float(v["low"]),
                    close=float(v["close"]),
                    volume=float(vol_raw) if vol_raw and float(vol_raw) > 0 else None,
                ))
            except (KeyError, ValueError, TypeError) as exc:
                logger.warning("TwelveData: malformed row for %s — %s", ticker, exc)

        logger.debug("TwelveData: %s (%s) → %d rows", symbol, ticker, len(rows))
        return rows
