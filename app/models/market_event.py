import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Numeric, Text, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base

VALID_EVENT_TYPES = frozenset({
    "news",
    "macro_release",
    "central_bank",
    "earnings",
    "geopolitical",
    "supply_demand",
})

VALID_SENTIMENTS = frozenset({"positive", "negative", "neutral"})


class MarketEvent(Base):
    __tablename__ = "market_events"
    __table_args__ = (
        CheckConstraint(
            "event_type IN ('news','macro_release','central_bank','earnings',"
            "'geopolitical','supply_demand')",
            name="ck_market_events_event_type",
        ),
        CheckConstraint(
            "sentiment IN ('positive','negative','neutral')",
            name="ck_market_events_sentiment",
        ),
        CheckConstraint(
            "impact_score >= 0 AND impact_score <= 1",
            name="ck_market_events_impact_score",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    asset_symbol: Mapped[str | None] = mapped_column(
        Text, ForeignKey("assets.symbol", ondelete="SET NULL"), nullable=True, index=True
    )
    factor_key: Mapped[str | None] = mapped_column(Text, nullable=True, index=True)
    event_type: Mapped[str] = mapped_column(Text, nullable=False, index=True)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    source: Mapped[str] = mapped_column(Text, nullable=False)
    url: Mapped[str | None] = mapped_column(Text, nullable=True)
    sentiment: Mapped[str] = mapped_column(Text, nullable=False, index=True)
    impact_score: Mapped[Decimal] = mapped_column(Numeric(3, 2), nullable=False)
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, index=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
