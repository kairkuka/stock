"""
Demo seed: creates a complete, deterministic dataset for demo purposes.

Idempotent — checks whether demo prices already exist before inserting.
Run with:  python -m app.seed_demo

Assets covered: BTC, ETH, BRENT, GOLD, SP500, NASDAQ
Data created:
  • 90-day OHLCV price history for each asset
  • Forecasts (7d / 30d / 90d) for BTC, ETH, SP500; 7d only for the rest
  • Forecast explanations for BTC-7d, ETH-7d, SP500-7d
  • Market regimes (risk_on → risk_off transition)
  • Insights (high_risk, regime_shift, signal_conflict)
  • Market events (news, macro_release, central_bank, earnings)
  • Actions (reduce, increase, wait, review)
  • Demo portfolio with 4 positions
  • Decision notes (observation, decision, hypothesis, review)
"""

from __future__ import annotations

import asyncio
import logging
import math
import uuid
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import select, func
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import AsyncSessionLocal
from app.models.action import Action
from app.models.decision_note import DecisionNote
from app.models.forecast import Forecast
from app.models.forecast_explanation import ForecastExplanation
from app.models.insight import Insight
from app.models.market_event import MarketEvent
from app.models.market_regime import MarketRegime, regime_description, regime_label
from app.models.portfolio import Portfolio
from app.models.portfolio_position import PortfolioPosition
from app.models.price import Price
from app.services.portfolio_service import SEED_USER_ID

logger = logging.getLogger(__name__)

# ── Demo constants ────────────────────────────────────────────────────────────

_DEMO_PORTFOLIO_ID = uuid.UUID("dddddddd-0000-0000-0000-000000000001")

# Base prices — these become the most-recent closing price
_BASE = {
    "BTC":    62_450.0,
    "ETH":     3_180.0,
    "BRENT":      78.4,
    "GOLD":    2_318.0,
    "SP500":   5_248.0,
    "NASDAQ": 18_820.0,
}

# Annualised volatility scaled to daily (realistic estimates)
_VOL = {
    "BTC":    0.028,
    "ETH":    0.033,
    "BRENT":  0.014,
    "GOLD":   0.009,
    "SP500":  0.008,
    "NASDAQ": 0.010,
}


# ── Price generation ──────────────────────────────────────────────────────────

def _price_series(symbol: str, n_days: int = 90) -> list[float]:
    """
    Generate n_days+1 daily closes, ending exactly at _BASE[symbol] today.
    Uses a deterministic sine-based random walk seeded from the symbol name.
    """
    base = _BASE[symbol]
    vol  = _VOL[symbol]
    sym_seed = sum(ord(c) * (i + 1) for i, c in enumerate(symbol))

    closes: list[float] = [0.0] * (n_days + 1)
    closes[-1] = base  # today

    # Work backwards from today
    for i in range(n_days - 1, -1, -1):
        phase = (sym_seed * 0.01 + i * 0.43) % (2 * math.pi)
        ret = vol * math.sin(phase) * 0.7
        closes[i] = closes[i + 1] / (1 + ret)

    return closes


def _build_price_rows(symbol: str) -> list[dict]:
    closes = _price_series(symbol)
    today  = date.today()
    rows   = []
    n      = len(closes)
    sym_seed = sum(ord(c) * (i + 1) for i, c in enumerate(symbol))

    for i, close in enumerate(closes):
        day_offset = n - 1 - i  # 0 = today
        d = today - timedelta(days=day_offset)
        vol = _VOL[symbol]

        # Deterministic intraday range
        phase = (sym_seed * 0.01 + i * 1.3) % (2 * math.pi)
        spread = abs(math.sin(phase)) * vol * close

        open_  = close + math.cos(phase) * spread * 0.4
        high   = max(open_, close) + spread * 0.6
        low    = min(open_, close) - spread * 0.5
        volume = _BASE[symbol] * 800 * (1 + abs(math.sin(phase * 2.1)) * 0.3)

        rows.append({
            "asset_symbol": symbol,
            "date":         d,
            "open":         Decimal(str(round(open_, 4))),
            "high":         Decimal(str(round(high, 4))),
            "low":          Decimal(str(round(max(0.001, low), 4))),
            "close":        Decimal(str(round(close, 4))),
            "volume":       Decimal(str(round(volume, 2))),
            "source":       "demo",
        })
    return rows


