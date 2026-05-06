import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, ConfigDict


class ForecastComponentOut(BaseModel):
    id: uuid.UUID
    forecast_id: uuid.UUID
    component_type: str
    direction: str
    probability: Decimal
    confidence: Decimal
    weight: Decimal
    metadata: dict[str, Any]
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)

    @classmethod
    def model_validate(cls, obj, **kwargs):
        # Map component_metadata → metadata for the schema
        if hasattr(obj, "component_metadata"):
            data = {
                "id": obj.id,
                "forecast_id": obj.forecast_id,
                "component_type": obj.component_type,
                "direction": obj.direction,
                "probability": obj.probability,
                "confidence": obj.confidence,
                "weight": obj.weight,
                "metadata": obj.component_metadata,
                "created_at": obj.created_at,
            }
            return cls(**data)
        return super().model_validate(obj, **kwargs)


class ForecastConsensusOut(BaseModel):
    forecast_id: uuid.UUID
    components: list[ForecastComponentOut]
    consensus_direction: str
    consensus_probability: Decimal
    consensus_confidence: Decimal
    disagreement_score: Decimal
    component_count: int
