import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class InsightOut(BaseModel):
    id: uuid.UUID
    asset_symbol: str | None
    insight_type: str
    severity: str
    title: str
    message: str
    metadata: dict[str, Any] = Field(validation_alias="insight_metadata")
    created_at: datetime

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)
