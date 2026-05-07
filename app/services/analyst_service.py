"""
Deterministic AI Analyst service.

Answers structured market questions by reading existing data from the DB:
  forecasts, forecast_explanations, factor_relations, market_regimes,
  and portfolio analysis.

No LLM is used.  All text is built from templates filled with live DB values.
No investment advice is generated — output is informational only.

Public API
----------
answer_question(session, request) → dict
    Route, fetch data, build answer, return full response dict.
"""

import logging
import uuid
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.asset import Asset
from app.models.factor_relation import FactorRelation
from app.models.forecast import Forecast
from app.models.forecast_explanation import ForecastExplanation
from app.models.market_regime import MarketRegime
from app.schemas.analyst import AnalystRequest

logger = logging.getLogger(__name__)


# ── question classification ───────────────────────────────────────────────────

_WHY_WORDS      = {"why", "reason", "cause", "explain", "how come", "what caused"}
_RISK_WORDS     = {"risk", "risks", "dangerous", "concern", "worried", "downside", "threat"}
_FACTOR_WORDS   = {"how does", "impact of", "affect", "effect of", "influence", "what happens if",
                   "what if", "factor", "driven by", "driving"}
_REGIME_WORDS   = {"regime", "market environment", "macro environment", "market condition",
                   "current environment", "market outlook"}
_PORTFOLIO_WORDS = {"portfolio", "my holdings", "my positions", "my assets", "my exposure"}

# Map text fragments to canonical factor keys (longest match wins).
_FACTOR_ALIASES: list[tuple[str, str]] = sorted(
    [
        ("federal reserve", "fed_rate"),
        ("fed rate",        "fed_rate"),
        ("interest rate",   "fed_rate"),
        ("real yield",      "real_yields"),
        ("real yields",     "real_yields"),
        ("bond yield",      "us10y"),
        ("10-year",         "us10y"),
        ("10 year",         "us10y"),
        ("treasury",        "us10y"),
        ("us10y",           "us10y"),
        ("market sentiment","market_sentiment"),
        ("sentiment",       "market_sentiment"),
        ("geopolitical",    "geopolitical_risk"),
        ("us inflation",    "us_inflation"),
        ("inflation",       "inflation"),
        ("unemployment",    "unemployment"),
        ("earnings",        "earnings_growth"),
        ("gdp",             "gdp_growth"),
        ("recession",       "recession_risk"),
        ("network activity","network_activity"),
        ("hash rate",       "hash_rate"),
        ("opec",            "opec_supply"),
        ("crude",           "brent"),
        ("brent",           "brent"),
        ("oil",             "brent"),
        ("dollar",          "usd_index"),
        ("dxy",             "usd_index"),
        ("usd",             "usd_index"),
        ("sp500",           "sp500"),
        ("s&p",             "sp500"),
        ("nasdaq",          "nasdaq"),
        ("wage",            "wage_growth"),
        ("btc",             "btc"),
        ("bitcoin",         "btc"),
        ("gold",            "gold"),
    ],
    key=lambda t: -len(t[0]),   # longest fragment first
)

_FACTOR_LABELS: dict[str, str] = {
    "fed_rate":               "Federal Reserve rate policy",
    "us10y":                  "US 10-year Treasury yields",
    "usd_index":              "US Dollar Index (DXY)",
    "sp500":                  "S&P 500 equity performance",
    "market_sentiment":       "overall market sentiment",
    "btc":                    "Bitcoin price action",
    "network_activity":       "on-chain network activity",
    "global_demand":          "global economic demand",
    "opec_supply":            "OPEC+ supply decisions",
    "inventories":            "crude oil inventory levels",
    "geopolitical_risk":      "geopolitical risk",
    "real_yields":            "real (inflation-adjusted) bond yields",
    "inflation":              "consumer price inflation",
    "earnings_growth":        "corporate earnings growth",
    "ai_sentiment":           "AI and technology sector sentiment",
    "brent":                  "Brent crude oil price",
    "kz_inflation":           "Kazakhstan domestic inflation",
    "nbrk_rate":              "NBRK policy rate",
    "trade_balance":          "Kazakhstan trade balance",
    "ecb_rate":               "ECB policy rate",
    "us_inflation":           "US consumer price inflation",
    "eu_growth":              "Eurozone economic growth",
    "inflation_expectations": "market inflation expectations",
    "treasury_supply":        "US Treasury bond issuance",
    "recession_risk":         "recession probability",
    "unemployment":           "US unemployment rate",
    "wage_growth":            "US wage growth",
    "gdp_growth":             "GDP growth rate",
    "hash_rate":              "Bitcoin network hash rate",
    "gold":                   "Gold price",
}