# ── Forecast helpers ──────────────────────────────────────────────────────────

def _make_forecast(
    symbol: str,
    horizon: int,
    direction: str,
    prob: float,
    conf: float,
    regime_key: str = "risk_off",
    disagreement: float = 0.15,
) -> Forecast:
    base  = _BASE[symbol]
    scale = _VOL[symbol] * math.sqrt(horizon)
    f_id  = uuid.UUID(f"f0000000-{horizon:04d}-0000-{abs(hash(symbol)) % 65536:04x}-{abs(hash(symbol + str(horizon))) % 281474976710656:012x}"[:36])

    confidence_breakdown = {
        "momentum_signal":  round(conf + 0.05, 2),
        "factor_signal":    round(conf - 0.03, 2),
        "data_quality":     0.91,
        "signal_alignment": round(1 - disagreement * 1.2, 2),
        "disagreement_score": disagreement,
    }

    sign = 1 if direction == "up" else -1
    return Forecast(
        id=f_id,
        asset_symbol=symbol,
        horizon_days=horizon,
        direction=direction,
        probability=Decimal(str(round(prob, 4))),
        confidence=Decimal(str(round(conf, 4))),
        expected_min_price=Decimal(str(round(base * (1 + sign * scale * 0.3), 2))),
        expected_max_price=Decimal(str(round(base * (1 + sign * scale * 1.4), 2))),
        base_price=Decimal(str(round(base, 2))),
        market_regime_key=regime_key,
        confidence_breakdown=confidence_breakdown,
        region_key="global",
        generated_at=datetime.now(tz=timezone.utc),
    )


def _make_explanation(forecast: Forecast, summary: str, drivers: list, risks: list, notes: list) -> ForecastExplanation:
    return ForecastExplanation(
        forecast_id=forecast.id,
        asset_symbol=forecast.asset_symbol,
        summary=summary,
        key_drivers=drivers,
        risks=risks,
        confidence_notes=notes,
    )


# ── All demo data ─────────────────────────────────────────────────────────────

async def _is_already_seeded(session: AsyncSession) -> bool:
    result = await session.execute(
        select(func.count()).select_from(Price).where(Price.source == "demo")
    )
    return (result.scalar_one() or 0) > 0


async def _seed_prices(session: AsyncSession) -> None:
    for symbol in _BASE:
        rows = _build_price_rows(symbol)
        stmt = pg_insert(Price).values(rows)
        stmt = stmt.on_conflict_do_nothing(constraint="uq_prices_asset_date_source")
        await session.execute(stmt)
    logger.info("[demo] prices seeded for %d assets", len(_BASE))


async def _seed_regimes(session: AsyncSession) -> None:
    now = datetime.now(tz=timezone.utc)
    regimes = [
        MarketRegime(
            regime_key="risk_on",
            label=regime_label("risk_on"),
            description=regime_description("risk_on"),
            detected_at=now - timedelta(days=3),
            confidence=Decimal("0.78"),
            signals={"equity_momentum": 0.72, "vix": 0.18, "bond_flows": 0.61},
        ),
        MarketRegime(
            regime_key="risk_off",
            label=regime_label("risk_off"),
            description=regime_description("risk_off"),
            detected_at=now - timedelta(hours=6),
            confidence=Decimal("0.82"),
            signals={"equity_momentum": -0.48, "vix": 0.68, "bond_flows": -0.55, "gold_flow": 0.74},
        ),
    ]
    session.add_all(regimes)
    logger.info("[demo] market regimes seeded")


