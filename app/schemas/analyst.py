import uuid
from typing import Any

from pydantic import BaseModel, field_validator


class AnalystRequest(BaseModel):
    question: str
    asset_symbol: str | None = None
    portfolio_id: uuid.UUID | None = None
    region_key: str = "global"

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

    @field_validator("region_key")
    @classmethod
    def normalise_region(cls, v: str) -> str:
        return v.strip().lower() if v else "global"


class AnalystSourcesOut(BaseModel):
    forecast: dict[str, Any] | None = None
    explanation: dict[str, Any] | None = None
    market_regime: dict[str, Any] | None = None
    factor_relations: list[dict[str, Any]] = []
    portfolio_analysis: dict[str, Any] | None = None
    recent_events: list[dict[str, Any]] = []
    data_quality: dict[str, Any] | None = None
    review_summary: dict[str, Any] | None = None
    conviction: dict[str, Any] | None = None
    market_narrative: dict[str, Any] | None = None
    regime_transition: dict[str, Any] | None = None


class AnalystResponse(BaseModel):
    question: str
    question_type: str
    answer: str
    sources: AnalystSourcesOut
    suggested_followups: list[str]
    ai_mode: str = "fallback"  # "gpt" | "fallback"
