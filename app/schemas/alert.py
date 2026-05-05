import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class AlertOut(BaseModel):
    id: uuid.UUID
    asset_symbol: str | None
    alert_type: str
    severity: str
    title: str
    message: str
    # ORM attribute is alert_metadata (metadata is reserved by SQLAlchemy Base);
    # the API field is still "metadata".
    metadata: dict[str, Any] = Field(validation_alias="alert_metadata")
    triggered_at: datetime
    is_read: bool
    created_at: datetime

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)
