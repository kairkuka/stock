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


class MacroOverviewItem(BaseModel):
    factor_key: str
    name: str
    category: str
    unit: str
    source: str | None = None
    latest_value: float | None = None
    latest_value_date: date | None = None
    previous_value: float | None = None
    change: float | None = None
    trend: str = "flat"
