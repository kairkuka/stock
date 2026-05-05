import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict


class AssetOut(BaseModel):
    id: uuid.UUID
    symbol: str
    name: str
    type: str
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)
