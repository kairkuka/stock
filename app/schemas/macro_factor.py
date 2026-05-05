import uuid
from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict


class MacroFactorOut(BaseModel):
    id: uuid.UUID
    factor_key: str
    date: date
    value: Decimal
    source: str
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)
