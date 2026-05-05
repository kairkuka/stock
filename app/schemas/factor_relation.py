import uuid
from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

RelationshipType = Literal["positive", "negative", "mixed"]


class FactorRelationOut(BaseModel):
    id: uuid.UUID
    asset_symbol: str
    factor_key: str
    relationship_type: str
    weight: Decimal
    lag_days: int
    description: str | None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class FactorRelationCreate(BaseModel):
    asset_symbol: str
    factor_key: str
    relationship_type: RelationshipType
    weight: Decimal = Field(gt=0, le=1)
    lag_days: int = Field(default=0, ge=0)
    description: str | None = None

    @field_validator("weight")
    @classmethod
    def weight_precision(cls, v: Decimal) -> Decimal:
        if v <= 0 or v > 1:
            raise ValueError("weight must be between 0 (exclusive) and 1 (inclusive)")
        return v

    @field_validator("factor_key", "asset_symbol")
    @classmethod
    def no_empty_string(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("must not be blank")
        return v


class FactorRelationPatch(BaseModel):
    relationship_type: RelationshipType | None = None
    weight: Decimal | None = Field(default=None, gt=0, le=1)
    lag_days: int | None = Field(default=None, ge=0)
    description: str | None = None

    @field_validator("weight")
    @classmethod
    def weight_range(cls, v: Decimal | None) -> Decimal | None:
        if v is not None and (v <= 0 or v > 1):
            raise ValueError("weight must be between 0 (exclusive) and 1 (inclusive)")
        return v
