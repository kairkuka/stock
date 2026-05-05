import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, ForeignKey, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class ForecastExplanation(Base):
    __tablename__ = "forecast_explanations"
    __table_args__ = (
        UniqueConstraint("forecast_id", name="uq_forecast_explanations_forecast_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    forecast_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("forecasts.id", ondelete="CASCADE"), nullable=False, index=True
    )
    asset_symbol: Mapped[str] = mapped_column(
        Text, ForeignKey("assets.symbol", ondelete="CASCADE"), nullable=False, index=True
    )
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    key_drivers: Mapped[list[Any]] = mapped_column(JSONB, nullable=False, default=list)
    risks: Mapped[list[Any]] = mapped_column(JSONB, nullable=False, default=list)
    confidence_notes: Mapped[list[Any]] = mapped_column(JSONB, nullable=False, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
