"""
Review loop and learning system service.

Analyses historical forecast evaluations and decision notes to surface
common mistakes, calibration patterns, and actionable lessons.

All output is deterministic — no LLM, no hallucinations.
Empty results are returned gracefully when no data exists.
"""

from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.decision_note import DecisionNote
from app.models.forecast_evaluation import ForecastEvaluation


# ── confidence buckets ────────────────────────────────────────────────────────

_CONFIDENCE_BUCKETS: list[tuple[float, float, str]] = [
    (0.0,  0.50, "< 50%"),
    (0.50, 0.60, "50–60%"),
    (0.60, 0.70, "60–70%"),
    (0.70, 0.80, "70–80%"),
    (0.80, 1.01, "≥ 80%"),
]


# ── public: accuracy vs confidence ───────────────────────────────────────────

async def get_accuracy_vs_confidence(
    session: AsyncSession,
    asset_symbol: str | None = None,
) -> list[dict[str, Any]]:
    """Return bucketed forecast accuracy by confidence level."""
    stmt = select(ForecastEvaluation).where(
        ForecastEvaluation.direction_correct.isnot(None)
    )
    if asset_symbol:
        stmt = stmt.where(ForecastEvaluation.asset_symbol == asset_symbol)

    result = await session.execute(stmt)
    evals = result.scalars().all()

    buckets = []
    for lo, hi, label in _CONFIDENCE_BUCKETS:
        bucket_evals = [e for e in evals if lo <= float(e.confidence) < hi]
        count = len(bucket_evals)
        if count == 0:
            buckets.append({"confidence_range": label, "count": 0, "accuracy": None})
            continue
        correct = sum(1 for e in bucket_evals if e.direction_correct)
        buckets.append({
            "confidence_range": label,
            "count":            count,
            "accuracy":         round(correct / count, 4),
        })

    return buckets


# ── public: mistakes ──────────────────────────────────────────────────────────

async def get_mistakes(
    session: AsyncSession,
    asset_symbol: str | None = None,
    limit: int = 50,
) -> list[dict[str, Any]]:
    """
    Return high-confidence wrong forecasts and decision notes tagged as mistakes.
    """
    mistakes: list[dict[str, Any]] = []

    # High-confidence wrong forecasts (confidence >= 0.70, direction_correct = False).
    eval_stmt = (
        select(ForecastEvaluation)
        .where(
            ForecastEvaluation.direction_correct == False,  # noqa: E712
            ForecastEvaluation.confidence >= 0.70,
        )
        .order_by(ForecastEvaluation.evaluated_at.desc())
        .limit(limit)
    )
    if asset_symbol:
        eval_stmt = eval_stmt.where(ForecastEvaluation.asset_symbol == asset_symbol)

    eval_result = await session.execute(eval_stmt)
    for ev in eval_result.scalars().all():
        mistakes.append({
            "source":             "forecast_evaluation",
            "asset_symbol":       ev.asset_symbol,
            "horizon_days":       ev.horizon_days,
            "forecast_direction": ev.forecast_direction,
            "actual_direction":   ev.actual_direction,
            "confidence":         float(ev.confidence),
            "probability":        float(ev.probability),
            "evaluated_at":       ev.evaluated_at.isoformat(),
            "description": (
                f"High-confidence {ev.forecast_direction} forecast for {ev.asset_symbol} "
                f"({int(float(ev.confidence) * 100)}% confidence) was incorrect — "
                f"actual direction was {ev.actual_direction}."
            ),
        })

    # Decision notes with note_type = "mistake".
    note_stmt = (
        select(DecisionNote)
        .where(DecisionNote.note_type == "mistake")
        .order_by(DecisionNote.created_at.desc())
        .limit(limit)
    )
    if asset_symbol:
        note_stmt = note_stmt.where(DecisionNote.asset_symbol == asset_symbol)

    note_result = await session.execute(note_stmt)
    for note in note_result.scalars().all():
        mistakes.append({
            "source":       "decision_note",
            "note_id":      str(note.id),
            "asset_symbol": note.asset_symbol,
            "title":        note.title,
            "content":      (note.content[:300] if note.content else ""),
            "tags":         note.tags or [],
            "created_at":   note.created_at.isoformat(),
            "description":  f"Logged mistake: {note.title}",
        })

    # Sort combined list most-recent first and cap at limit.
    return sorted(
        mistakes,
        key=lambda m: m.get("evaluated_at") or m.get("created_at") or "",
        reverse=True,
    )[:limit]


# ── pattern detection ─────────────────────────────────────────────────────────

def _detect_patterns(evals: list) -> list[dict[str, Any]]:
    """Detect systematic mistake patterns from evaluated forecasts."""
    completed = [e for e in evals if e.direction_correct is not None]
    if not completed:
        return []

    wrong = [e for e in completed if not e.direction_correct]
    patterns: list[dict[str, Any]] = []

    # High-confidence wrong.
    hc_wrong = [e for e in wrong if float(e.confidence) >= 0.70]
    if hc_wrong:
        patterns.append({
            "type":  "high_confidence_wrong",
            "count": len(hc_wrong),
            "description": (
                f"{len(hc_wrong)} forecast(s) had confidence ≥70% but were incorrect. "
                "High confidence does not guarantee accuracy — review confidence calibration."
            ),
        })

    # Bullish bias.
    bullish_total = [e for e in completed if e.forecast_direction == "up"]
    bullish_wrong = [e for e in wrong   if e.forecast_direction == "up"]
    if len(bullish_total) >= 3 and len(bullish_wrong) / len(bullish_total) > 0.55:
        patterns.append({
            "type":  "bullish_bias",
            "count": len(bullish_wrong),
            "description": (
                f"Bullish forecasts were wrong {len(bullish_wrong)}/{len(bullish_total)} times "
                f"({int(len(bullish_wrong) / len(bullish_total) * 100)}%). "
                "There may be a systematic upside bias in the model."
            ),
        })

    # Bearish bias.
    bearish_total = [e for e in completed if e.forecast_direction == "down"]
    bearish_wrong = [e for e in wrong   if e.forecast_direction == "down"]
    if len(bearish_total) >= 3 and len(bearish_wrong) / len(bearish_total) > 0.55:
        patterns.append({
            "type":  "bearish_bias",
            "count": len(bearish_wrong),
            "description": (
                f"Bearish forecasts were wrong {len(bearish_wrong)}/{len(bearish_total)} times "
                f"({int(len(bearish_wrong) / len(bearish_total) * 100)}%). "
                "There may be a systematic downside bias in the model."
            ),
        })

    # Short-horizon misses (7d).
    short_total = [e for e in completed if e.horizon_days == 7]
    short_wrong = [e for e in wrong     if e.horizon_days == 7]
    if len(short_total) >= 5 and len(short_wrong) / len(short_total) > 0.55:
        patterns.append({
            "type":  "short_horizon_miss",
            "count": len(short_wrong),
            "description": (
                f"7-day forecasts were wrong {len(short_wrong)}/{len(short_total)} times. "
                "Short-term forecasts are particularly susceptible to noise and sudden events."
            ),
        })

    return patterns


