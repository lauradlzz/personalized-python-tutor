from pydantic import BaseModel, Field
from datetime import datetime, timezone


class ExplanationResult(BaseModel):
    """Result of a personalized learning explanation."""

    objective_id: str

    learner_level: str

    difficulty: int = Field(ge=1, le=3)

    explanation: str = Field(min_length=1)

    targeted_misconceptions: list[str] = Field(
        default_factory=list
    )

    sources: list[str] = Field(min_length=1)

    retrieved_chunks: list[str] = Field(
        default_factory=list
    )

    model_name: str

    retrieval_time: float = Field(ge=0)

    generation_time: float = Field(ge=0)

    created_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc)
    )