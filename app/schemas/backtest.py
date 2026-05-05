import uuid
from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict


class EvaluationOut(BaseModel):
    id: uuid.UUID
    forecast_id: uuid.UUID
    asset_symbol: str
    horizon_days: int
    forecast_direction: str
    actual_direction: str | None
    direction_correct: bool | None
    base_price: Decimal | None
    actual_price: Decimal | None
    actual_return_pct: Decimal | None
    predicted_min_price: Decimal | None
    predicted_max_price: Decimal | None
    range_hit: bool | None
    probability: Decimal
    confidence: Decimal
    evaluated_at: datetime
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class HorizonMetrics(BaseModel):
    horizon_days: int
    total_evaluated: int
    direction_accuracy: float | None
    range_hit_rate: float | None
    avg_actual_return_pct: float | None


class AssetMetrics(BaseModel):
    asset_symbol: str
    total_evaluated: int
    direction_accuracy: float | None
    range_hit_rate: float | None


class BacktestMetricsOut(BaseModel):
    total_evaluated: int
    direction_accuracy: float | None   # fraction 0-1; None if no data
    range_hit_rate: float | None       # fraction 0-1; None if no range predictions
    avg_actual_return_pct: float | None
    avg_confidence: float | None
    accuracy_by_horizon: list[HorizonMetrics]
    accuracy_by_asset: list[AssetMetrics]


class EvaluateDueOut(BaseModel):
    evaluated: int
    skipped_no_price: int
    already_done: int   # informational — actual skip count from the query
