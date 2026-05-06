import uuid
from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, field_validator

from app.schemas.forecast_explanation import ForecastExplanationOut
from app.schemas.market_regime import MarketRegimeSnapshotOut

HorizonDays = Literal[7, 30, 90]


class ForecastRequest(BaseModel):
    asset_symbol: str
    horizon_days: HorizonDays
    region_key: str = "global"

    @field_validator("asset_symbol")
    @classmethod
    def normalise_symbol(cls, v: str) -> str:
        v = v.strip().upper()
        if not v:
            raise ValueError("asset_symbol must not be blank")
        return v

    @field_validator("region_key")
    @classmethod
    def normalise_region(cls, v: str) -> str:
        return v.strip().lower() if v else "global"


class ForecastOut(BaseModel):
    id: uuid.UUID
    asset_symbol: str
    horizon_days: int
    direction: str
    probability: Decimal
    confidence: Decimal
    confidence_breakdown: dict[str, float] | None
    expected_min_price: Decimal | None
    expected_max_price: Decimal | None
    base_price: Decimal | None
    market_regime_key: str | None
    region_key: str
    generated_at: datetime
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ForecastWithExplanationOut(BaseModel):
    forecast: ForecastOut
    explanation: ForecastExplanationOut
    market_regime: MarketRegimeSnapshotOut | None
