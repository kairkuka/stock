"""Abstract base classes for market data providers."""
from __future__ import annotations

from abc import ABC, abstractmethod
from typing import TypedDict


class OHLCVRow(TypedDict):
    date: str        # YYYY-MM-DD
    open: float
    high: float
    low: float
    close: float
    volume: float | None


class MacroRow(TypedDict):
    date: str        # YYYY-MM-DD
    value: float


class PriceProvider(ABC):
    """Fetches OHLCV rows for a given asset over a requested day window.

    Raises on hard errors (network failure, auth error, unexpected format).
    Returns an empty list when the provider has no data for the symbol/period
    (e.g. weekend-only gap, unlisted ticker on that exchange).
    """

    name: str

    @abstractmethod
    async def fetch_ohlcv(self, symbol: str, ticker: str, days: int) -> list[OHLCVRow]:
        ...


class MacroProvider(ABC):
    """Fetches a macro time series."""

    name: str

    @abstractmethod
    async def fetch_series(self, factor_key: str, series_id: str, days: int) -> list[MacroRow]:
        ...
