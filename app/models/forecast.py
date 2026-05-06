import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Integer, Numeric, Text, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base

VALID_DIRECTIONS = {"up", "down", "neutral"}
VALID_HORIZONS = {7, 30, 90}


class Forecast(Base):
    __tablename__ = "forecasts"
    __table_args__ = (
        CheckConstraint("direction IN ('up', 'down', 'neutral')", name="ck_forecasts_direction"),
        CheckConstraint("probability >= 0 AND probability <= 1", name="ck_forecasts_probability"),
        CheckConstraint("confidence >= 0 AND confidence <= 1", name="ck_forecasts_confidence"),
        CheckConstraint("horizon_days IN (7, 30, 90)", name="ck_forecasts_horizon_days"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    asset_symbol: Mapped[str] = mapped_column(
        Text, ForeignKey("assets.symbol", ondelete="CASCADE"), nullable=False, index=True
    )
    horizon_days: Mapped[int] = mapped_column(Integer, nullable=False)
    direction: Mapped[str] = mapped_column(Text, nullable=False)
    probability: Mapped[Decimal] = mapped_column(Numeric(5, 4), nullable=False)
    confidence: Mapped[Decimal] = mapped_column(Numeric(5, 4), nullable=False)
    expected_min_price: Mapped[Decimal | None] = mapped_column(Numeric(20, 8), nullable=True)
    expected_max_price: Mapped[Decimal | None] = mapped_column(Numeric(20, 8), nullable=True)
    base_price: Mapped[Decimal | None] = mapped_column(Numeric(20, 8), nullable=True)
    generated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False, index=True
    )
    market_regime_key: Mapped[str | None] = mapped_column(Text, nullable=True)
    confidence_breakdown: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    region_key: Mapped[str] = mapped_column(Text, nullable=False, server_default="global", index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
