"""
Idempotent seed for the factors table.

Uses INSERT ... ON CONFLICT DO UPDATE so re-runs are safe and will refresh
descriptions/metadata without creating duplicates.
"""

import logging

from sqlalchemy import text

from app.database import AsyncSessionLocal

logger = logging.getLogger(__name__)

# fmt: off
_FACTORS = [
    # ── rates ──────────────────────────────────────────────────────────────
    dict(
        factor_key  = "fed_rate",
        name        = "Federal Funds Rate",
        category    = "rates",
        description = (
            "The target interest rate set by the US Federal Reserve at which commercial "
            "banks lend reserves to each other overnight. Higher rates increase borrowing "
            "costs across the economy, typically reducing risk-asset valuations."
        ),
        unit        = "%",
        source      = "Federal Reserve / FRED",
    ),
    dict(
        factor_key  = "us10y",
        name        = "US 10-Year Treasury Yield",
        category    = "rates",
        description = (
            "The annualised yield on 10-year US government bonds, widely used as the "
            "risk-free benchmark. Rising yields increase the discount rate applied to "
            "future cash flows, pressuring equities and long-duration assets."
        ),
        unit        = "%",
        source      = "US Treasury / FRED",
    ),
    dict(
        factor_key  = "ecb_rate",
        name        = "ECB Deposit Facility Rate",
        category    = "rates",
        description = (
            "The European Central Bank's key deposit rate, which sets the floor for "
            "short-term euro-area interest rates. Rate changes affect the EUR/USD "
            "carry differential and Eurozone growth expectations."
        ),
        unit        = "%",
        source      = "European Central Bank",
    ),
    dict(
        factor_key  = "nbrk_rate",
        name        = "NBRK Base Rate",
        category    = "rates",
        description = (
            "The National Bank of the Republic of Kazakhstan's policy rate. Influences "
            "domestic borrowing costs, capital flows, and the tenge exchange rate."
        ),
        unit        = "%",
        source      = "National Bank of Kazakhstan",
    ),
    dict(
        factor_key  = "real_yields",
        name        = "US Real Yields (10-Year TIPS)",
        category    = "rates",
        description = (
            "The inflation-adjusted yield on 10-year US Treasury Inflation-Protected "
            "Securities (TIPS). Rising real yields increase the opportunity cost of "
            "holding non-yielding assets such as gold and Bitcoin."
        ),
        unit        = "%",
        source      = "US Treasury / FRED",
    ),
    dict(
        factor_key  = "inflation_expectations",
        name        = "Breakeven Inflation Rate (10-Year)",
        category    = "rates",
        description = (
            "Market-implied 10-year inflation expectations derived from the spread "
            "between nominal and TIPS yields. Drives nominal Treasury yields and "
            "central-bank policy outlook."
        ),
        unit        = "%",
        source      = "Federal Reserve / FRED",
    ),
    dict(
        factor_key  = "treasury_supply",
        name        = "US Treasury Bond Issuance",
        category    = "liquidity",
        description = (
            "The volume of new US government debt issued to the market. High supply "
            "can push yields higher and absorb global liquidity, creating headwinds "
            "for other asset classes."
        ),
        unit        = "USD bn",
        source      = "US Treasury",
    ),
    # ── inflation ──────────────────────────────────────────────────────────
    dict(
        factor_key  = "inflation",
        name        = "US CPI (Year-over-Year)",
        category    = "inflation",
        description = (
            "US Consumer Price Index change versus the same month last year. "
            "High inflation erodes real returns and prompts tighter monetary policy, "
            "pressuring risk assets; moderate inflation can be supportive for "
            "commodities and inflation hedges like gold."
        ),
        unit        = "%",
        source      = "US Bureau of Labor Statistics",
    ),
    dict(
        factor_key  = "us_inflation",
        name        = "US CPI (Month-over-Month)",
        category    = "inflation",
        description = (
            "Monthly change in the US Consumer Price Index. A higher reading "
            "reinforces expectations of further Fed tightening, strengthening the "
            "dollar and weighing on rate-sensitive assets."
        ),
        unit        = "%",
        source      = "US Bureau of Labor Statistics",
    ),
    dict(
        factor_key  = "kz_inflation",
        name        = "Kazakhstan CPI (Year-over-Year)",
        category    = "inflation",
        description = (
            "Annual consumer price inflation in Kazakhstan. Persistent above-target "
            "inflation keeps the NBRK rate elevated, affecting the tenge's real "
            "interest-rate differential and capital flows."
        ),
        unit        = "%",
        source      = "Bureau of National Statistics of Kazakhstan",
    ),
    # ── fx ────────────────────────────────────────────────────────────────
    dict(
        factor_key  = "usd_index",
        name        = "US Dollar Index (DXY)",
        category    = "fx",
        description = (
            "A trade-weighted index measuring the US dollar against a basket of six "
            "major currencies (EUR, JPY, GBP, CAD, SEK, CHF). A stronger dollar "
            "raises the real cost of dollar-denominated commodities and reduces "
            "liquidity for global risk assets."
        ),
        unit        = "index",
        source      = "ICE / Bloomberg",
    ),
    dict(
        factor_key  = "trade_balance",
        name        = "Kazakhstan Trade Balance",
        category    = "fx",
        description = (
            "The difference between Kazakhstan's goods exports and imports. A surplus "
            "supports the tenge by generating foreign-currency inflows; a deficit "
            "places depreciation pressure on USDKZT."
        ),
        unit        = "USD bn",
        source      = "National Bank of Kazakhstan",
    ),
    # ── commodities ───────────────────────────────────────────────────────
    dict(
        factor_key  = "brent",
        name        = "Brent Crude Oil Price",
        category    = "commodities",
        description = (
            "Spot price of Brent crude, the global oil benchmark. As Kazakhstan's "
            "primary export, higher oil prices support the tenge and government "
            "revenues; oil also influences global inflation and production costs."
        ),
        unit        = "USD/bbl",
        source      = "ICE",
    ),
    dict(
        factor_key  = "global_demand",
        name        = "Global Economic Demand Index",
        category    = "commodities",
        description = (
            "A composite measure of worldwide demand for goods and commodities, "
            "proxied by industrial output and trade volumes. Strong demand drives "
            "commodity prices and emerging-market exports."
        ),
        unit        = "index",
        source      = "IMF / World Bank",
    ),
    dict(
        factor_key  = "opec_supply",
        name        = "OPEC+ Production Level",
        category    = "commodities",
        description = (
            "Aggregate crude oil production by OPEC+ member countries. Production "
            "cuts tighten supply and support prices; increases add supply and "
            "weigh on oil prices."
        ),
        unit        = "mb/d",
        source      = "OPEC Secretariat",
    ),
    dict(
        factor_key  = "inventories",
        name        = "US Crude Oil Inventories",
        category    = "commodities",
        description = (
            "Weekly US commercial crude oil stocks reported by the EIA. Rising "
            "inventories signal weak demand or excess supply, typically bearish "
            "for oil prices; draws signal tightness and support prices."
        ),
        unit        = "mn bbl",
        source      = "US Energy Information Administration",
    ),
    # ── sentiment ─────────────────────────────────────────────────────────
    dict(
        factor_key  = "market_sentiment",
        name        = "Overall Market Sentiment",
        category    = "sentiment",
        description = (
            "A composite risk-appetite indicator derived from equity volatility "
            "(VIX), credit spreads, and fund-flow data. Positive sentiment (risk-on) "
            "supports equities and crypto; negative sentiment (risk-off) drives "
            "flows into safe-haven assets."
        ),
        unit        = "index",
        source      = "Composite / internal",
    ),
    dict(
        factor_key  = "ai_sentiment",
        name        = "AI & Technology Sector Sentiment",
        category    = "sentiment",
        description = (
            "Directional sentiment specifically toward AI and large-cap technology "
            "companies, derived from analyst ratings, earnings revisions, and "
            "options skew. A key driver for NASDAQ given its tech concentration."
        ),
        unit        = "index",
        source      = "Composite / internal",
    ),
    dict(
        factor_key  = "geopolitical_risk",
        name        = "Geopolitical Risk Index",
        category    = "risk",
        description = (
            "A quantitative measure of geopolitical tensions, conflicts, and "
            "supply-disruption events based on news flow analysis. Elevated risk "
            "supports gold and oil while pressuring growth-sensitive assets."
        ),
        unit        = "index",
        source      = "Caldara & Iacoviello GPR Index",
    ),
    dict(
        factor_key  = "recession_risk",
        name        = "US Recession Probability",
        category    = "risk",
        description = (
            "Model-implied probability of a US recession within the next 12 months, "
            "derived from yield-curve inversion, credit spreads, and leading "
            "indicators. Higher probability is bearish for equities and risk assets."
        ),
        unit        = "%",
        source      = "Federal Reserve / New York Fed",
    ),
    # ── growth ────────────────────────────────────────────────────────────
    dict(
        factor_key  = "gdp_growth",
        name        = "US GDP Growth Rate",
        category    = "growth",
        description = (
            "Quarter-over-quarter annualised growth rate of US Gross Domestic "
            "Product. Strong growth supports corporate earnings, risk appetite, "
            "and equity valuations; weak growth raises recession concerns."
        ),
        unit        = "%",
        source      = "US Bureau of Economic Analysis",
    ),
    dict(
        factor_key  = "eu_growth",
        name        = "Eurozone GDP Growth Rate",
        category    = "growth",
        description = (
            "Quarter-over-quarter annualised growth rate of Eurozone GDP. "
            "Faster growth strengthens the EUR against the USD by improving "
            "the region's relative economic outlook."
        ),
        unit        = "%",
        source      = "Eurostat",
    ),
    dict(
        factor_key  = "earnings_growth",
        name        = "S&P 500 Earnings Growth (YoY)",
        category    = "growth",
        description = (
            "Year-over-year growth in aggregate S&P 500 operating earnings per "
            "share. A primary fundamental driver of equity valuations; accelerating "
            "earnings growth supports higher multiples for the S&P 500 and NASDAQ."
        ),
        unit        = "%",
        source      = "FactSet / Bloomberg",
    ),
    # ── labor ─────────────────────────────────────────────────────────────
    dict(
        factor_key  = "unemployment",
        name        = "US Unemployment Rate",
        category    = "labor",
        description = (
            "The share of the US labour force that is jobless and actively seeking "
            "work. Declining unemployment signals a tight labour market and potential "
            "wage-driven inflation, informing Fed policy decisions."
        ),
        unit        = "%",
        source      = "US Bureau of Labor Statistics",
    ),
    dict(
        factor_key  = "wage_growth",
        name        = "US Average Hourly Earnings Growth",
        category    = "labor",
        description = (
            "Year-over-year change in average hourly earnings for US private-sector "
            "workers. Above-trend wage growth feeds through to services inflation "
            "and keeps the Fed in a tightening posture."
        ),
        unit        = "%",
        source      = "US Bureau of Labor Statistics",
    ),
    # ── crypto / on-chain ─────────────────────────────────────────────────
    dict(
        factor_key  = "btc",
        name        = "Bitcoin Price",
        category    = "sentiment",
        description = (
            "The spot price of Bitcoin in USD. Acts as the primary risk barometer "
            "for the broader crypto market — ETH and altcoins tend to move in "
            "high correlation with BTC."
        ),
        unit        = "USD",
        source      = "CoinGecko / Binance",
    ),
    dict(
        factor_key  = "network_activity",
        name        = "Ethereum On-Chain Activity",
        category    = "sentiment",
        description = (
            "A composite on-chain metric for the Ethereum network, including active "
            "addresses, transaction count, and gas usage. High activity indicates "
            "network demand and supports ETH valuations."
        ),
        unit        = "index",
        source      = "Glassnode / Etherscan",
    ),
    # ── equity indices (used as factor inputs) ────────────────────────────
    dict(
        factor_key  = "sp500",
        name        = "S&P 500 Index Level",
        category    = "sentiment",
        description = (
            "The broad US large-cap equity index. Used as a risk-sentiment proxy "
            "for crypto assets: rising equities indicate risk-on conditions that "
            "historically correlate with crypto gains."
        ),
        unit        = "points",
        source      = "NYSE / Bloomberg",
    ),
]
# fmt: on


async def seed_factors() -> None:
    async with AsyncSessionLocal() as session:
        for f in _FACTORS:
            await session.execute(
                text("""
                    INSERT INTO factors (id, factor_key, name, category, description, unit, source)
                    VALUES (gen_random_uuid(), :factor_key, :name, :category, :description, :unit, :source)
                    ON CONFLICT (factor_key) DO UPDATE
                        SET name        = EXCLUDED.name,
                            category    = EXCLUDED.category,
                            description = EXCLUDED.description,
                            unit        = EXCLUDED.unit,
                            source      = EXCLUDED.source,
                            updated_at  = now()
                """),
                f,
            )
        await session.commit()
        logger.info("[seed_factors] upserted %d factors", len(_FACTORS))
