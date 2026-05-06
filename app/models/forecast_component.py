import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Numeric, Text, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base

VALID_COMPONENT_TYPES = frozenset({"momentum", "factor", "regime", "events", "data_quality"})


class ForecastComponent(Base):
    __tablename__ = "forecast_components"
    __table_args__ = (
        CheckConstraint(
            "component_type IN ('momentum','factor','regime','events','data_quality')",
            name="ck_fc_component_type",
        ),
        CheckConstraint(
            "direction IN ('up','down','neutral')",
            name="ck_fc_direction",
        ),
        CheckConstraint(
            "probability >= 0 AND probability <= 1",
            name="ck_fc_probability",
        ),
        CheckConstraint(
            "confidence >= 0 AND confidence <= 1",
            name="ck_fc_confidence",
        ),
        CheckConstraint(
            "weight >= 0 AND weight <= 1",
            name="ck_fc_weight",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    forecast_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("forecasts.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    component_type: Mapped[str] = mapped_column(Text, nullable=False)
    direction: Mapped[str] = mapped_column(Text, nullable=False)
    probability: Mapped[Decimal] = mapped_column(Numeric(5, 4), nullable=False)
    confidence: Mapped[Decimal] = mapped_column(Numeric(5, 4), nullable=False)
    weight: Mapped[Decimal] = mapped_column(Numeric(5, 4), nullable=False)
    component_metadata: Mapped[dict[str, Any]] = mapped_column(
        "metadata", JSONB, nullable=False, default=dict
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
