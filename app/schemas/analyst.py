import uuid
from typing import Any

from pydantic import BaseModel, field_validator


class AnalystRequest(BaseModel):
    question: str
    asset_symbol: str | None = None
    portfolio_id: uuid.UUID | None = None

    @field_validator("question")
    @classmethod
    def question_not_blank(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("question must not be blank")
        if len(v) > 500:
            raise ValueError("question must be 500 characters or fewer")
        return v

    @field_validator("asset_symbol")
    @classmethod
    def normalise_symbol(cls, v: str | None) -> str | None:
        return v.strip().upper() if v else None


class AnalystSourcesOut(BaseModel):
    forecast: dict[str, Any] | None = None
    explanation: dict[str, Any] | None = None
    market_regime: dict[str, Any] | None = None
    factor_relations: list[dict[str, Any]] = []
    portfolio_analysis: dict[str, Any] | None = None


class AnalystResponse(BaseModel):
    question: str
    question_type: str
    answer: str
    sources: AnalystSourcesOut
    suggested_followups: list[str]
