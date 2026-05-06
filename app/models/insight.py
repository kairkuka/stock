import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Text, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base

VALID_INSIGHT_TYPES = frozenset({
    "forecast_shift",
    "confidence_drop",
    "signal_conflict",
    "regime_shift",
    "high_risk",
})

VALID_SEVERITIES = frozenset({"low", "medium", "high"})


class Insight(Base):
    __tablename__ = "insights"
    __table_args__ = (
        CheckConstraint(
            "insight_type IN ('forecast_shift','confidence_drop','signal_conflict',"
            "'regime_shift','high_risk')",
            name="ck_insights_insight_type",
        ),
        CheckConstraint(
            "severity IN ('low','medium','high')",
            name="ck_insights_severity",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    asset_symbol: Mapped[str | None] = mapped_column(
        Text, ForeignKey("assets.symbol", ondelete="SET NULL"), nullable=True, index=True
    )
    insight_type: Mapped[str] = mapped_column(Text, nullable=False, index=True)
    severity: Mapped[str] = mapped_column(Text, nullable=False, index=True)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    # Named insight_metadata to avoid colliding with SQLAlchemy's Base.metadata;
    # the DB column is still called "metadata".
    insight_metadata: Mapped[dict[str, Any]] = mapped_column(
        "metadata", JSONB, nullable=False, default=dict
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False, index=True
    )
