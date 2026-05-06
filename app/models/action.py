import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Text, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base

VALID_ACTION_TYPES = frozenset({"reduce", "increase", "hedge", "wait", "review"})
VALID_PRIORITIES   = frozenset({"low", "medium", "high"})


class Action(Base):
    __tablename__ = "actions"
    __table_args__ = (
        CheckConstraint(
            "action_type IN ('reduce','increase','hedge','wait','review')",
            name="ck_actions_action_type",
        ),
        CheckConstraint(
            "priority IN ('low','medium','high')",
            name="ck_actions_priority",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    asset_symbol: Mapped[str | None] = mapped_column(
        Text, ForeignKey("assets.symbol", ondelete="SET NULL"), nullable=True, index=True
    )
    portfolio_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("portfolios.id", ondelete="SET NULL"), nullable=True, index=True
    )
    action_type: Mapped[str] = mapped_column(Text, nullable=False, index=True)
    priority: Mapped[str] = mapped_column(Text, nullable=False, index=True)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    # rationale stores structured context + dedup_key for deduplication
    rationale: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False, index=True
    )
