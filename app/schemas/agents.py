import uuid
from typing import Any

from pydantic import BaseModel, Field, field_validator


class AgentAnalyzeRequest(BaseModel):
    question: str
    asset_symbol: str | None = None
    portfolio_id: uuid.UUID | None = None
    region_key: str = "global"
    agents: list[str] | None = None  # optional explicit subset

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


class AgentResponseOut(BaseModel):
    agent: str
    summary: str
    risks: list[str] = []
    opportunities: list[str] = []
    confidence: float = Field(ge=0.0, le=1.0)
    mode: str  # "gpt" | "fallback"
    latency_ms: int = 0
    error: str | None = None


class ConsensusOut(BaseModel):
    summary: str
    agreement: str  # "agreement" | "partial" | "disagreement"
    key_risks: list[str] = []
    key_opportunities: list[str] = []
    combined_confidence: float = Field(ge=0.0, le=1.0)
    agent_count: int = 0
    confidence_spread: float = 0.0  # max - min confidence


class AgentAnalyzeResponse(BaseModel):
    question: str
    consensus: ConsensusOut
    agents: list[AgentResponseOut]
    context_summary: dict[str, Any] = {}
