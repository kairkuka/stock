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
    # ── Rates ────────────────────────────────────────────────────────────
    "fed_rate":                  {"fred": "DFF"},                # Effective Fed Funds Rate
    "us10y":                     {"fred": "DGS10"},              # 10Y Treasury yield
    "real_yields":               {"fred": "DFII10"},             # 10Y TIPS yield
    "yield_curve":               {"fred": "T10Y2Y"},             # 10Y-2Y spread

    # ── Inflation (T10YIE = breakeven; CPI* = headline/core; PCE* = Fed target) ─
    "inflation_expectations":    {"fred": "T10YIE"},
    "inflation":                 {"fred": "CPIAUCSL"},           # CPI all items
    "cpi":                       {"fred": "CPIAUCSL"},
    "core_cpi":                  {"fred": "CPILFESL"},
    "pce":                       {"fred": "PCEPI"},
    "core_pce":                  {"fred": "PCEPILFE"},

    # ── Liquidity ────────────────────────────────────────────────────────
    "m2":                        {"fred": "M2SL"},               # M2 money supply
    "fed_balance_sheet":         {"fred": "WALCL"},              # Fed total assets
    "reverse_repo":              {"fred": "RRPONTSYD"},          # Overnight RRP
    "bank_reserves":             {"fred": "WRESBAL"},            # Reserve balances

    # ── FX ───────────────────────────────────────────────────────────────
    "dxy":                       {"fred": "DTWEXBGS"},           # Broad trade-weighted USD
    "usdjpy":                    {"fred": "DEXJPUS"},
    "usdcny":                    {"fred": "DEXCHUS"},

    # ── Risk appetite ────────────────────────────────────────────────────
    "vix":                       {"fred": "VIXCLS"},
    "high_yield_spreads":        {"fred": "BAMLH0A0HYM2"},
    "financial_conditions_index":{"fred": "NFCI"},

    # ── Growth ───────────────────────────────────────────────────────────
    "gdp_growth":                {"fred": "A191RL1Q225SBEA"},
    "retail_sales":              {"fred": "RSAFS"},
    "consumer_sentiment":        {"fred": "UMCSENT"},
    # PMI is published by ISM (not FRED) — left out of FRED ingest

    # ── Labor ────────────────────────────────────────────────────────────
    "unemployment":              {"fred": "UNRATE"},
    "wage_growth":               {"fred": "CES0500000003"},
    "nonfarm_payrolls":          {"fred": "PAYEMS"},
    "labor_force_participation": {"fred": "CIVPART"},
}


# ── Helpers ───────────────────────────────────────────────────────────────────

def get_price_ticker(symbol: str, provider: str) -> str | None:
    """Return the provider-specific ticker for a price symbol, or None if unsupported."""
    return PRICE_SYMBOLS.get(symbol, {}).get(provider)  # type: ignore[return-value]


def get_fred_series(factor_key: str) -> str | None:
    """Return the FRED series ID for a macro factor key, or None if unknown."""
    entry = MACRO_SYMBOLS.get(factor_key)
    return entry["fred"] if entry else None