_REGIME_IMPACT: dict[str, str] = {
    "risk_on":     "growth and risk assets tend to benefit; defensive assets typically underperform",
    "risk_off":    "defensive assets and cash tend to benefit; risk assets face headwinds",
    "inflationary":"real assets and commodity-linked instruments are typically supported",
    "recessionary":"defensive assets are preferred; cyclical and growth assets face pressure",
    "crisis":      "all risk assets face elevated downside uncertainty; safe havens surge",
    "neutral":     "no dominant trend; factor weights remain at baseline levels",
}


def _classify_question(question: str, asset_symbol: str | None, portfolio_id: uuid.UUID | None) -> str:
    """Return one of: outlook | why | risks | factor_impact | portfolio_risk | market_regime."""
    q = question.lower()

    if portfolio_id or any(w in q for w in _PORTFOLIO_WORDS):
        return "portfolio_risk"

    if any(w in q for w in _REGIME_WORDS):
        return "market_regime"

    # "why" must come before "risks" because "why are risks high" should be "why"
    if q.split()[0] in _WHY_WORDS or any(f"why {'is' if True else ''}" in q for _ in [1]):
        if q.startswith("why") or "why is" in q or "why are" in q:
            return "why"

    if any(w in q for w in _RISK_WORDS):
        return "risks"

    if any(w in q for w in _FACTOR_WORDS):
        return "factor_impact"

    return "outlook"


def _extract_factor_key(question: str) -> str | None:
    """Find the first known factor key mentioned in the question."""
    q = question.lower()
    for fragment, key in _FACTOR_ALIASES:
        if fragment in q:
            return key
    return None


def _factor_label(key: str) -> str:
    return _FACTOR_LABELS.get(key, key.replace("_", " ").title())


# ── analyst context ───────────────────────────────────────────────────────────

@dataclass
class _Context:
    asset_symbol: str | None
    asset: Asset | None
    forecast: Forecast | None
    explanation: ForecastExplanation | None
    relations: list[FactorRelation]
    regime: MarketRegime | None
    portfolio_analysis: dict[str, Any] | None
    recent_events: list[dict[str, Any]] = field(default_factory=list)
    data_quality: dict[str, Any] | None = None
    review_summary: dict[str, Any] | None = None
    region_key: str = "global"
    question_type: str = "outlook"


# ── data fetching ─────────────────────────────────────────────────────────────

