import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict


class ActionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    asset_symbol: str | None
    portfolio_id: uuid.UUID | None
    action_type: str
    priority: str
    title: str
    message: str
    rationale: dict[str, Any]
    created_at: datetime
