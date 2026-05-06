import uuid
from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, field_validator


# ── request bodies ────────────────────────────────────────────────────────────

class PortfolioCreate(BaseModel):
    name: str

    @field_validator("name")
    @classmethod
    def name_not_blank(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("name must not be blank")
        return v


class PositionCreate(BaseModel):
    asset_symbol: str
    quantity: Decimal
    avg_price: Decimal

    @field_validator("asset_symbol")
    @classmethod
    def normalise_symbol(cls, v: str) -> str:
        return v.strip().upper()

    @field_validator("quantity", "avg_price")
    @classmethod
    def must_be_positive(cls, v: Decimal) -> Decimal:
        if v <= 0:
            raise ValueError("must be greater than 0")
        return v


class PositionUpdate(BaseModel):
    quantity: Decimal | None = None
    avg_price: Decimal | None = None

    @field_validator("quantity", "avg_price")
    @classmethod
    def must_be_positive_if_set(cls, v: Decimal | None) -> Decimal | None:
        if v is not None and v <= 0:
            raise ValueError("must be greater than 0")
        return v


# ── flat response models ──────────────────────────────────────────────────────

class PositionOut(BaseModel):
    id: uuid.UUID
    portfolio_id: uuid.UUID
    asset_symbol: str
    quantity: Decimal
    avg_price: Decimal
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class PortfolioOut(BaseModel):
    id: uuid.UUID
    user_id: uuid.UUID
    name: str
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class PortfolioDetailOut(BaseModel):
    id: uuid.UUID
    user_id: uuid.UUID
    name: str
    positions: list[PositionOut]
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


# ── analysis schemas ──────────────────────────────────────────────────────────

class ForecastSnapshotOut(BaseModel):
    direction: str
    probability: float
    confidence: float


class PositionAnalysisOut(BaseModel):
    id: uuid.UUID | None = None
    asset_symbol: str
    quantity: float
    avg_price: float
    cost_basis: float
    current_price: float | None
    value: float | None
    weight: float | None          # fraction of total portfolio value (0–1)
    pnl: float | None             # value − cost_basis
    pnl_pct: float | None         # pnl / cost_basis
    forecast: ForecastSnapshotOut | None
    risk_level: str               # low / medium / high


class PortfolioAnalysisOut(BaseModel):
    portfolio_id: uuid.UUID
    portfolio_name: str
    total_value: float | None
    positions: list[PositionAnalysisOut]
    overall_risk: str             # low / medium / high
    risk_drivers: list[str]
