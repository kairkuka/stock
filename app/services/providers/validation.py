"""Data validation, gap detection, and per-run ingestion result tracking.

validate_ohlcv()  — call before any upsert_prices()
validate_macro()  — call before any upsert_macro()
IngestionResult   — accumulate per-asset outcomes; log a structured summary
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import date
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from app.services.providers.base import MacroRow, OHLCVRow

logger = logging.getLogger(__name__)

# Calendar-day gap above which a WARNING is emitted.
# 3-day Fri→Mon gaps are normal; 4+ days are suspicious (long holiday, missing data).
MAX_GAP_DAYS = 3

# Fraction of rows dropped by validation above which confidence drops to PARTIAL.
_PARTIAL_THRESHOLD = 0.20

# Source confidence constants
CONFIDENCE_PRIMARY  = 1.0   # data came from primary provider (TwelveData, FRED, CoinGecko)
CONFIDENCE_FALLBACK = 0.7   # fallback provider was used
CONFIDENCE_PARTIAL  = 0.5   # >20% of rows were dropped by validation


# ── IngestionResult ───────────────────────────────────────────────────────────

@dataclass
class IngestionResult:
    """Tracks per-asset outcomes for one ingestion run."""
    service: str
    attempted:      list[str]        = field(default_factory=list)
    succeeded:      list[str]        = field(default_factory=list)
    failed:         list[str]        = field(default_factory=list)
    provider_used:  dict[str, str]   = field(default_factory=dict)   # symbol → provider
    confidence:     dict[str, float] = field(default_factory=dict)   # symbol → 0.5/0.7/1.0
    rows_by_symbol: dict[str, int]   = field(default_factory=dict)

    def record_success(
        self,
        symbol: str,
        provider: str,
        confidence: float,
        rows: int,
    ) -> None:
        self.succeeded.append(symbol)
        self.provider_used[symbol] = provider
        self.confidence[symbol] = confidence
        self.rows_by_symbol[symbol] = rows

    def record_failure(self, symbol: str) -> None:
        self.failed.append(symbol)

    def log_summary(self, log: logging.Logger) -> None:
        parts = [
            f"{sym}:{self.provider_used[sym]}(conf={self.confidence[sym]:.1f} "
            f"rows={self.rows_by_symbol[sym]})"
            for sym in self.succeeded
        ]
        log.info(
            "[%s] attempted=%d  succeeded=%d  failed=%d | %s",
            self.service,
            len(self.attempted),
            len(self.succeeded),
            len(self.failed),
            "  ".join(parts) if parts else "—",
        )
        if self.failed:
            log.error("[%s] failed assets: %s", self.service, ", ".join(self.failed))


# ── OHLCV validation ──────────────────────────────────────────────────────────

def validate_ohlcv(rows: list["OHLCVRow"], symbol: str) -> list["OHLCVRow"]:
    """Clean OHLCV rows before DB insert.

    Steps (in order):
    1. Drop rows where close is None or zero.
    2. Drop rows where high < low (clearly corrupted tick).
    3. Deduplicate by date — last occurrence wins (consistent with CoinGecko
       intraday-candle merge behaviour).
    4. Sort ascending by date.
    5. Warn on any calendar-day gap > MAX_GAP_DAYS.
    """
    if not rows:
        return rows

    original_n = len(rows)
    seen: dict[str, "OHLCVRow"] = {}
    dropped = 0

    for row in rows:
        close = row.get("close")
        if not close or close == 0:
            dropped += 1
            logger.debug("[validate] %s %s: close null/zero — dropped", symbol, row.get("date"))
            continue

        high = row.get("high") or 0.0
        low  = row.get("low")  or 0.0
        if high < low:
            dropped += 1
            logger.warning(
                "[validate] %s %s: high %.4f < low %.4f — dropped",
                symbol, row.get("date"), high, low,
            )
            continue

        seen[row["date"]] = row  # last value wins for duplicate dates

    if dropped:
        logger.info("[validate] %s: dropped %d / %d rows", symbol, dropped, original_n)

    cleaned = sorted(seen.values(), key=lambda r: r["date"])
    _detect_gaps(cleaned, symbol)
    return cleaned


def validate_macro(rows: list["MacroRow"], factor_key: str) -> list["MacroRow"]:
    """Remove duplicate dates and rows with missing/invalid values."""
    if not rows:
        return rows

    original_n = len(rows)
    seen: dict[str, "MacroRow"] = {}
    dropped = 0

    for row in rows:
        val = row.get("value")
        if val is None:
            dropped += 1
            continue
        seen[row["date"]] = row

    if dropped:
        logger.info("[validate] %s: dropped %d / %d macro rows", factor_key, dropped, original_n)

    cleaned = sorted(seen.values(), key=lambda r: r["date"])
    _detect_gaps(cleaned, factor_key)
    return cleaned


# ── Confidence ────────────────────────────────────────────────────────────────

def compute_confidence(
    provider_name: str,
    original_n: int,
    cleaned_n: int,
) -> float:
    """Assign source confidence based on provider priority and data quality.

    primary providers  → 1.0  (TwelveData, FRED, CoinGecko, Frankfurter)
    fallback providers → 0.7  (Alpha Vantage, FOMC static)
    >20% rows dropped  → 0.5  (regardless of provider)
    """
    _FALLBACK_PROVIDERS = frozenset({"alpha_vantage", "fomc"})
    base = CONFIDENCE_FALLBACK if provider_name in _FALLBACK_PROVIDERS else CONFIDENCE_PRIMARY

    if original_n > 0 and (1.0 - cleaned_n / original_n) > _PARTIAL_THRESHOLD:
        return CONFIDENCE_PARTIAL

    return base


# ── Internal helpers ──────────────────────────────────────────────────────────

def _detect_gaps(rows: list, symbol: str) -> None:
    """Emit a WARNING for any gap between consecutive dates > MAX_GAP_DAYS."""
    for i in range(1, len(rows)):
        prev_d = date.fromisoformat(rows[i - 1]["date"])
        curr_d = date.fromisoformat(rows[i]["date"])
        gap = (curr_d - prev_d).days
        if gap > MAX_GAP_DAYS:
            logger.warning(
                "[gap] %s: %d-day gap between %s and %s",
                symbol, gap, rows[i - 1]["date"], rows[i]["date"],
            )
