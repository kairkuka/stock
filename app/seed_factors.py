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
    dict(
        factor_key  = "nasdaq",
        name        = "NASDAQ Composite Index",
        category    = "sentiment",
        description = (
            "Tech-heavy US equity index. Strongest equity correlate to BTC over "
            "multi-week windows; falling NASDAQ is a leading risk-off signal for crypto."
        ),
        unit        = "points",
        source      = "NASDAQ",
    ),
    # ── rates (additions) ────────────────────────────────────────────────
    dict(
        factor_key  = "yield_curve",
        name        = "US 10Y-2Y Treasury Spread",
        category    = "rates",
        description = (
            "Difference between 10-year and 2-year Treasury yields. Persistent "
            "inversion historically precedes recessions; steepening signals growth/inflation expectations."
        ),
        unit        = "%",
        source      = "FRED (T10Y2Y)",
    ),
    # ── inflation (additions) ────────────────────────────────────────────
    dict(
        factor_key  = "cpi",
        name        = "US CPI All Items",
        category    = "inflation",
        description = (
            "Headline US Consumer Price Index level. Higher CPI prints "
            "tighten policy expectations and pressure long-duration risk assets including crypto."
        ),
        unit        = "index",
        source      = "FRED (CPIAUCSL)",
    ),
    dict(
        factor_key  = "core_cpi",
        name        = "US Core CPI (ex-food/energy)",
        category    = "inflation",
        description = (
            "Core CPI strips out volatile food and energy. Sticky core readings "
            "are the Fed's preferred inflation gauge and the strongest driver of policy bias."
        ),
        unit        = "index",
        source      = "FRED (CPILFESL)",
    ),
    dict(
        factor_key  = "pce",
        name        = "US PCE Price Index",
        category    = "inflation",
        description = (
            "Personal Consumption Expenditures price index — the Fed's official "
            "inflation target measure."
        ),
        unit        = "index",
        source      = "FRED (PCEPI)",
    ),
    dict(
        factor_key  = "core_pce",
        name        = "US Core PCE (ex-food/energy)",
        category    = "inflation",
        description = (
            "Core PCE — primary input to the Fed's 2% target. Above-target prints "
            "extend the higher-for-longer rate regime, pressuring crypto valuations."
        ),
        unit        = "index",
        source      = "FRED (PCEPILFE)",
    ),
    # ── liquidity ────────────────────────────────────────────────────────
    dict(
        factor_key  = "m2",
        name        = "US M2 Money Supply",
        category    = "liquidity",
        description = (
            "Broad US money supply. Rising M2 expands the dollar liquidity available "
            "to risk assets; contracting M2 has historically preceded crypto bear markets."
        ),
        unit        = "USD bn",
        source      = "FRED (M2SL)",
    ),
    dict(
        factor_key  = "fed_balance_sheet",
        name        = "Fed Balance Sheet (WALCL)",
        category    = "liquidity",
        description = (
            "Total assets held by the Federal Reserve. QE expands this and adds "
            "system liquidity; QT contracts it and drains liquidity from risk assets."
        ),
        unit        = "USD mn",
        source      = "FRED (WALCL)",
    ),
    dict(
        factor_key  = "reverse_repo",
        name        = "Overnight Reverse Repo Facility",
        category    = "liquidity",
        description = (
            "Cash parked overnight at the Fed by money-market funds. Drawing down "
            "the RRP releases dollars back into the system — bullish for risk; a "
            "rising RRP withdraws liquidity."
        ),
        unit        = "USD bn",
        source      = "FRED (RRPONTSYD)",
    ),
    dict(
        factor_key  = "bank_reserves",
        name        = "Bank Reserve Balances at the Fed",
        category    = "liquidity",
        description = (
            "Reserves held by depository institutions at the Fed. Falling reserves "
            "tighten financial conditions and historically correlate with risk-asset drawdowns."
        ),
        unit        = "USD bn",
        source      = "FRED (WRESBAL)",
    ),
    dict(
        factor_key  = "liquidity_score",
        name        = "Composite Liquidity Score",
        category    = "liquidity",
        description = (
            "Internal 0-100 score combining M2 trend, Fed balance sheet, reverse "
            "repo (inverse), bank reserves, and dollar strength (inverse). High "
            "scores indicate ample dollar liquidity for risk assets including BTC/ETH."
        ),
        unit        = "score",
        source      = "Internal composite",
    ),
    # ── FX (additions) ───────────────────────────────────────────────────
    dict(
        factor_key  = "dxy",
        name        = "US Dollar Index (Broad)",
        category    = "fx",
        description = (
            "Trade-weighted broad US dollar index (FRED DTWEXBGS). Strong dollar "
            "tightens global financial conditions and is a primary headwind for BTC/ETH."
        ),
        unit        = "index",
        source      = "FRED (DTWEXBGS)",
    ),
    dict(
        factor_key  = "usdjpy",
        name        = "USD/JPY Exchange Rate",
        category    = "fx",
        description = (
            "Yen weakness reflects Japanese policy divergence and global carry "
            "dynamics; sharp moves can precede risk-off events."
        ),
        unit        = "JPY/USD",
        source      = "FRED (DEXJPUS)",
    ),
    dict(
        factor_key  = "usdcny",
        name        = "USD/CNY Exchange Rate",
        category    = "fx",
        description = (
            "Yuan weakness signals capital outflow pressure from China — historically "
            "correlated with crypto demand from Asian markets."
        ),
        unit        = "CNY/USD",
        source      = "FRED (DEXCHUS)",
    ),
    # ── risk appetite ────────────────────────────────────────────────────
    dict(
        factor_key  = "vix",
        name        = "CBOE Volatility Index (VIX)",
        category    = "risk",
        description = (
            "Implied 30-day volatility of the S&P 500. Elevated VIX prints accompany "
            "risk-off regimes that pressure crypto and pull capital into the dollar."
        ),
        unit        = "index",
        source      = "CBOE / FRED (VIXCLS)",
    ),
    dict(
        factor_key  = "high_yield_spreads",
        name        = "ICE BofA US High Yield Index Spread",
        category    = "risk",
        description = (
            "Option-adjusted spread on US high-yield corporates over Treasuries. "
            "Widening spreads indicate deteriorating risk appetite and tighter credit."
        ),
        unit        = "%",
        source      = "FRED (BAMLH0A0HYM2)",
    ),
    dict(
        factor_key  = "financial_conditions_index",
        name        = "Chicago Fed NFCI",
        category    = "risk",
        description = (
            "Composite of 105 financial-condition indicators. Above-zero readings "
            "indicate tighter-than-average conditions — historically bearish for risk assets."
        ),
        unit        = "index",
        source      = "FRED (NFCI)",
    ),
    dict(
        factor_key  = "risk_appetite_score",
        name        = "Composite Risk Appetite Score",
        category    = "risk",
        description = (
            "Internal 0-100 score blending VIX (inverse), DXY (inverse), high-yield "
            "spreads (inverse), and equity momentum. Higher scores indicate risk-on "
            "conditions favourable for BTC/ETH continuation."
        ),
        unit        = "score",
        source      = "Internal composite",
    ),
    # ── growth (additions) ───────────────────────────────────────────────
    dict(
        factor_key  = "pmi",
        name        = "ISM Manufacturing PMI",
        category    = "growth",
        description = (
            "Diffusion index of US manufacturing activity. Below 50 signals "
            "contraction; cross-overs are leading indicators for risk-asset cycles."
        ),
        unit        = "index",
        source      = "ISM",
    ),
    dict(
        factor_key  = "retail_sales",
        name        = "US Retail Sales",
        category    = "growth",
        description = (
            "Monthly nominal retail sales. Acceleration supports nominal growth "
            "and earnings; deceleration raises recession concerns."
        ),
        unit        = "USD mn",
        source      = "FRED (RSAFS)",
    ),
    dict(
        factor_key  = "consumer_sentiment",
        name        = "U. of Michigan Consumer Sentiment",
        category    = "sentiment",
        description = (
            "Survey of US consumer attitudes. Falling sentiment can precede slowdowns "
            "in consumption and risk-asset demand."
        ),
        unit        = "index",
        source      = "FRED (UMCSENT)",
    ),
    # ── labor (additions) ────────────────────────────────────────────────
    dict(
        factor_key  = "nonfarm_payrolls",
        name        = "US Nonfarm Payrolls",
        category    = "labor",
        description = (
            "Monthly change in US payroll employment ex-farm. The single highest-"
            "impact macro print for short-term rate expectations."
        ),
        unit        = "thousands",
        source      = "FRED (PAYEMS)",
    ),
    dict(
        factor_key  = "labor_force_participation",
        name        = "US Labor Force Participation Rate",
        category    = "labor",
        description = (
            "Share of working-age population in the labor force. Structural changes "
            "shape Fed views on labor-market slack."
        ),
        unit        = "%",
        source      = "FRED (CIVPART)",
    ),
    # ── crypto market structure (modeled as sentiment/risk) ──────────────
    dict(
        factor_key  = "btc_dominance",
        name        = "BTC Dominance",
        category    = "sentiment",
        description = (
            "Bitcoin's share of total crypto market cap. Rising dominance typically "
            "signals risk-off rotation within crypto; falling dominance signals "
            "altcoin season."
        ),
        unit        = "%",
        source      = "CoinGecko",
    ),
    dict(
        factor_key  = "eth_btc_ratio",
        name        = "ETH / BTC Ratio",
        category    = "sentiment",
        description = (
            "Ether priced in Bitcoin terms. Rising ratio signals altcoin / risk-on "
            "preference; falling ratio signals BTC-only flight to crypto safety."
        ),
        unit        = "ratio",
        source      = "CoinGecko",
    ),
    dict(
        factor_key  = "total_crypto_market_cap",
        name        = "Total Crypto Market Cap",
        category    = "sentiment",
        description = (
            "Sum of all crypto market caps. The aggregate gauge of capital "
            "deployed in the asset class."
        ),
        unit        = "USD bn",
        source      = "CoinGecko",
    ),
    dict(
        factor_key  = "altcoin_market_cap",
        name        = "Altcoin Market Cap (Total - BTC)",
        category    = "sentiment",
        description = (
            "Total crypto market cap excluding Bitcoin. Used to gauge altcoin "
            "expansion or contraction relative to BTC."
        ),
        unit        = "USD bn",
        source      = "CoinGecko",
    ),
    # ── crypto flows (liquidity) ─────────────────────────────────────────
    dict(
        factor_key  = "stablecoin_supply",
        name        = "Total Stablecoin Supply",
        category    = "liquidity",
        description = (
            "Aggregate USDT/USDC/DAI/etc. supply on chain. Rising supply provides "
            "the dry powder that tends to flow into BTC/ETH on bullish setups."
        ),
        unit        = "USD bn",
        source      = "On-chain (placeholder)",
    ),
    dict(
        factor_key  = "btc_etf_flows",
        name        = "Spot BTC ETF Net Flows",
        category    = "liquidity",
        description = (
            "Daily net inflows/outflows across US-listed spot BTC ETFs. Sustained "
            "net inflows indicate institutional bid; outflows signal de-risking."
        ),
        unit        = "USD mn",
        source      = "ETF issuers (placeholder)",
    ),
    dict(
        factor_key  = "eth_etf_flows",
        name        = "Spot ETH ETF Net Flows",
        category    = "liquidity",
        description = (
            "Daily net inflows/outflows across US-listed spot ETH ETFs."
        ),
        unit        = "USD mn",
        source      = "ETF issuers (placeholder)",
    ),
    dict(
        factor_key  = "exchange_inflows_btc",
        name        = "BTC Exchange Inflows",
        category    = "liquidity",
        description = (
            "Volume of BTC moving onto exchanges. Persistent inflows often precede "
            "sell pressure as holders position to monetise."
        ),
        unit        = "BTC",
        source      = "On-chain (placeholder)",
    ),
    dict(
        factor_key  = "exchange_outflows_btc",
        name        = "BTC Exchange Outflows",
        category    = "liquidity",
        description = (
            "Volume of BTC moving off exchanges into private custody. Persistent "
            "outflows reduce sellable supply and are typically bullish."
        ),
        unit        = "BTC",
        source      = "On-chain (placeholder)",
    ),
    dict(
        factor_key  = "exchange_inflows_eth",
        name        = "ETH Exchange Inflows",
        category    = "liquidity",
        description = "Volume of ETH moving onto exchanges. Counterpart to BTC inflows for ETH.",
        unit        = "ETH",
        source      = "On-chain (placeholder)",
    ),
    dict(
        factor_key  = "exchange_outflows_eth",
        name        = "ETH Exchange Outflows",
        category    = "liquidity",
        description = "Volume of ETH moving off exchanges into private custody.",
        unit        = "ETH",
        source      = "On-chain (placeholder)",
    ),
    # ── crypto derivatives (risk) ────────────────────────────────────────
    dict(
        factor_key  = "btc_funding_rate",
        name        = "BTC Perpetual Funding Rate (avg)",
        category    = "risk",
        description = (
            "Average funding paid by perpetual longs to shorts across major "
            "exchanges. Persistently positive funding indicates crowded long "
            "positioning — leverage flush risk."
        ),
        unit        = "%",
        source      = "Exchange APIs (placeholder)",
    ),
    dict(
        factor_key  = "eth_funding_rate",
        name        = "ETH Perpetual Funding Rate (avg)",
        category    = "risk",
        description = "Average ETH perpetual funding rate across major venues.",
        unit        = "%",
        source      = "Exchange APIs (placeholder)",
    ),
    dict(
        factor_key  = "btc_open_interest",
        name        = "BTC Futures Open Interest",
        category    = "risk",
        description = (
            "Aggregate notional BTC futures open interest. Rising OI alongside "
            "rising price expands liquidation potential on a reversal."
        ),
        unit        = "USD bn",
        source      = "Exchange APIs (placeholder)",
    ),
    dict(
        factor_key  = "eth_open_interest",
        name        = "ETH Futures Open Interest",
        category    = "risk",
        description = "Aggregate notional ETH futures open interest.",
        unit        = "USD bn",
        source      = "Exchange APIs (placeholder)",
    ),
    dict(
        factor_key  = "liquidations",
        name        = "Aggregate Crypto Liquidations (24h)",
        category    = "risk",
        description = (
            "Total notional perpetual liquidations across exchanges in the last "
            "24 hours. Spikes mark leverage flush events that often precede "
            "regime resets."
        ),
        unit        = "USD mn",
        source      = "Exchange APIs (placeholder)",
    ),
    dict(
        factor_key  = "long_short_ratio",
        name        = "BTC Long/Short Account Ratio",
        category    = "risk",
        description = (
            "Ratio of long to short accounts on major venues. Extreme readings "
            "in either direction often precede mean-reverting moves."
        ),
        unit        = "ratio",
        source      = "Exchange APIs (placeholder)",
    ),
    # ── crypto on-chain (sentiment) ──────────────────────────────────────
    dict(
        factor_key  = "btc_active_addresses",
        name        = "BTC Active Addresses (daily)",
        category    = "sentiment",
        description = (
            "Unique BTC addresses transacting per day. A leading indicator of "
            "network demand."
        ),
        unit        = "count",
        source      = "On-chain (placeholder)",
    ),
    dict(
        factor_key  = "eth_active_addresses",
        name        = "ETH Active Addresses (daily)",
        category    = "sentiment",
        description = "Unique ETH addresses transacting per day.",
        unit        = "count",
        source      = "On-chain (placeholder)",
    ),
    dict(
        factor_key  = "btc_hashrate",
        name        = "BTC Network Hashrate",
        category    = "sentiment",
        description = (
            "Total computational power securing the BTC network. Reflects miner "
            "conviction and security budget; collapses can mark capitulation lows."
        ),
        unit        = "EH/s",
        source      = "On-chain (placeholder)",
    ),
    dict(
        factor_key  = "realized_volatility",
        name        = "BTC Realized Volatility (30d)",
        category    = "risk",
        description = (
            "30-day annualised realised volatility of BTC. Elevated vol regimes "
            "compress confidence intervals on directional forecasts."
        ),
        unit        = "%",
        source      = "Computed from price history",
    ),
    dict(
        factor_key  = "halving_cycle_phase",
        name        = "BTC Halving Cycle Phase",
        category    = "sentiment",
        description = (
            "Days since last halving / days to next halving. Historical reference "
            "for cycle positioning; never used as a primary directional driver."
        ),
        unit        = "phase",
        source      = "Static schedule",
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
