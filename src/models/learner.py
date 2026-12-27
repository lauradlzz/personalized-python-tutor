"""Persistent learner state, including independent practice progress."""

from datetime import datetime, timezone
from typing import Literal
from uuid import uuid4

from pydantic import BaseModel, Field


class PracticeLevelRecord(BaseModel):
    attempts: int = Field(default=0, ge=0)
    correct_answers: int = Field(default=0, ge=0)
    consecutive_correct: int = Field(default=0, ge=0)
    validated: bool = False


class ExerciseHistoryEntry(BaseModel):
    exercise_id: str
    difficulty: int = Field(ge=1, le=3)
    focus: str | None = None
    question: str
    code_snippet: str = ""


class MasteryRecord(BaseModel):
    score: float | None = Field(default=None, ge=0, le=1)
    # Lifetime counters retained for compatibility with the generators.
    attempts: int = Field(default=0, ge=0)
    correct_answers: int = Field(default=0, ge=0)
    consecutive_correct: int = Field(default=0, ge=0)
    misconceptions: dict[str, int] = Field(default_factory=dict)

    # None means legacy data: use historical counts until first adaptation.
    active_misconceptions: dict[str, int] | None = None
    focus_recovery_streaks: dict[str, int] = Field(default_factory=dict)

    @property
    def planning_misconceptions(self) -> dict[str, int]:
        """Current unresolved difficulties; retain legacy compatibility."""
        return self.misconceptions if self.active_misconceptions is None else self.active_misconceptions

    # Version 1 identifies legacy records which lack per-level history.
    progression_version: Literal[1, 2] = 1
    diagnostic_score: float | None = Field(default=None, ge=0, le=1)
    diagnostic_attempts: int = Field(default=0, ge=0)
    diagnostic_correct_answers: int = Field(default=0, ge=0)
    practice_by_level: dict[int, PracticeLevelRecord] = Field(default_factory=dict)
    # All delivered practice exercises, including those awaiting an answer.
    exercise_history: list[ExerciseHistoryEntry] = Field(default_factory=list)


class LearnerProfile(BaseModel):
    student_id: str = Field(default_factory=lambda: str(uuid4()))
    name: str = Field(min_length=1)
    level: Literal["beginner", "intermediate", "advanced"] = "beginner"
    mastery: dict[str, MasteryRecord] = Field(default_factory=dict)
    current_objective: str | None = None
    current_difficulty: int = Field(default=1, ge=1, le=3)
    diagnostic_completed: bool = False
    # Persist across browser reload/logout; objective is the current objective.
    pending_confirmation_focus: str | None = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