async def _fetch_context(
    session: AsyncSession,
    asset_symbol: str | None,
    portfolio_id: uuid.UUID | None,
    question_type: str,
    region_key: str = "global",
) -> _Context:
    asset: Asset | None = None
    forecast: Forecast | None = None
    explanation: ForecastExplanation | None = None
    relations: list[FactorRelation] = []
    portfolio_analysis: dict[str, Any] | None = None

    # Asset lookup.
    if asset_symbol:
        result = await session.execute(select(Asset).where(Asset.symbol == asset_symbol))
        asset = result.scalar_one_or_none()

    # Latest 7-day forecast.
    if asset_symbol:
        fc_result = await session.execute(
            select(Forecast)
            .where(Forecast.asset_symbol == asset_symbol, Forecast.horizon_days == 7)
            .order_by(Forecast.generated_at.desc())
            .limit(1)
        )
        forecast = fc_result.scalar_one_or_none()

    # Latest explanation for that forecast.
    if forecast:
        exp_result = await session.execute(
            select(ForecastExplanation).where(ForecastExplanation.forecast_id == forecast.id)
        )
        explanation = exp_result.scalar_one_or_none()

    # Factor relations (region-specific, fallback to global).
    if asset_symbol:
        from app.services.signals import fetch_factor_relations  # noqa: PLC0415
        raw_relations = await fetch_factor_relations(session, asset_symbol, region_key=region_key)
        relations = sorted(raw_relations, key=lambda r: float(r.weight), reverse=True)

    # Latest market regime.
    from app.services.regime_service import get_latest_regime  # noqa: PLC0415
    regime = await get_latest_regime(session)

    # Portfolio analysis.
    if portfolio_id:
        from app.services.portfolio_service import analyze_portfolio  # noqa: PLC0415
        portfolio_analysis = await analyze_portfolio(session, portfolio_id)

    # Recent market events (last 5 days, top 5 by impact) — never raises.
    from app.services.event_service import get_recent_events_for_asset  # noqa: PLC0415
    recent_events: list[dict[str, Any]] = []
    if asset_symbol:
        recent_events = await get_recent_events_for_asset(
            session, asset_symbol, days=5, limit=5
        )

    # Latest data quality check for the asset — never raises.
    data_quality: dict[str, Any] | None = None
    if asset_symbol:
        try:
            from app.services.data_quality_service import get_latest_quality_check  # noqa: PLC0415
            dq = await get_latest_quality_check(session, asset_symbol)
            if dq:
                data_quality = {
                    "freshness_score":    float(dq.freshness_score),
                    "completeness_score": float(dq.completeness_score),
                    "reliability_score":  float(dq.reliability_score),
                    "issues":             dq.issues,
                    "checked_at":         dq.checked_at.isoformat(),
                }
        except Exception:
            pass

    # Lightweight review summary (accuracy + lessons) — never raises.
    review_summary: dict[str, Any] | None = None
    try:
        from app.services.review_service import generate_review_summary  # noqa: PLC0415
        review_summary = await generate_review_summary(session, asset_symbol=asset_symbol)
    except Exception:
        pass

    return _Context(
        asset_symbol=asset_symbol,
        asset=asset,
        forecast=forecast,
        explanation=explanation,
        relations=relations,
        regime=regime,
        portfolio_analysis=portfolio_analysis,
        recent_events=recent_events,
        data_quality=data_quality,
        review_summary=review_summary,
        region_key=region_key,
        question_type=question_type,
    )


# ── text helpers ──────────────────────────────────────────────────────────────

def _direction_phrase(direction: str, probability: float) -> str:
    pct = int(probability * 100)
    word = {"up": "bullish", "down": "bearish", "neutral": "neutral"}.get(direction, direction)
    return f"{word} ({pct}% probability)"


def _confidence_phrase(confidence: float, breakdown: dict | None = None) -> str:
    pct = int(confidence * 100)
    if confidence >= 0.70:
        quality = "high"
    elif confidence >= 0.50:
        quality = "moderate"
    else:
        quality = "low"
    note = f"{pct}% ({quality})"
    if breakdown and confidence < 0.65:
        weakest = min(breakdown, key=breakdown.__getitem__)
        note += f" — weakest component: {weakest.replace('_', ' ')}"
    return note


def _regime_context(regime: MarketRegime | None) -> str:
    if regime is None:
        return "No market regime data available."
    pct = int(float(regime.confidence) * 100)
    impact = _REGIME_IMPACT.get(regime.regime_key, "")
    return (
        f"The current market regime is **{regime.label}** (confidence: {pct}%). "
        f"In this regime, {impact}."
    )


