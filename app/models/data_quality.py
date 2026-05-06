import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import CheckConstraint, DateTime, Numeric, Text, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base

VALID_ENTITY_TYPES = frozenset({"asset_price", "macro_factor", "market_event"})


class DataQualityCheck(Base):
    __tablename__ = "data_quality_checks"
    __table_args__ = (
        CheckConstraint(
            "entity_type IN ('asset_price','macro_factor','market_event')",
            name="ck_dq_entity_type",
        ),
        CheckConstraint(
            "freshness_score >= 0 AND freshness_score <= 1",
            name="ck_dq_freshness",
        ),
        CheckConstraint(
            "completeness_score >= 0 AND completeness_score <= 1",
            name="ck_dq_completeness",
        ),
        CheckConstraint(
            "reliability_score >= 0 AND reliability_score <= 1",
            name="ck_dq_reliability",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    entity_type: Mapped[str] = mapped_column(Text, nullable=False, index=True)
    entity_key: Mapped[str] = mapped_column(Text, nullable=False, index=True)
    source: Mapped[str] = mapped_column(Text, nullable=False)
    freshness_score: Mapped[Decimal] = mapped_column(Numeric(5, 4), nullable=False)
    completeness_score: Mapped[Decimal] = mapped_column(Numeric(5, 4), nullable=False)
    reliability_score: Mapped[Decimal] = mapped_column(Numeric(5, 4), nullable=False)
    issues: Mapped[list[Any]] = mapped_column(JSONB, nullable=False, default=list)
    checked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