async def _seed_forecasts(session: AsyncSession) -> list[Forecast]:
    forecasts = [
        # BTC — bearish 7d (triggers high_risk action), mixed 30d, cautious 90d
        _make_forecast("BTC", 7,  "down", 0.68, 0.38, disagreement=0.28),
        _make_forecast("BTC", 30, "down", 0.58, 0.52, disagreement=0.18),
        _make_forecast("BTC", 90, "neutral", 0.52, 0.45, disagreement=0.20),
        # ETH — neutral 7d
        _make_forecast("ETH", 7,  "neutral", 0.52, 0.55, disagreement=0.14),
        _make_forecast("ETH", 30, "up", 0.61, 0.58),
        _make_forecast("ETH", 90, "up", 0.65, 0.60),
        # SP500 — bullish with high confidence (triggers increase action)
        _make_forecast("SP500", 7,  "up", 0.72, 0.71),
        _make_forecast("SP500", 30, "up", 0.68, 0.67),
        _make_forecast("SP500", 90, "up", 0.63, 0.63),
        # BRENT — bearish (supply glut)
        _make_forecast("BRENT", 7, "down", 0.62, 0.58),
        # GOLD — bullish (safe haven bid)
        _make_forecast("GOLD",  7, "up",   0.67, 0.64),
        # NASDAQ — bullish
        _make_forecast("NASDAQ", 7, "up",  0.70, 0.66),
    ]
    session.add_all(forecasts)
    await session.flush()
    logger.info("[demo] %d forecasts seeded", len(forecasts))
    return forecasts


async def _seed_explanations(session: AsyncSession, forecasts: list[Forecast]) -> None:
    fc_map = {(f.asset_symbol, f.horizon_days): f for f in forecasts}

    btc7 = fc_map.get(("BTC", 7))
    eth7 = fc_map.get(("ETH", 7))
    sp7  = fc_map.get(("SP500", 7))

    explanations = []

    if btc7:
        explanations.append(_make_explanation(
            btc7,
            summary=(
                "BTC faces a confluence of bearish pressures over the next 7 days. "
                "On-chain data shows large wallet outflows, macro headwinds from the "
                "Fed risk-off pivot are weighing on risk assets, and momentum indicators "
                "have crossed below key moving averages."
            ),
            drivers=[
                {"factor_key": "btc_momentum", "direction": "down", "magnitude": 0.71,
                 "description": "Price has broken below the 20-day EMA with increasing volume."},
                {"factor_key": "macro_liquidity", "direction": "down", "magnitude": 0.58,
                 "description": "Fed signalling tighter liquidity conditions, reducing risk appetite."},
                {"factor_key": "onchain_flows", "direction": "down", "magnitude": 0.45,
                 "description": "Exchange inflows rising — historically precedes selling pressure."},
            ],
            risks=[
                {"level": "high",   "description": "Spot ETF outflow acceleration could amplify downside."},
                {"level": "medium", "description": "Unexpected positive macro data could reverse momentum quickly."},
                {"level": "low",    "description": "Options gamma may create short-term volatility both ways."},
            ],
            notes=[
                {"level": "low",  "note": "Only 42 days of factor history available — longer-term signals may be unreliable."},
                {"level": "medium", "note": "Signal alignment at 62% — some disagreement between momentum and on-chain signals."},
            ],
        ))

    if eth7:
        explanations.append(_make_explanation(
            eth7,
            summary=(
                "ETH is consolidating in a neutral range, with opposing forces in "
                "near-balance. DeFi activity remains steady, but broader market risk-off "
                "sentiment is capping upside potential for the 7-day horizon."
            ),
            drivers=[
                {"factor_key": "eth_momentum",  "direction": "neutral", "magnitude": 0.32,
                 "description": "Price oscillating near the 50-day moving average with low conviction."},
                {"factor_key": "defi_tvl",       "direction": "up",      "magnitude": 0.41,
                 "description": "Total Value Locked in DeFi protocols is growing steadily."},
                {"factor_key": "macro_risk",     "direction": "down",    "magnitude": 0.38,
                 "description": "Global risk-off conditions are limiting crypto upside."},
            ],
            risks=[
                {"level": "medium", "description": "BTC correlation means a BTC drop would likely pull ETH down."},
                {"level": "low",    "description": "Ethereum network upgrade on the horizon could be a positive catalyst."},
            ],
            notes=[
                {"level": "high", "note": "Neutral forecast reflects genuine signal uncertainty — position sizing should be conservative."},
            ],
        ))

    if sp7:
        explanations.append(_make_explanation(
            sp7,
            summary=(
                "The S&P 500 maintains a bullish bias for the next 7 days, supported by "
                "strong earnings from the technology sector, resilient consumer spending data, "
                "and the market's defensive re-pricing of Fed rate cut expectations."
            ),
            drivers=[
                {"factor_key": "earnings_beat",    "direction": "up", "magnitude": 0.68,
                 "description": "Q2 earnings beat rate of 79% is well above the historical average."},
                {"factor_key": "consumer_spending", "direction": "up", "magnitude": 0.55,
                 "description": "Retail sales data came in above consensus, signalling economic resilience."},
                {"factor_key": "rate_expectations", "direction": "up", "magnitude": 0.48,
                 "description": "Markets are pricing 2 Fed cuts in 2025, providing a tailwind for equities."},
            ],
            risks=[
                {"level": "medium", "description": "Geopolitical escalation in the Middle East could trigger risk-off moves."},
                {"level": "low",    "description": "Stretched valuations in mega-cap tech leave limited margin for error."},
            ],
            notes=[
                {"level": "high", "note": "71% confidence — relatively high conviction signal for an equity forecast."},
            ],
        ))

    session.add_all(explanations)
    logger.info("[demo] %d explanations seeded", len(explanations))