def _top_drivers(relations: list[FactorRelation], direction: str | None, n: int = 3) -> list[str]:
    """Return the top n drivers most aligned with the given direction."""
    if not relations:
        return ["No factor relations defined for this asset."]
    impact_map = {"positive": "bullish", "negative": "bearish", "mixed": "uncertain"}
    lines = []
    for rel in relations[:n]:
        impact = impact_map.get(rel.relationship_type, rel.relationship_type)
        lbl = _factor_label(rel.factor_key)
        lines.append(f"{lbl} — {impact} driver (weight: {float(rel.weight):.2f})")
    return lines


def _risk_lines(risks: list[dict]) -> list[str]:
    return [r.get("description", "") for r in risks if r.get("description")]


# ── answer builders ───────────────────────────────────────────────────────────

def _answer_outlook(ctx: _Context) -> str:
    sym = ctx.asset_symbol or "the asset"

    if ctx.asset is None:
        return f"Asset '{sym}' was not found in the system."

    if ctx.forecast is None:
        return (
            f"No 7-day forecast is available for **{sym}**. "
            f"Generate a forecast via POST /forecasts/generate first, "
            f"then re-ask this question."
        )

    fc = ctx.forecast
    direction = _direction_phrase(fc.direction, float(fc.probability))
    conf_note  = _confidence_phrase(float(fc.confidence), fc.confidence_breakdown)

    lines = [f"**{sym} 7-day outlook: {direction}**", f"Forecast confidence: {conf_note}", ""]

    if ctx.explanation:
        lines += [ctx.explanation.summary, ""]

    # Top drivers.
    lines.append("**Key drivers:**")
    for d in _top_drivers(ctx.relations, fc.direction):
        lines.append(f"  • {d}")
    lines.append("")

    # Regime context.
    lines.append(_regime_context(ctx.regime))

    return "\n".join(lines)


def _answer_why(ctx: _Context, question: str) -> str:
    sym = ctx.asset_symbol or "the asset"
    q = question.lower()

    if ctx.asset is None:
        return f"Asset '{sym}' was not found in the system."

    if ctx.forecast is None:
        return (
            f"No forecast data is available for **{sym}**. "
            f"Without a forecast, directional reasoning cannot be provided."
        )

    fc   = ctx.forecast
    exp  = ctx.explanation
    direction_word = {"up": "bullish", "down": "bearish", "neutral": "neutral"}.get(fc.direction, fc.direction)

    # Check if the question asks about a specific direction that contradicts the current forecast.
    asking_bearish = any(w in q for w in ["down", "bearish", "declining", "falling", "drop"])
    asking_bullish = any(w in q for w in ["up", "bullish", "rising", "rally", "increase"])

    lines = []

    if asking_bearish and fc.direction != "down":
        lines.append(
            f"**Note:** The current forecast for **{sym}** is actually {direction_word}, "
            f"not bearish. Explaining the current {direction_word} signal instead."
        )
        lines.append("")
    elif asking_bullish and fc.direction != "up":
        lines.append(
            f"**Note:** The current forecast for **{sym}** is actually {direction_word}, "
            f"not bullish. Explaining the current {direction_word} signal instead."
        )
        lines.append("")

    lines.append(f"**Why is {sym} forecast as {direction_word}?**")
    lines.append("")

    if exp:
        lines.append(exp.summary)
        lines.append("")

        # Group drivers by impact.
        bullish = [r for r in ctx.relations if r.relationship_type == "positive"]
        bearish = [r for r in ctx.relations if r.relationship_type == "negative"]

        if fc.direction == "up" and bullish:
            lines.append("**Bullish drivers:**")
            for r in bullish[:3]:
                lines.append(f"  • {_factor_label(r.factor_key)} (weight: {float(r.weight):.2f})")
            if bearish:
                lines.append(f"  • Structural headwinds from {_factor_label(bearish[0].factor_key)} "
                             f"are present but outweighed by positive momentum.")
        elif fc.direction == "down" and bearish:
            lines.append("**Bearish drivers:**")
            for r in bearish[:3]:
                lines.append(f"  • {_factor_label(r.factor_key)} (weight: {float(r.weight):.2f})")
            if bullish:
                lines.append(f"  • Some positive influence from {_factor_label(bullish[0].factor_key)}, "
                             f"but not enough to offset the bearish factors.")
        else:
            lines.append("**Drivers (mixed signals):**")
            for d in _top_drivers(ctx.relations, fc.direction):
                lines.append(f"  • {d}")
    else:
        lines.append("No detailed explanation is stored for this forecast.")
        lines.append("")
        lines.append("**Known drivers:**")
        for d in _top_drivers(ctx.relations, fc.direction):
            lines.append(f"  • {d}")

    lines.append("")
    lines.append(_regime_context(ctx.regime))
    return "\n".join(lines)


