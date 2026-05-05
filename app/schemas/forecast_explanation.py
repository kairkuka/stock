import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict


class ForecastExplanationOut(BaseModel):
    id: uuid.UUID
    forecast_id: uuid.UUID
    asset_symbol: str
    summary: str
    key_drivers: list[Any]
    risks: list[Any]
    confidence_notes: list[Any]
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)