async def _seed_events(session: AsyncSession) -> None:
    now = datetime.now(tz=timezone.utc)
    events = [
        MarketEvent(
            asset_symbol=None,
            factor_key="fed_rate",
            event_type="central_bank",
            title="Fed Holds Rates, Signals Cautious Outlook",
            summary=(
                "The Federal Reserve held interest rates at 5.25–5.50% at its May meeting, "
                "citing persistent inflation and a still-tight labour market. Chair Powell "
                "indicated the committee remains data-dependent before any easing. Markets "
                "interpreted the tone as hawkish, triggering a risk-off move in equities "
                "and crypto."
            ),
            source="Federal Reserve Press Release",
            url=None,
            sentiment="negative",
            impact_score=Decimal("0.82"),
            occurred_at=now - timedelta(days=2),
        ),
        MarketEvent(
            asset_symbol="BTC",
            factor_key=None,
            event_type="news",
            title="Large Bitcoin Wallet Moves 12,000 BTC to Exchange",
            summary=(
                "An address dormant for 4 years moved approximately 12,000 BTC to a major "
                "exchange in a single transaction. On-chain analysts flagged the movement as "
                "a potential distribution event, adding to existing selling pressure. "
                "Historical patterns suggest such moves precede short-term price weakness."
            ),
            source="Glassnode On-Chain Analytics",
            url=None,
            sentiment="negative",
            impact_score=Decimal("0.71"),
            occurred_at=now - timedelta(days=1),
        ),
        MarketEvent(
            asset_symbol="SP500",
            factor_key=None,
            event_type="earnings",
            title="Tech Sector Q2 Earnings Beat Consensus by Wide Margin",
            summary=(
                "Major technology companies reported Q2 earnings that surpassed Wall Street "
                "estimates by an average of 12%. AI-driven revenue growth and strong cloud "
                "segment performance were the primary drivers. The earnings beats reinforced "
                "the bullish case for large-cap technology equities heading into H2 2025."
            ),
            source="Bloomberg Earnings Tracker",
            url=None,
            sentiment="positive",
            impact_score=Decimal("0.68"),
            occurred_at=now - timedelta(days=3),
        ),
        MarketEvent(
            asset_symbol="GOLD",
            factor_key="gold_momentum",
            event_type="macro_release",
            title="Global Safe-Haven Demand Pushes Gold to 3-Month High",
            summary=(
                "Gold climbed above $2,300/oz as investors rotated into safe-haven assets "
                "amid rising geopolitical tensions and uncertainty over central bank policy "
                "paths. Central bank buying from emerging market institutions accelerated, "
                "providing structural demand support."
            ),
            source="World Gold Council",
            url=None,
            sentiment="positive",
            impact_score=Decimal("0.60"),
            occurred_at=now - timedelta(hours=18),
        ),
        MarketEvent(
            asset_symbol="BRENT",
            factor_key=None,
            event_type="supply_demand",
            title="IEA Revises Down 2025 Oil Demand Growth Forecast",
            summary=(
                "The International Energy Agency trimmed its 2025 oil demand growth forecast "
                "by 200,000 barrels per day, citing slower-than-expected economic momentum in "
                "China and accelerating electric vehicle adoption in Europe. OPEC+ production "
                "discipline remains intact, but the demand revision added modest pressure."
            ),
            source="IEA Monthly Oil Market Report",
            url=None,
            sentiment="negative",
            impact_score=Decimal("0.55"),
            occurred_at=now - timedelta(days=4),
        ),
        MarketEvent(
            asset_symbol="ETH",
            factor_key=None,
            event_type="news",
            title="Ethereum Layer 2 TVL Surpasses $50 Billion",
            summary=(
                "Combined total value locked across major Ethereum Layer 2 networks crossed "
                "$50 billion for the first time, driven by growth in Arbitrum, Base, and "
                "Optimism. The milestone signals continued developer and user adoption of "
                "the Ethereum ecosystem, providing medium-term fundamental support."
            ),
            source="L2Beat Analytics",
            url=None,
            sentiment="positive",
            impact_score=Decimal("0.52"),
            occurred_at=now - timedelta(days=5),
        ),
    ]
    session.add_all(events)
    logger.info("[demo] %d market events seeded", len(events))