def _answer_risks(ctx: _Context) -> str:
    sym = ctx.asset_symbol or "the asset"

    if ctx.asset is None:
        return f"Asset '{sym}' was not found in the system."

    if ctx.forecast is None:
        return (
            f"No forecast data is available for **{sym}**. "
            f"Risk analysis requires an existing forecast."
        )

    fc  = ctx.forecast
    exp = ctx.explanation
    lines = [f"**Main risks for {sym}:**", ""]

    # Risks from explanation.
    risk_items = exp.risks if exp else []
    if risk_items:
        for r in risk_items:
            level = r.get("level", "").upper()
            desc  = r.get("description", "")
            lines.append(f"  • [{level}] {desc}")
    else:
        lines.append("  • No specific risk flags were generated for the latest forecast.")

    lines.append("")

    # Confidence context.
    conf_pct = int(float(fc.confidence) * 100)
    if fc.confidence_breakdown:
        weak = sorted(
            [(k, v) for k, v in fc.confidence_breakdown.items()],
            key=lambda x: x[1],
        )[:2]
        weak_labels = [k.replace("_", " ") for k, _ in weak]
        lines.append(
            f"**Forecast confidence:** {conf_pct}% — "
            f"limited by {weak_labels[0]}"
            + (f" and {weak_labels[1]}" if len(weak_labels) > 1 else "")
            + "."
        )
    else:
        lines.append(f"**Forecast confidence:** {conf_pct}%")

    lines.append("")
    lines.append(_regime_context(ctx.regime))
    return "\n".join(lines)


def _answer_factor_impact(ctx: _Context, question: str) -> str:
    sym = ctx.asset_symbol or "the asset"

    if ctx.asset is None:
        return f"Asset '{sym}' was not found in the system."

    factor_key = _extract_factor_key(question)

    if factor_key is None:
        # No specific factor found — list all relations.
        if not ctx.relations:
            return f"No factor relations are defined for **{sym}**."
        lines = [f"**Factors affecting {sym}:**", ""]
        impact_map = {"positive": "bullish", "negative": "bearish", "mixed": "uncertain"}
        for rel in ctx.relations:
            impact = impact_map.get(rel.relationship_type, rel.relationship_type)
            lines.append(
                f"  • **{_factor_label(rel.factor_key)}** — {impact} driver "
                f"(weight: {float(rel.weight):.2f})"
            )
        lines.append("")
        lines.append(_regime_context(ctx.regime))
        return "\n".join(lines)

    # Specific factor requested.
    f_label = _factor_label(factor_key)
    rel = next((r for r in ctx.relations if r.factor_key == factor_key), None)

    if rel is None:
        lines = [
            f"**{f_label}** has no defined relationship with **{sym}** in the factor library.",
            "",
            f"Factors that do affect {sym}:",
        ]
        for r in ctx.relations[:5]:
            lines.append(f"  • {_factor_label(r.factor_key)} ({r.relationship_type})")
        return "\n".join(lines)

    impact_map = {"positive": "bullish", "negative": "bearish", "mixed": "mixed/uncertain"}
    impact = impact_map.get(rel.relationship_type, rel.relationship_type)

    lines = [
        f"**{f_label} → {sym}:**",
        "",
        f"  • Relationship: **{impact}** (weight: {float(rel.weight):.2f})",
    ]
    if rel.description:
        lines.append(f"  • {rel.description}")
    if rel.lag_days and rel.lag_days > 0:
        lines.append(f"  • Typical lag: {rel.lag_days} days before the effect is felt.")
    lines.append("")

    # Regime modifier.
    if ctx.regime:
        from app.services.prediction import _REGIME_WEIGHT_MULTIPLIERS  # noqa: PLC0415
        mult = _REGIME_WEIGHT_MULTIPLIERS.get(ctx.regime.regime_key, {}).get(factor_key, 1.0)
        if mult > 1.05:
            lines.append(
                f"In the current **{ctx.regime.label}** regime, this relationship is "
                f"amplified (weight multiplier: ×{mult:.2f})."
            )
        elif mult < 0.95:
            lines.append(
                f"In the current **{ctx.regime.label}** regime, this relationship is "
                f"dampened (weight multiplier: ×{mult:.2f})."
            )

    lines.append("")
    if ctx.forecast:
        direction = _direction_phrase(ctx.forecast.direction, float(ctx.forecast.probability))
        lines.append(f"Current {sym} 7-day forecast: {direction}")

    return "\n".join(lines)


