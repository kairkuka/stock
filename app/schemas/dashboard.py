from datetime import date, datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, ConfigDict

from app.schemas.forecast_explanation import ForecastExplanationOut


class LatestPriceOut(BaseModel):
    date: date
    close: Decimal
    change_pct: Decimal | None  # vs previous day; None if only one data point

    model_config = ConfigDict(from_attributes=True)


class LatestForecastOut(BaseModel):
    horizon_days: int
    direction: str
    probability: Decimal
    confidence: Decimal
    expected_min_price: Decimal | None
    expected_max_price: Decimal | None
    generated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class DashboardAssetOut(BaseModel):
    symbol: str
    name: str
    asset_type: str
    latest_price: LatestPriceOut | None
    forecasts: list[LatestForecastOut]  # up to one per horizon (7, 30, 90)

    model_config = ConfigDict(from_attributes=True)


class FactorSummaryOut(BaseModel):
    factor_key: str
    relationship_type: str
    weight: Decimal
    impact: str
    description: str

    model_config = ConfigDict(from_attributes=True)


class AssetSnapshotOut(BaseModel):
    symbol: str
    name: str
    asset_type: str
    latest_price: LatestPriceOut | None
    forecast_7d: LatestForecastOut | None
    forecast_30d: LatestForecastOut | None
    forecast_90d: LatestForecastOut | None

    model_config = ConfigDict(from_attributes=True)


class AssetDetailOut(BaseModel):
    symbol: str
    name: str
    asset_type: str
    latest_price: LatestPriceOut | None
    price_history: list[dict[str, Any]]  # [{date, open, high, low, close, volume}]
    forecast_7d: LatestForecastOut | None
    forecast_30d: LatestForecastOut | None
    forecast_90d: LatestForecastOut | None
    explanation_7d: ForecastExplanationOut | None
    explanation_30d: ForecastExplanationOut | None
    explanation_90d: ForecastExplanationOut | None
    factors: list[FactorSummaryOut]
