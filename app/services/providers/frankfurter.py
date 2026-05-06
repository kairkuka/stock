"""Frankfurter.app — free ECB-based FX rates, no API key required.

Data source: European Central Bank reference rates.
Coverage: EUR, USD, GBP, JPY, CHF, AUD, CAD, SEK, NOK, DKK, NZD, HKD, SGD,
          ILS, MXN, CNY, INR, BRL, ZAR, HUF, CZK, PLN, RON, HRK, and others.
NOT supported: KZT (Kazakhstani Tenge) — not published by ECB.

Ticker format expected: "EUR/USD", "GBP/USD", etc.
Returns one rate per trading day (ECB publishes rates Mon–Fri).
Volume is always None (ECB reference rates have no volume).
"""
from __future__ import annotations

import logging
from datetime import date, timedelta

import httpx

from app.services.providers.base import OHLCVRow, PriceProvider

logger = logging.getLogger(__name__)

_BASE = "https://api.frankfurter.app"
_TIMEOUT = 10.0

# ECB publishes a limited set of currencies. KZT is not among them.
_UNSUPPORTED = frozenset({"KZT", "KZT=X"})


class FrankfurterProvider(PriceProvider):
    name = "frankfurter"

    async def fetch_ohlcv(self, symbol: str, ticker: str, days: int) -> list[OHLCVRow]:
        """Fetch FX rates from Frankfurter.app.

        ticker must be in "FROM/TO" format, e.g. "EUR/USD".
        Raises RuntimeError for unsupported currencies.
        """
        if "/" not in ticker:
            raise RuntimeError(f"Frankfurter: ticker must be 'FROM/TO', got {ticker!r}")

        from_sym, to_sym = ticker.upper().split("/", 1)

        if from_sym in _UNSUPPORTED or to_sym in _UNSUPPORTED:
            raise RuntimeError(
                f"Frankfurter: {ticker} not supported (ECB does not publish {from_sym or to_sym} rates)"
            )

        end_dt = date.today()
        start_dt = end_dt - timedelta(days=days + 5)

        url = f"{_BASE}/{start_dt.isoformat()}..{end_dt.isoformat()}"
        params: dict[str, str] = {"from": from_sym, "to": to_sym}

        async with httpx.AsyncClient(timeout=_TIMEOUT) as client:
            resp = await client.get(url, params=params)
            if resp.status_code == 404:
                raise RuntimeError(f"Frankfurter: no data for {ticker} (404)")
            resp.raise_for_status()
            data = resp.json()

        rates: dict[str, dict[str, float]] = data.get("rates", {})
        if not rates:
            return []

        rows: list[OHLCVRow] = []
        for day, day_rates in sorted(rates.items()):
            rate = day_rates.get(to_sym)
            if rate is None:
                continue
            try:
                fv = float(rate)
                rows.append(OHLCVRow(date=day, open=fv, high=fv, low=fv, close=fv, volume=None))
            except (ValueError, TypeError) as exc:
                logger.warning("Frankfurter: malformed rate on %s — %s", day, exc)

        return rows