def _answer_portfolio_risk(ctx: _Context) -> str:
    pa = ctx.portfolio_analysis
    if pa is None:
        return (
            "No portfolio analysis available. Either the portfolio_id is invalid, "
            "the portfolio has no positions, or portfolio data could not be loaded."
        )

    total   = pa.get("total_value")
    risk    = pa.get("overall_risk", "unknown").upper()
    drivers = pa.get("risk_drivers", [])
    name    = pa.get("portfolio_name", "your portfolio")
    positions = pa.get("positions", [])

    lines = [
        f"**Portfolio risk analysis: {name}**",
        "",
        f"  • Overall risk level: **{risk}**",
        f"  • Total value: {'${:,.2f}'.format(total) if total else 'unavailable (missing price data)'}",
        "",
    ]

    if drivers:
        lines.append("**Risk drivers:**")
        for d in drivers:
            lines.append(f"  • {d}")
        lines.append("")

    if positions:
        lines.append("**Positions:**")
        for p in positions:
            sym  = p["asset_symbol"]
            val  = p.get("value")
            wt   = p.get("weight")
            rl   = p.get("risk_level", "?")
            fc   = p.get("forecast")
            val_str = f"${val:,.0f}" if val else "n/a"
            wt_str  = f"{wt * 100:.1f}%" if wt else "n/a"
            fc_str  = f"{fc['direction']} ({int(fc['probability']*100)}%)" if fc else "no forecast"
            lines.append(f"  • **{sym}** — value: {val_str}, weight: {wt_str}, risk: {rl}, forecast: {fc_str}")

    lines.append("")
    lines.append(_regime_context(ctx.regime))
    return "\n".join(lines)


def _answer_market_regime(ctx: _Context) -> str:
    if ctx.regime is None:
        return (
            "No market regime has been detected yet. "
            "Run POST /market-regimes/detect to analyse the current environment."
        )

    r = ctx.regime
    pct = int(float(r.confidence) * 100)
    impact = _REGIME_IMPACT.get(r.regime_key, "")

    lines = [
        f"**Current market regime: {r.label}** (confidence: {pct}%)",
        "",
        r.description,
        "",
        f"In this regime, {impact}.",
    ]

    if ctx.asset_symbol and ctx.forecast:
        direction = _direction_phrase(ctx.forecast.direction, float(ctx.forecast.probability))
        lines += [
            "",
            f"For **{ctx.asset_symbol}**, the current 7-day forecast is {direction}.",
        ]

    return "\n".join(lines)


# ── sources serialisation ─────────────────────────────────────────────────────