async def _seed_insights(session: AsyncSession) -> None:
    now = datetime.now(tz=timezone.utc)
    insights = [
        Insight(
            asset_symbol="BTC",
            insight_type="high_risk",
            severity="high",
            title="BTC 7d high-risk bearish state",
            message=(
                "BTC is in a high-risk bearish state — 68% bearish probability with only "
                "38% confidence. Elevated downside uncertainty driven by macro risk-off shift "
                "and on-chain distribution signals."
            ),
            insight_metadata={
                "dedup_key": "demo_high_risk_BTC_7_0.3",
                "horizon_days": 7,
                "direction": "down",
                "probability": 0.68,
                "confidence": 0.38,
            },
        ),
        Insight(
            asset_symbol=None,
            insight_type="regime_shift",
            severity="high",
            title="Market regime shifted to Risk-Off",
            message=(
                "Market entered the Risk-Off regime (from Risk-On, confidence: 82%). "
                "Defensive assets outperform; risk assets face headwinds."
            ),
            insight_metadata={
                "dedup_key": "demo_regime_shift_risk_on_risk_off",
                "old_regime_key": "risk_on",
                "new_regime_key": "risk_off",
                "confidence": 0.82,
            },
        ),
        Insight(
            asset_symbol="BTC",
            insight_type="signal_conflict",
            severity="medium",
            title="BTC forecast signals diverging",
            message=(
                "BTC 7-day forecast shows diverging signals — momentum and structural "
                "factors are not aligned (alignment score: 62%). Forecast uncertainty "
                "is elevated."
            ),
            insight_metadata={
                "dedup_key": "demo_signal_conflict_BTC_7_0.6",
                "horizon_days": 7,
                "signal_alignment": 0.62,
                "direction": "down",
                "confidence": 0.38,
            },
        ),
        Insight(
            asset_symbol="SP500",
            insight_type="forecast_shift",
            severity="medium",
            title="SP500 7d bullish probability strengthened",
            message=(
                "SP500 7-day bullish probability shifted from 64% to 72% following "
                "strong earnings season data and resilient consumer spending."
            ),
            insight_metadata={
                "dedup_key": "demo_forecast_shift_SP500_7_up_0.7",
                "horizon_days": 7,
                "direction": "up",
                "old_probability": 0.64,
                "new_probability": 0.72,
            },
        ),
    ]
    session.add_all(insights)
    logger.info("[demo] %d insights seeded", len(insights))


