import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import CheckConstraint, DateTime, Numeric, Text, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base

VALID_REGIME_KEYS = frozenset({
    "risk_on", "risk_off", "inflationary", "recessionary", "crisis", "neutral",
})

_REGIME_LABELS = {
    "risk_on":      "Risk-On",
    "risk_off":     "Risk-Off",
    "inflationary": "Inflationary",
    "recessionary": "Recessionary",
    "crisis":       "Crisis",
    "neutral":      "Neutral",
}

_REGIME_DESCRIPTIONS = {
    "risk_on": (
        "Positive equity momentum, low volatility, and supportive sentiment indicate "
        "a risk-on environment. Investors are moving into growth and risk assets."
    ),
    "risk_off": (
        "Negative equity momentum and flight-to-safety flows into gold and bonds "
        "indicate a risk-off environment. Defensive positioning is favoured."
    ),
    "inflationary": (
        "Elevated inflation, rising commodity prices, and increasing bond yields "
        "signal an inflationary regime. Real assets and commodity exporters are supported."
    ),
    "recessionary": (
        "Weakening growth data, rising unemployment, and deteriorating earnings "
        "signal a recessionary risk environment. Defensive assets are preferred."
    ),
    "crisis": (
        "Sharp equity drawdowns, surging volatility, and safe-haven demand indicate "
        "a crisis regime. Uncertainty is extremely elevated; all forecasts carry "
        "heightened downside risk."
    ),
    "neutral": (
        "Mixed or insufficient signals. No dominant regime trend is detectable; "
        "factor weights remain at baseline levels."
    ),
}


def regime_label(key: str) -> str:
    return _REGIME_LABELS.get(key, key)


def regime_description(key: str) -> str:
    return _REGIME_DESCRIPTIONS.get(key, "")


class MarketRegime(Base):
    __tablename__ = "market_regimes"
    __table_args__ = (
        CheckConstraint(
            "regime_key IN ('risk_on','risk_off','inflationary','recessionary','crisis','neutral')",
            name="ck_market_regimes_regime_key",
        ),
        CheckConstraint("confidence >= 0 AND confidence <= 1", name="ck_market_regimes_confidence"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    regime_key: Mapped[str] = mapped_column(Text, nullable=False, index=True)
    label: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    detected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False, index=True)
    confidence: Mapped[Decimal] = mapped_column(Numeric(5, 4), nullable=False)
    signals: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
