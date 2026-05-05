import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, ConfigDict


class MarketRegimeOut(BaseModel):
    id: uuid.UUID
    regime_key: str
    label: str
    description: str
    detected_at: datetime
    confidence: Decimal
    signals: dict[str, Any]
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class MarketRegimeSnapshotOut(BaseModel):
    """Lightweight embed used inside forecast responses."""
    regime_key: str
    label: str
    confidence: Decimal
    detected_at: datetime

    model_config = ConfigDict(from_attributes=True)