def _generate_lessons(
    total: int,
    accuracy: float | None,
    patterns: list[dict],
    calibration: list[dict],
) -> list[str]:
    """Generate deterministic, data-driven lessons. No hallucinations."""
    if total == 0:
        return [
            "No evaluated forecasts found. "
            "Generate forecasts and allow evaluation windows to pass before reviewing."
        ]

    lessons: list[str] = []

    if accuracy is not None:
        if accuracy >= 0.65:
            lessons.append(
                f"Overall direction accuracy is {int(accuracy * 100)}% — above the 65% threshold "
                "for meaningful edge. Continue monitoring for regime changes."
            )
        elif accuracy >= 0.50:
            lessons.append(
                f"Overall direction accuracy is {int(accuracy * 100)}% — near the no-skill baseline. "
                "Review factor weights and recent regime conditions to improve signal quality."
            )
        else:
            lessons.append(
                f"Overall direction accuracy is {int(accuracy * 100)}% — below the no-skill baseline. "
                "Review data quality, factor relations, and regime detection."
            )

    for p in patterns:
        if p["type"] == "high_confidence_wrong":
            lessons.append(
                f"High-confidence errors detected ({p['count']} case(s)). "
                "Consider lowering the confidence ceiling or adding a contrarian check "
                "when component disagreement is low."
            )
        elif p["type"] in ("bullish_bias", "bearish_bias"):
            direction = "bullish" if p["type"] == "bullish_bias" else "bearish"
            lessons.append(
                f"Systematic {direction} bias detected. "
                "Review factor relationship signs and regime multipliers for one-sided skew."
            )
        elif p["type"] == "short_horizon_miss":
            lessons.append(
                "7-day forecasts are underperforming. "
                "Consider reducing weight on noisy short-term signals or "
                "widening the direction threshold."
            )

    # Calibration insight — flag overconfident buckets.
    for b in calibration:
        if b["confidence_range"] in ("70–80%", "≥ 80%") and b["count"] >= 3:
            if b["accuracy"] is not None and b["accuracy"] < 0.55:
                lessons.append(
                    f"Forecasts in the {b['confidence_range']} confidence range have only "
                    f"{int(b['accuracy'] * 100)}% accuracy ({b['count']} samples). "
                    "These forecasts may be overconfident."
                )

    return lessons if lessons else [
        "Insufficient data to derive lessons. "
        "Continue accumulating evaluated forecasts."
    ]


# ── public: review summary ────────────────────────────────────────────────────

async def generate_review_summary(
    session: AsyncSession,
    asset_symbol: str | None = None,
) -> dict[str, Any]:
    """
    Combine forecast evaluations, decision notes, and calibration data into
    a structured review summary. All analysis is deterministic.
    """
    now = datetime.now(tz=timezone.utc)

    # Evaluated forecasts.
    eval_stmt = (
        select(ForecastEvaluation)
        .where(ForecastEvaluation.direction_correct.isnot(None))
        .order_by(ForecastEvaluation.evaluated_at.desc())
    )
    if asset_symbol:
        eval_stmt = eval_stmt.where(ForecastEvaluation.asset_symbol == asset_symbol)

    eval_result = await session.execute(eval_stmt)
    evals = list(eval_result.scalars().all())

    total = len(evals)
    direction_accuracy: float | None = None
    if total > 0:
        correct = sum(1 for e in evals if e.direction_correct)
        direction_accuracy = round(correct / total, 4)

    # Per-horizon accuracy breakdown.
    horizon_accuracy: list[dict] = []
    for h in (7, 30, 90):
        h_evals = [e for e in evals if e.horizon_days == h]
        if not h_evals:
            continue
        h_correct = sum(1 for e in h_evals if e.direction_correct)
        horizon_accuracy.append({
            "horizon_days": h,
            "count":        len(h_evals),
            "accuracy":     round(h_correct / len(h_evals), 4),
        })

    calibration = await get_accuracy_vs_confidence(session, asset_symbol)
    patterns = _detect_patterns(evals)
    lessons = _generate_lessons(total, direction_accuracy, patterns, calibration)

    # Decision notes due for review.
    note_stmt = (
        select(DecisionNote)
        .where(
            DecisionNote.review_at.isnot(None),
            DecisionNote.review_at <= now,
        )
        .order_by(DecisionNote.review_at.asc())
        .limit(10)
    )
    if asset_symbol:
        note_stmt = note_stmt.where(DecisionNote.asset_symbol == asset_symbol)

    note_result = await session.execute(note_stmt)
    notes_due = [
        {
            "id":           str(n.id),
            "note_type":    n.note_type,
            "title":        n.title,
            "asset_symbol": n.asset_symbol,
            "review_at":    n.review_at.isoformat() if n.review_at else None,
            "tags":         n.tags or [],
        }
        for n in note_result.scalars().all()
    ]

    return {
        "asset_symbol":             asset_symbol,
        "total_forecasts_reviewed": total,
        "direction_accuracy":       direction_accuracy,
        "horizon_accuracy":         horizon_accuracy,
        "common_mistakes":          patterns,
        "lessons":                  lessons,
        "calibration":              calibration,
        "notes_due_for_review":     notes_due,
        "generated_at":             now.isoformat(),
    }
