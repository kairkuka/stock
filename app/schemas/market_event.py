import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, field_validator


class MarketEventCreate(BaseModel):
    asset_symbol: str | None = None
    factor_key: str | None = None
    event_type: str
    title: str
    summary: str
    source: str
    url: str | None = None
    sentiment: str
    impact_score: float  # 0.0 – 1.0
    occurred_at: datetime

    @field_validator("asset_symbol")
    @classmethod
    def normalise_symbol(cls, v: str | None) -> str | None:
        return v.strip().upper() if v else None

    @field_validator("factor_key")
    @classmethod
    def normalise_factor(cls, v: str | None) -> str | None:
        return v.strip().lower() if v else None

    @field_validator("event_type")
    @classmethod
    def validate_event_type(cls, v: str) -> str:
        from app.models.market_event import VALID_EVENT_TYPES
        v = v.strip().lower()
        if v not in VALID_EVENT_TYPES:
            raise ValueError(f"event_type must be one of {sorted(VALID_EVENT_TYPES)}")
        return v

    @field_validator("sentiment")
    @classmethod
    def validate_sentiment(cls, v: str) -> str:
        from app.models.market_event import VALID_SENTIMENTS
        v = v.strip().lower()
        if v not in VALID_SENTIMENTS:
            raise ValueError(f"sentiment must be one of {sorted(VALID_SENTIMENTS)}")
        return v

    @field_validator("impact_score")
    @classmethod
    def validate_impact(cls, v: float) -> float:
        if not 0.0 <= v <= 1.0:
            raise ValueError("impact_score must be between 0.0 and 1.0")
        return round(v, 2)

    @field_validator("title", "summary", "source")
    @classmethod
    def not_blank(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("field must not be blank")
        return v


class MarketEventOut(BaseModel):
    id: uuid.UUID
    asset_symbol: str | None
    factor_key: str | None
    event_type: str
    title: str
    summary: str
    source: str
    url: str | None
    sentiment: str
    impact_score: float
    occurred_at: datetime
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)
