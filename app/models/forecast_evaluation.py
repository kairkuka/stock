import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean, CheckConstraint, DateTime, ForeignKey,
    Integer, Numeric, Text, UniqueConstraint, func,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base

# Return threshold for classifying actual direction.
DIRECTION_THRESHOLD_PCT = 0.005   # ±0.5 %


class ForecastEvaluation(Base):
    __tablename__ = "forecast_evaluations"
    __table_args__ = (
        UniqueConstraint("forecast_id", name="uq_forecast_evaluations_forecast_id"),
        CheckConstraint("forecast_direction IN ('up','down','neutral')", name="ck_fe_forecast_direction"),
        CheckConstraint("actual_direction  IN ('up','down','neutral')", name="ck_fe_actual_direction"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    forecast_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("forecasts.id", ondelete="CASCADE"), nullable=False, unique=True
    )
    asset_symbol: Mapped[str] = mapped_column(
        Text, ForeignKey("assets.symbol", ondelete="CASCADE"), nullable=False, index=True
    )
    horizon_days: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    forecast_direction: Mapped[str] = mapped_column(Text, nullable=False)
    actual_direction: Mapped[str | None] = mapped_column(Text, nullable=True)
    direction_correct: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    base_price: Mapped[Decimal | None] = mapped_column(Numeric(20, 8), nullable=True)
    actual_price: Mapped[Decimal | None] = mapped_column(Numeric(20, 8), nullable=True)
    actual_return_pct: Mapped[Decimal | None] = mapped_column(Numeric(10, 6), nullable=True)
    predicted_min_price: Mapped[Decimal | None] = mapped_column(Numeric(20, 8), nullable=True)
    predicted_max_price: Mapped[Decimal | None] = mapped_column(Numeric(20, 8), nullable=True)
    range_hit: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    probability: Mapped[Decimal] = mapped_column(Numeric(5, 4), nullable=False)
    confidence: Mapped[Decimal] = mapped_column(Numeric(5, 4), nullable=False)
    evaluated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False, index=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