async def _seed_actions(session: AsyncSession, portfolio_id: uuid.UUID) -> None:
    now = datetime.now(tz=timezone.utc)
    actions = [
        Action(
            asset_symbol="BTC",
            portfolio_id=None,
            action_type="reduce",
            priority="high",
            title="Review BTC exposure — bearish signal with low confidence",
            message=(
                "BTC 7-day forecast is bearish (68% probability) with low signal "
                "confidence (38%). Elevated downside uncertainty warrants a position "
                "review. The macro risk-off regime shift adds to the negative outlook."
            ),
            rationale={
                "dedup_key": "demo_high_risk_forecast_BTC_7_0.3",
                "trigger": "high_risk_forecast",
                "horizon_days": 7,
                "direction": "down",
                "probability": 0.68,
                "confidence": 0.38,
                "regime": "risk_off",
            },
        ),
        Action(
            asset_symbol="SP500",
            portfolio_id=None,
            action_type="increase",
            priority="medium",
            title="Strong bullish signal for SP500",
            message=(
                "SP500 7-day forecast is bullish (72% probability) with high confidence "
                "(71%). Conditions are consistent with adding equity exposure, particularly "
                "following the earnings beat catalyst."
            ),
            rationale={
                "dedup_key": "demo_strong_conviction_SP500_7_0.7",
                "trigger": "strong_conviction",
                "horizon_days": 7,
                "direction": "up",
                "probability": 0.72,
                "confidence": 0.71,
            },
        ),
        Action(
            asset_symbol="BTC",
            portfolio_id=None,
            action_type="wait",
            priority="medium",
            title="Mixed signals for BTC — wait for clarity",
            message=(
                "BTC 7-day forecast components show high disagreement (score: 0.28). "
                "Signal quality is insufficient for high-conviction positioning. "
                "Wait for momentum and on-chain signals to align before acting."
            ),
            rationale={
                "dedup_key": "demo_signal_conflict_BTC_7_0.2",
                "trigger": "signal_conflict",
                "horizon_days": 7,
                "disagreement_score": 0.28,
                "direction": "down",
                "confidence": 0.38,
            },
        ),
        Action(
            asset_symbol="BTC",
            portfolio_id=portfolio_id,
            action_type="review",
            priority="high",
            title="Portfolio concentration: BTC at 64%",
            message=(
                "BTC represents 64% of the portfolio — above the 40% concentration "
                "threshold. Consider rebalancing to reduce single-asset risk, "
                "especially given the current bearish forecast and regime shift."
            ),
            rationale={
                "dedup_key": f"demo_concentration_{portfolio_id}_BTC_0.6",
                "trigger": "portfolio_concentration",
                "asset_symbol": "BTC",
                "weight": 0.64,
                "total_value": 65_800.0,
            },
        ),
        Action(
            asset_symbol=None,
            portfolio_id=None,
            action_type="reduce",
            priority="high",
            title="Regime shift: Risk-On → Risk-Off",
            message=(
                "Market regime has shifted from Risk-On to Risk-Off (confidence: 82%). "
                "Risk asset positioning should be reviewed in light of changing conditions. "
                "Consider rotating toward defensive assets."
            ),
            rationale={
                "dedup_key": "demo_regime_shift_risk_on_risk_off",
                "trigger": "regime_shift",
                "old_regime_key": "risk_on",
                "new_regime_key": "risk_off",
                "old_label": "Risk-On",
                "new_label": "Risk-Off",
                "confidence": 0.82,
            },
        ),
    ]
    session.add_all(actions)
    logger.info("[demo] %d actions seeded", len(actions))


async def _seed_portfolio(session: AsyncSession) -> uuid.UUID:
    # Idempotent: check if the demo portfolio already exists
    result = await session.execute(
        select(Portfolio).where(Portfolio.id == _DEMO_PORTFOLIO_ID)
    )
    if result.scalar_one_or_none():
        logger.info("[demo] portfolio already exists, skipping")
        return _DEMO_PORTFOLIO_ID

    portfolio = Portfolio(
        id=_DEMO_PORTFOLIO_ID,
        user_id=SEED_USER_ID,
        name="Demo Portfolio",
    )
    session.add(portfolio)
    await session.flush()

    btc_price  = float(_BASE["BTC"])
    eth_price  = float(_BASE["ETH"])
    gold_price = float(_BASE["GOLD"])
    sp_price   = float(_BASE["SP500"])

    positions = [
        PortfolioPosition(
            portfolio_id=_DEMO_PORTFOLIO_ID,
            asset_symbol="BTC",
            quantity=Decimal("0.65"),
            avg_price=Decimal(str(round(btc_price * 0.82, 2))),
        ),
        PortfolioPosition(
            portfolio_id=_DEMO_PORTFOLIO_ID,
            asset_symbol="ETH",
            quantity=Decimal("4.0"),
            avg_price=Decimal(str(round(eth_price * 0.90, 2))),
        ),
        PortfolioPosition(
            portfolio_id=_DEMO_PORTFOLIO_ID,
            asset_symbol="GOLD",
            quantity=Decimal("2.0"),
            avg_price=Decimal(str(round(gold_price * 0.95, 2))),
        ),
        PortfolioPosition(
            portfolio_id=_DEMO_PORTFOLIO_ID,
            asset_symbol="SP500",
            quantity=Decimal("1.0"),
            avg_price=Decimal(str(round(sp_price * 0.88, 2))),
        ),
    ]
    session.add_all(positions)
    logger.info("[demo] portfolio seeded with %d positions", len(positions))
    return _DEMO_PORTFOLIO_ID


