"""Alpha Vantage REST API provider (fallback for commodities and indices).

Free tier: 25 requests/day — used only as fallback.

Ticker conventions understood by this provider:
  "BRENT"        → function=BRENT  (daily crude oil price, value-only)
  "NATURAL_GAS"  → function=NATURAL_GAS (daily gas price, value-only)
  "COPPER"       → function=COPPER  (monthly copper, value-only)
  "XAU/USD"      → FX_DAILY from_symbol=XAU to_symbol=USD (full OHLC)
  "EUR/USD"      → FX_DAILY from_symbol=EUR to_symbol=USD (full OHLC)
  anything else  → TIME_SERIES_DAILY (e.g. "SPY", "QQQ" — index proxies)
"""
from __future__ import annotations

import logging
from datetime import date, timedelta

import httpx

from app.services.providers.base import OHLCVRow, PriceProvider

logger = logging.getLogger(__name__)

_BASE = "https://www.alphavantage.co/query"
_TIMEOUT = 20.0

# Alpha Vantage commodity function names (value-only endpoint, no OHLC)
_COMMODITY_FUNCTIONS = frozenset({"BRENT", "WTI", "NATURAL_GAS", "COPPER", "ALUMINUM",
                                   "WHEAT", "CORN", "COTTON", "SUGAR", "COFFEE"})


class AlphaVantageProvider(PriceProvider):
    name = "alpha_vantage"

    def __init__(self, api_key: str) -> None:
        self._key = api_key

    async def fetch_ohlcv(self, symbol: str, ticker: str, days: int) -> list[OHLCVRow]:
        if not self._key:
            raise RuntimeError("ALPHA_VANTAGE_API_KEY not configured")

        cutoff = (date.today() - timedelta(days=days)).isoformat()

        if ticker.upper() in _COMMODITY_FUNCTIONS:
            return await self._fetch_commodity(ticker.upper(), cutoff)

        if "/" in ticker:
            parts = ticker.upper().split("/")
            return await self._fetch_fx(parts[0], parts[1], cutoff)

        return await self._fetch_time_series(ticker, cutoff)

    # ── private helpers ───────────────────────────────────────────────────────

    async def _fetch_commodity(self, function: str, cutoff: str) -> list[OHLCVRow]:
        """Alpha Vantage commodity endpoint — returns date+value, no OHLC."""
        params = {"function": function, "interval": "daily", "apikey": self._key}

        async with httpx.AsyncClient(timeout=_TIMEOUT) as client:
            resp = await client.get(_BASE, params=params)
            resp.raise_for_status()
            data = resp.json()

        if "data" not in data:
            _check_av_error(data, function)
            return []

        rows: list[OHLCVRow] = []
        for item in data["data"]:
            try:
                d = item["date"]
                if d < cutoff:
                    continue
                v = item["value"]
                if v in (".", "", None):
                    continue
                fv = float(v)
                rows.append(OHLCVRow(date=d, open=fv, high=fv, low=fv, close=fv, volume=None))
            except (KeyError, ValueError, TypeError) as exc:
                logger.warning("AlphaVantage commodity: malformed row — %s", exc)

        return rows

    async def _fetch_fx(self, from_sym: str, to_sym: str, cutoff: str) -> list[OHLCVRow]:
        """FX_DAILY — returns full OHLC for a currency pair."""
        params = {
            "function":    "FX_DAILY",
            "from_symbol": from_sym,
            "to_symbol":   to_sym,
            "outputsize":  "full",
            "apikey":      self._key,
        }

        async with httpx.AsyncClient(timeout=_TIMEOUT) as client:
            resp = await client.get(_BASE, params=params)
            resp.raise_for_status()
            data = resp.json()

        ts = data.get("Time Series FX (Daily)", {})
        if not ts:
            _check_av_error(data, f"{from_sym}/{to_sym}")
            return []

        rows: list[OHLCVRow] = []
        for d, v in ts.items():
            if d < cutoff:
                continue
            try:
                rows.append(OHLCVRow(
                    date=d,
                    open=float(v["1. open"]),
                    high=float(v["2. high"]),
                    low=float(v["3. low"]),
                    close=float(v["4. close"]),
                    volume=None,
                ))
            except (KeyError, ValueError, TypeError) as exc:
                logger.warning("AlphaVantage FX: malformed row %s — %s", d, exc)

        return rows

    async def _fetch_time_series(self, ticker: str, cutoff: str) -> list[OHLCVRow]:
        """TIME_SERIES_DAILY — for equity index proxies (SPY, QQQ)."""
        params = {
            "function":   "TIME_SERIES_DAILY",
            "symbol":     ticker,
            "outputsize": "full",
            "apikey":     self._key,
        }

        async with httpx.AsyncClient(timeout=_TIMEOUT) as client:
            resp = await client.get(_BASE, params=params)
            resp.raise_for_status()
            data = resp.json()

        ts = data.get("Time Series (Daily)", {})
        if not ts:
            _check_av_error(data, ticker)
            return []

        rows: list[OHLCVRow] = []
        for d, v in ts.items():
            if d < cutoff:
                continue
            try:
                vol_raw = v.get("5. volume", "0")
                rows.append(OHLCVRow(
                    date=d,
                    open=float(v["1. open"]),
                    high=float(v["2. high"]),
                    low=float(v["3. low"]),
                    close=float(v["4. close"]),
                    volume=float(vol_raw) if float(vol_raw) > 0 else None,
                ))
            except (KeyError, ValueError, TypeError) as exc:
                logger.warning("AlphaVantage TIME_SERIES: malformed row %s — %s", d, exc)

        return rows


def _check_av_error(data: dict, label: str) -> None:
    """Raise if the response contains a known Alpha Vantage error."""
    if "Error Message" in data:
        raise RuntimeError(f"AlphaVantage [{label}]: {data['Error Message']}")
    if "Note" in data:
        raise RuntimeError(f"AlphaVantage rate limit [{label}]: {data['Note']}")
    if "Information" in data:
        raise RuntimeError(f"AlphaVantage [{label}]: {data['Information']}")
