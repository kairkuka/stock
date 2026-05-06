import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Integer, Numeric, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base

VALID_RELATIONSHIP_TYPES = {"positive", "negative", "mixed"}


class FactorRelation(Base):
    __tablename__ = "factor_relations"
    __table_args__ = (
        UniqueConstraint("asset_symbol", "factor_key", "region_key", name="uq_factor_relations_asset_factor_region"),
        CheckConstraint("weight >= 0 AND weight <= 1", name="ck_factor_relations_weight_range"),
        CheckConstraint(
            "relationship_type IN ('positive', 'negative', 'mixed')",
            name="ck_factor_relations_relationship_type",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    asset_symbol: Mapped[str] = mapped_column(
        Text, ForeignKey("assets.symbol", ondelete="CASCADE"), nullable=False, index=True
    )
    factor_key: Mapped[str] = mapped_column(Text, nullable=False, index=True)
    relationship_type: Mapped[str] = mapped_column(Text, nullable=False)
    weight: Mapped[Decimal] = mapped_column(Numeric(5, 4), nullable=False)
    lag_days: Mapped[int] = mapped_column(Integer, server_default="0", nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    region_key: Mapped[str] = mapped_column(Text, nullable=False, server_default="global", index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )
