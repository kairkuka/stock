import uuid
from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict


class FactorOut(BaseModel):
    factor_key: str
    name: str
    category: str
    description: str
    unit: str | None
    source: str | None
    latest_value: float | None
    latest_value_date: date | None
    affected_assets_count: int

    model_config = ConfigDict(from_attributes=True)


class FactorDetailOut(BaseModel):
    """Single factor with full metadata — used by GET /factors/{factor_key}."""
    id: uuid.UUID
    factor_key: str
    name: str
    category: str
    description: str
    unit: str | None
    source: str | None
    latest_value: float | None
    latest_value_date: date | None
    affected_assets_count: int
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class FactorAssetOut(BaseModel):
    """One entry in GET /factors/{factor_key}/assets."""
    asset_symbol: str
    relationship_type: str
    weight: Decimal
    description: str | None

    model_config = ConfigDict(from_attributes=True)
