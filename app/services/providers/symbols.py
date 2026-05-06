"""Central symbol mapping registry.

All ingestion services must resolve provider-specific tickers from here.
No ticker strings should be hardcoded in service files.

Price symbols → per-provider ticker strings (None = not supported).
Macro symbols → FRED series IDs.
"""
from __future__ import annotations

from typing import TypedDict


class PriceTickerMap(TypedDict, total=False):
    twelve_data:   str | None
    alpha_vantage: str | None
    frankfurter:   str | None


class MacroTickerMap(TypedDict):
    fred: str


# ── Price assets ──────────────────────────────────────────────────────────────

PRICE_SYMBOLS: dict[str, PriceTickerMap] = {
    # ── Commodities ───────────────────────────────────────────────────────────
    # TwelveData: futures symbols (BZ=Brent, NG=NatGas, HG=Copper); XAU/USD as FX pair
    # Alpha Vantage: built-in commodity functions; XAU/USD routed via FX_DAILY
    "BRENT":  {"twelve_data": "BZ",       "alpha_vantage": "BRENT"},
    "GOLD":   {"twelve_data": "XAU/USD",  "alpha_vantage": "XAU/USD"},
    "NATGAS": {"twelve_data": "NG",       "alpha_vantage": "NATURAL_GAS"},
    "COPPER": {"twelve_data": "HG",       "alpha_vantage": "COPPER"},

    # ── Equity indices ────────────────────────────────────────────────────────
    # Alpha Vantage fallback uses ETF proxies (SPY, QQQ) — TIME_SERIES_DAILY
    # does not expose raw index symbols (^GSPC / ^IXIC).
    "SP500":  {"twelve_data": "SPX",      "alpha_vantage": "SPY"},
    "NASDAQ": {"twelve_data": "IXIC",     "alpha_vantage": "QQQ"},

    # ── FX pairs ──────────────────────────────────────────────────────────────
    # Frankfurter (ECB) supports EUR/USD. KZT is not an ECB reference currency
    # so USDKZT has no Frankfurter fallback.
    "EURUSD": {"twelve_data": "EUR/USD",  "alpha_vantage": "EUR/USD",  "frankfurter": "EUR/USD"},
    "USDKZT": {"twelve_data": "USD/KZT"},   # no fallback — skip on TwelveData failure
}

# ── Macro factors ─────────────────────────────────────────────────────────────

MACRO_SYMBOLS: dict[str, MacroTickerMap] = {
    # DFF       — Effective Federal Funds Rate (daily, %)
    "fed_rate":               {"fred": "DFF"},
    # DGS10     — 10-Year Treasury Constant Maturity Rate (daily, %)
    "us10y":                  {"fred": "DGS10"},
    # DFII10    — 10-Year Real Treasury Yield (TIPS, daily, %)
    "real_yields":            {"fred": "DFII10"},
    # T10YIE    — 10-Year Breakeven Inflation Rate (daily, %) — market-implied
    "inflation_expectations": {"fred": "T10YIE"},
    # CPIAUCSL  — CPI All Urban Consumers, seasonally adjusted (monthly index)
    "inflation":              {"fred": "CPIAUCSL"},
    # UNRATE    — US Unemployment Rate (monthly, %)
    "unemployment":           {"fred": "UNRATE"},
    # A191RL1Q225SBEA — Real GDP growth rate, annualised (quarterly, %)
    "gdp_growth":             {"fred": "A191RL1Q225SBEA"},
    # CES0500000003 — Average Hourly Earnings, all private employees (monthly, USD)
    "wage_growth":            {"fred": "CES0500000003"},
}


# ── Helpers ───────────────────────────────────────────────────────────────────

def get_price_ticker(symbol: str, provider: str) -> str | None:
    """Return the provider-specific ticker for a price symbol, or None if unsupported."""
    return PRICE_SYMBOLS.get(symbol, {}).get(provider)  # type: ignore[return-value]


def get_fred_series(factor_key: str) -> str | None:
    """Return the FRED series ID for a macro factor key, or None if unknown."""
    entry = MACRO_SYMBOLS.get(factor_key)
    return entry["fred"] if entry else None
