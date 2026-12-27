from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, Field


class AdaptationResult(BaseModel):
    """Result of an adaptive learning decision."""

    objective_id: str

    previous_mastery: float | None = Field(
        default=None,
        ge=0,
        le=1
    )

    updated_mastery: float | None = Field(ge=0, le=1)

    previous_difficulty: int = Field(ge=1, le=3)

    updated_difficulty: int = Field(ge=1, le=3)

    next_action: Literal[
        "remediation",
        "practice",
        "next_objective",
        "completed"
    ]

    next_objective: str | None = None

    targeted_misconceptions: list[str] = Field(
        default_factory=list
    )

    reason: str = Field(min_length=1)

    created_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc)
    )