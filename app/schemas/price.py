import uuid
from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict


class PriceOut(BaseModel):
    id: uuid.UUID
    asset_symbol: str
    date: date
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    volume: Decimal | None
    source: str
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)