def _build_sources(ctx: _Context) -> dict[str, Any]:
    forecast_out = None
    if ctx.forecast:
        fc = ctx.forecast
        forecast_out = {
            "direction":            fc.direction,
            "probability":          float(fc.probability),
            "confidence":           float(fc.confidence),
            "confidence_breakdown": fc.confidence_breakdown,
            "horizon_days":         fc.horizon_days,
            "generated_at":         fc.generated_at.isoformat(),
        }

    explanation_out = None
    if ctx.explanation:
        exp = ctx.explanation
        explanation_out = {
            "summary":          exp.summary,
            "key_drivers":      exp.key_drivers,
            "risks":            exp.risks,
            "confidence_notes": exp.confidence_notes,
        }

    regime_out = None
    if ctx.regime:
        r = ctx.regime
        regime_out = {
            "regime_key":  r.regime_key,
            "label":       r.label,
            "description": r.description,
            "confidence":  float(r.confidence),
        }

    relations_out = [
        {
            "factor_key":        r.factor_key,
            "relationship_type": r.relationship_type,
            "weight":            float(r.weight),
            "description":       r.description,
        }
        for r in ctx.relations
    ]

    # Compact review summary for analyst context (avoid sending full calibration array).
    review_out: dict[str, Any] | None = None
    if ctx.review_summary:
        rs = ctx.review_summary
        review_out = {
            "total_forecasts_reviewed": rs.get("total_forecasts_reviewed"),
            "direction_accuracy":       rs.get("direction_accuracy"),
            "common_mistakes":          rs.get("common_mistakes", [])[:3],
            "lessons":                  rs.get("lessons", [])[:3],
            "notes_due_for_review":     len(rs.get("notes_due_for_review", [])),
        }

    return {
        "forecast":           forecast_out,
        "explanation":        explanation_out,
        "market_regime":      regime_out,
        "factor_relations":   relations_out,
        "portfolio_analysis": ctx.portfolio_analysis,
        "recent_events":      ctx.recent_events,
        "data_quality":       ctx.data_quality,
        "review_summary":     review_out,
    }


# ── follow-up suggestions ─────────────────────────────────────────────────────

def _suggest_followups(
    q_type: str,
    ctx: _Context,
) -> list[str]:
    sym = ctx.asset_symbol
    regime_label = ctx.regime.label if ctx.regime else "the market"
    direction = ctx.forecast.direction if ctx.forecast else None

    if q_type == "outlook":
        followups = [
            f"What are the main risks for {sym}?" if sym else "What are the current market risks?",
            f"Why is {sym} forecast as {direction}?" if (sym and direction) else "What is driving the current forecast?",
        ]
        if ctx.relations:
            top_factor = _factor_label(ctx.relations[0].factor_key)
            followups.append(f"How does {top_factor} affect {sym}?" if sym else f"What factors are most important?")

    elif q_type == "why":
        followups = [
            f"What is the {sym} outlook?" if sym else "What is the market outlook?",
            f"What are the key risks for {sym}?" if sym else "What are the key market risks?",
        ]
        if ctx.relations and len(ctx.relations) > 1:
            second = _factor_label(ctx.relations[1].factor_key)
            followups.append(f"How does {second} affect {sym}?" if sym else "What factors are driving this?")

    elif q_type == "risks":
        followups = [
            f"What is the overall outlook for {sym}?" if sym else "What is the market outlook?",
            f"Why is {sym} {direction}?" if (sym and direction and direction != "neutral") else "What is driving the current forecast?",
            f"What factors are most bearish for {sym}?" if sym else "What factors present the most risk?",
        ]

    elif q_type == "factor_impact":
        followups = [
            f"What is the {sym} outlook?" if sym else "What is the market outlook?",
            f"What are the main risks for {sym}?" if sym else "What are the current risks?",
            f"What other factors affect {sym}?" if sym else "What are the key market factors?",
        ]

    elif q_type == "portfolio_risk":
        assets_in_portfolio = [p["asset_symbol"] for p in (ctx.portfolio_analysis or {}).get("positions", [])[:2]]
        followups = [
            f"What is the outlook for {assets_in_portfolio[0]}?" if assets_in_portfolio else "What is the market outlook?",
            f"What is the current market regime?",
            f"What factors are driving risk in my portfolio?",
        ]

    elif q_type == "market_regime":
        followups = [
            f"What is the outlook for BTC in the {regime_label} regime?",
            f"What assets benefit from the {regime_label} regime?",
            f"What are the main market risks right now?",
        ]

    else:
        followups = [
            "What is the current market regime?",
            "What is the outlook for BTC?",
            "What are the main market risks?",
        ]

    return followups[:3]


