import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, ConfigDict


class DataQualityCheckOut(BaseModel):
    id: uuid.UUID
    entity_type: str
    entity_key: str
    source: str
    freshness_score: Decimal
    completeness_score: Decimal
    reliability_score: Decimal
    issues: list[Any]
    checked_at: datetime
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class DataQualityRunResponse(BaseModel):
    checked: int
    asset_price_checks: int
    macro_factor_checks: int
    market_event_checks: int
    warnings: list[str]
