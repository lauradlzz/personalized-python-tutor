from pydantic import BaseModel, Field


class LearningObjective(BaseModel):
    """A specific Python learning objective."""

    id: str
    chapter: str
    title: str
    description: str

    prerequisites: list[str] = Field(
        default_factory=list
    )

    common_mistakes: dict[str, str] = Field(
        default_factory=dict
    )