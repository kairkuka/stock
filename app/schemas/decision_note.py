import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, field_validator

from app.models.decision_note import VALID_NOTE_TYPES


class DecisionNoteCreate(BaseModel):
    user_id: uuid.UUID | None = None
    asset_symbol: str | None = None
    forecast_id: uuid.UUID | None = None
    portfolio_id: uuid.UUID | None = None
    scenario_payload: dict[str, Any] | None = None
    note_type: str
    title: str
    body: str
    tags: list[str] = []
    review_at: datetime | None = None

    @field_validator("asset_symbol")
    @classmethod
    def normalise_symbol(cls, v: str | None) -> str | None:
        return v.strip().upper() if v else None

    @field_validator("note_type")
    @classmethod
    def validate_note_type(cls, v: str) -> str:
        v = v.strip().lower()
        if v not in VALID_NOTE_TYPES:
            raise ValueError(f"note_type must be one of {sorted(VALID_NOTE_TYPES)}")
        return v

    @field_validator("title")
    @classmethod
    def title_not_blank(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("title must not be blank")
        if len(v) > 200:
            raise ValueError("title must be 200 characters or fewer")
        return v

    @field_validator("body")
    @classmethod
    def body_not_blank(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("body must not be blank")
        return v

    @field_validator("tags")
    @classmethod
    def validate_tags(cls, v: list[str]) -> list[str]:
        if len(v) > 20:
            raise ValueError("max 20 tags per note")
        cleaned = [t.strip().lower() for t in v if t.strip()]
        for tag in cleaned:
            if len(tag) > 50:
                raise ValueError("each tag must be 50 characters or fewer")
        return cleaned


class DecisionNotePatch(BaseModel):
    note_type: str | None = None
    title: str | None = None
    body: str | None = None
    tags: list[str] | None = None
    review_at: datetime | None = None
    scenario_payload: dict[str, Any] | None = None

    @field_validator("note_type")
    @classmethod
    def validate_note_type(cls, v: str | None) -> str | None:
        if v is None:
            return None
        v = v.strip().lower()
        if v not in VALID_NOTE_TYPES:
            raise ValueError(f"note_type must be one of {sorted(VALID_NOTE_TYPES)}")
        return v

    @field_validator("title")
    @classmethod
    def title_not_blank(cls, v: str | None) -> str | None:
        if v is None:
            return None
        v = v.strip()
        if not v:
            raise ValueError("title must not be blank")
        if len(v) > 200:
            raise ValueError("title must be 200 characters or fewer")
        return v

    @field_validator("tags")
    @classmethod
    def validate_tags(cls, v: list[str] | None) -> list[str] | None:
        if v is None:
            return None
        if len(v) > 20:
            raise ValueError("max 20 tags per note")
        cleaned = [t.strip().lower() for t in v if t.strip()]
        for tag in cleaned:
            if len(tag) > 50:
                raise ValueError("each tag must be 50 characters or fewer")
        return cleaned


class DecisionNoteOut(BaseModel):
    id: uuid.UUID
    user_id: uuid.UUID | None
    asset_symbol: str | None
    forecast_id: uuid.UUID | None
    portfolio_id: uuid.UUID | None
    scenario_payload: dict[str, Any] | None
    note_type: str
    title: str
    body: str
    tags: list[str]
    review_at: datetime | None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)
