from typing import TypedDict, Literal

from src.models.learner import LearnerProfile
from src.models.exercise import Exercise
from src.models.explanation import ExplanationResult
from src.models.assessment import AssessmentResult
from src.models.adaptation import AdaptationResult


class AgentState(TypedDict, total=False):
    """Shared state of the personalized learning agent."""

    # Learner information
    profile: LearnerProfile

    # Current command
    command: Literal[
        "diagnose",
        "prepare",
        "submit_answer"
    ]

    # Diagnostic
    diagnostic_answers: dict[str, str]
    diagnostic_results: list[AssessmentResult]

    # Current learning activity
    explanation: ExplanationResult | None
    exercise: Exercise | None
    student_answer: str | None

    # Assessment and adaptation
    assessment: AssessmentResult | None
    adaptation: AdaptationResult | None

    # Workflow status
    status: Literal[
        "awaiting_diagnostic",
        "ready_to_learn",
        "awaiting_answer",
        "assessed",
        "completed"
    ]

    # Execution trace
    trace: list[dict]