# ── public entry point ────────────────────────────────────────────────────────

async def answer_question(
    session: AsyncSession,
    request: AnalystRequest,
) -> dict[str, Any]:
    """
    Route the question, fetch data, build the answer, return the full response dict.
    Raises ValueError if the asset_symbol is provided but does not exist in the DB.
    """
    symbol = request.asset_symbol

    q_type = _classify_question(request.question, symbol, request.portfolio_id)
    logger.info(
        "[analyst] question_type=%s  asset=%s  region=%s  portfolio=%s  q=%r",
        q_type, symbol, request.region_key, request.portfolio_id, request.question[:80],
    )

    ctx = await _fetch_context(session, symbol, request.portfolio_id, q_type, region_key=request.region_key)

    # Hard 404: caller provided an asset symbol that doesn't exist.
    if symbol and ctx.asset is None:
        raise ValueError(f"Asset '{symbol}' not found.")

    # Build the deterministic answer (always computed — used as fallback).
    if q_type == "outlook":
        deterministic = _answer_outlook(ctx)
    elif q_type == "why":
        deterministic = _answer_why(ctx, request.question)
    elif q_type == "risks":
        deterministic = _answer_risks(ctx)
    elif q_type == "factor_impact":
        deterministic = _answer_factor_impact(ctx, request.question)
    elif q_type == "portfolio_risk":
        deterministic = _answer_portfolio_risk(ctx)
    elif q_type == "market_regime":
        deterministic = _answer_market_regime(ctx)
    else:
        deterministic = _answer_outlook(ctx)

    sources = _build_sources(ctx)
    followups = _suggest_followups(q_type, ctx)

    # ── GPT layer (optional, with fallback) ───────────────────────────────────
    answer = deterministic
    ai_mode = "fallback"

    # Conviction + narrative + regime transition (best-effort enrichment).
    conviction: dict | None = None
    narrative: dict | None = None
    regime_transition: dict | None = None
    if symbol:
        try:
            from app.services.conviction_service import build_conviction_score  # noqa: PLC0415
            conviction = await build_conviction_score(session, symbol, horizon_days=7)
        except Exception:
            logger.debug("[analyst] conviction enrichment failed", exc_info=True)
        try:
            from app.services.narrative_service import build_market_narrative  # noqa: PLC0415
            narrative = await build_market_narrative(session, symbol)
            regime_transition = (narrative or {}).get("regime_transition")
        except Exception:
            logger.debug("[analyst] narrative enrichment failed", exc_info=True)

    from app.config import settings as _settings  # noqa: PLC0415
    if _settings.OPENAI_ENABLED and _settings.OPENAI_API_KEY:
        gpt_context = {
            "asset_symbol": ctx.asset_symbol,
            "question_type": q_type,
            "conviction": conviction,
            "market_narrative": narrative,
            "regime_transition": regime_transition,
            **sources,
        }
        try:
            from app.services.openai_service import gpt_answer  # noqa: PLC0415
            gpt_text = await gpt_answer(request.question, gpt_context)
            if gpt_text:
                answer = gpt_text
                ai_mode = "gpt"
            else:
                logger.warning("[analyst] gpt returned empty text, using fallback")
        except Exception as exc:
            logger.warning("[analyst] gpt failed (%s), using deterministic fallback", type(exc).__name__)

    if conviction is not None:
        sources["conviction"] = conviction
    if narrative is not None:
        sources["market_narrative"] = narrative
    if regime_transition is not None:
        sources["regime_transition"] = regime_transition

    return {
        "question":            request.question,
        "question_type":       q_type,
        "answer":              answer,
        "sources":             sources,
        "suggested_followups": followups,
        "ai_mode":             ai_mode,
    }