async def _seed_notes(session: AsyncSession, portfolio_id: uuid.UUID) -> None:
    now = datetime.now(tz=timezone.utc)
    notes = [
        DecisionNote(
            user_id=SEED_USER_ID,
            asset_symbol="BTC",
            note_type="observation",
            title="Large wallet movement to exchange — bearish signal",
            body=(
                "A 4-year dormant wallet moved 12,000 BTC to an exchange. "
                "Historical precedent suggests this precedes distribution. "
                "Combined with the macro risk-off pivot, short-term outlook "
                "is cautious. Watching for follow-on selling pressure."
            ),
            tags=["on-chain", "bearish", "macro"],
            review_at=None,
        ),
        DecisionNote(
            user_id=SEED_USER_ID,
            asset_symbol="ETH",
            note_type="hypothesis",
            title="ETH support at $3,000 — will it hold?",
            body=(
                "ETH has tested the $3,000 level twice in the past month and bounced. "
                "Layer 2 TVL milestone of $50B suggests healthy ecosystem fundamentals. "
                "Hypothesis: If BTC stabilises, ETH could outperform in the 30-90 day horizon "
                "due to the upcoming network upgrade acting as a positive catalyst."
            ),
            tags=["support-level", "l2", "upgrade"],
            review_at=now + timedelta(days=14),
        ),
        DecisionNote(
            user_id=SEED_USER_ID,
            asset_symbol="BTC",
            portfolio_id=portfolio_id,
            note_type="decision",
            title="Decided to hold BTC position despite bearish signal",
            body=(
                "Despite the 7-day bearish forecast and regime shift to Risk-Off, "
                "I am maintaining the current BTC position. Rationale: the forecast "
                "confidence is low (38%), reducing conviction. Stop-loss set at $58,500. "
                "Will review if price drops below $60,000 or momentum indicators deteriorate further."
            ),
            tags=["hold", "risk-management", "stop-loss"],
            review_at=now + timedelta(days=7),
        ),
        DecisionNote(
            user_id=SEED_USER_ID,
            asset_symbol="SP500",
            note_type="observation",
            title="Tech earnings season stronger than expected",
            body=(
                "Q2 earnings for major tech companies beat estimates by ~12% on average. "
                "AI-driven revenue growth is accelerating. SP500 forecast confidence is "
                "unusually high at 71%. The bullish case is well-supported by fundamentals. "
                "Consider adding to SP500 exposure on any short-term pullbacks."
            ),
            tags=["earnings", "bullish", "tech"],
            review_at=None,
        ),
        DecisionNote(
            user_id=SEED_USER_ID,
            note_type="review",
            title="Weekly portfolio review — June",
            body=(
                "Portfolio performance this week: BTC -4.2%, ETH -1.8%, GOLD +1.2%, SP500 +0.8%. "
                "The regime shift from Risk-On to Risk-Off explains the crypto weakness. "
                "GOLD and SP500 are hedging effectively. "
                "Action items: review BTC concentration (currently 64%), consider trimming. "
                "Next review scheduled in 7 days."
            ),
            tags=["weekly-review", "rebalancing"],
            review_at=now + timedelta(days=7),
        ),
    ]
    session.add_all(notes)
    logger.info("[demo] %d decision notes seeded", len(notes))


# ── Public entry point ────────────────────────────────────────────────────────

async def seed_demo() -> None:
    """Seed demo data. Skips if demo prices already exist."""
    async with AsyncSessionLocal() as session:
        if await _is_already_seeded(session):
            logger.info("[demo] already seeded, skipping")
            return

        logger.info("[demo] seeding demo dataset…")

        await _seed_prices(session)
        await _seed_regimes(session)
        forecasts = await _seed_forecasts(session)
        await _seed_explanations(session, forecasts)
        await _seed_events(session)
        await _seed_insights(session)
        portfolio_id = await _seed_portfolio(session)
        await _seed_actions(session, portfolio_id)
        await _seed_notes(session, portfolio_id)

        await session.commit()
        logger.info("[demo] demo dataset seeded successfully")


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    asyncio.run(seed_demo())
