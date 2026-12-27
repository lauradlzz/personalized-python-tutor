"""Recovery boundaries for lesson generation, exercise planning and assessment."""

import time

import httpx
from ollama import ResponseError
from langchain_core.exceptions import OutputParserException

from config.settings import LLM_MODEL
from src.models.learner import LearnerProfile
from src.models.exercise import Exercise
from src.models.explanation import ExplanationResult
from src.models.assessment import AssessmentResult
from src.skills.explanation import generate_explanation
from src.skills.rubric_assessment import assess_answer, assess_practice_answer
# Kept temporarily for compatibility with older regression tests that patch
# recovery.generate_exercise. The normal learning flow never calls it.
from src.skills.exercise import generate_exercise
from src.generators.registry import generate_registered_exercise
from src.guardrails.content_validator import guard_explanation
from src.guardrails.exercise_quality import exercise_quality_issue
from src.tools.data_loader import DATA_DIR, get_objective_by_id

RECOVERABLE_ERRORS = (
    ConnectionError, TimeoutError, FileNotFoundError, httpx.HTTPError,
    ResponseError, OutputParserException, ValueError, RuntimeError,
)


class AssessmentUnavailableError(RuntimeError):
    """Raised when an open answer cannot be assessed."""


# ==========================================
# EXPLANATION GENERATION AND RECOVERY
# ==========================================

def build_fallback_explanation(profile: LearnerProfile) -> ExplanationResult:
    """Load curated material without Ollama or ChromaDB."""
    objective_id = profile.current_objective
    if objective_id is None:
        raise ValueError("No learning objective selected.")
    objective = get_objective_by_id(objective_id)
    file_path = DATA_DIR / "learning_materials" / f"{objective.id}.md"
    content = file_path.read_text(encoding="utf-8").strip()
    if not content:
        raise ValueError("Empty fallback learning material.")

    return ExplanationResult(
        objective_id=objective.id,
        learner_level=profile.level,
        difficulty=profile.current_difficulty,
        explanation=content,
        targeted_misconceptions=[],
        sources=[file_path.name],
        retrieved_chunks=[],
        model_name="curated_fallback",
        retrieval_time=0.0,
        generation_time=0.0,
    )


def safe_generate_explanation(profile: LearnerProfile) -> tuple[ExplanationResult, dict]:
    """Generate, validate and recover an explanation if necessary."""
    if profile.current_objective is None:
        raise ValueError("No learning objective selected.")
    get_objective_by_id(profile.current_objective)
    start = time.perf_counter()
    try:
        result = generate_explanation(profile)
    except RECOVERABLE_ERRORS as error:
        result = build_fallback_explanation(profile)
        return result, {
            "status": "fallback",
            "checked_examples": 0,
            "fallback_used": True,
            "issues": ["Explanation generation failed."],
            "error_type": type(error).__name__,
            "reason": str(error),
            "attempted_model": LLM_MODEL,
            "recovery_time": round(time.perf_counter() - start, 4),
        }
    return guard_explanation(result)


# ==========================================
# HYBRID EXERCISE GENERATION
# ==========================================

def safe_generate_exercise(
    profile: LearnerProfile,
    previous_question: str | None = None,
    lesson_text: str = "",
    previous_code: str = "",
) -> tuple[Exercise, dict]:
    """Route every objective to a hybrid generator and validate its result."""
    if profile.current_objective is None:
        raise ValueError("No learning objective selected.")
    get_objective_by_id(profile.current_objective)
    previous_question = previous_question or ""

    # Each planner already recovers from LLM failure using a deterministic plan.
    # A builder/validation failure is not repaired with an untrusted LLM exercise.
    exercise, metadata = generate_registered_exercise(
        profile,
        lesson_text=lesson_text,
        previous_question=previous_question,
        previous_code=previous_code,
    )
    issue = exercise_quality_issue(
        exercise,
        lesson_text=lesson_text,
        previous_question=previous_question,
        previous_code=previous_code,
    )
    if issue is not None:
        raise RuntimeError(f"Hybrid exercise failed final validation: {issue}")

    recovery = {
        **metadata,
        "status": "fallback" if metadata["fallback_used"] else "generated",
        "requested_difficulty": profile.current_difficulty,
        "actual_difficulty": exercise.difficulty,
        "quality_check": "passed",
    }
    if metadata["llm_called"]:
        key = "attempted_model" if metadata["fallback_used"] else "model"
        recovery[key] = LLM_MODEL
    return exercise, recovery


# ==========================================
# ANSWER ASSESSMENT AND RECOVERY
# ==========================================

def safe_assess_answer(
    profile: LearnerProfile,
    exercise: Exercise,
    student_answer: str,
    *, audited: bool = False,
) -> AssessmentResult:
    """Assess without inventing a grade when the LLM is unavailable."""
    if not student_answer.strip():
        raise ValueError("The student answer cannot be empty.")
    if exercise.exercise_type != "open_question":
        return assess_answer(profile, exercise, student_answer)
    try:
        grader = assess_practice_answer if audited else assess_answer
        return grader(profile, exercise, student_answer)
    except RECOVERABLE_ERRORS as error:
        raise AssessmentUnavailableError(
            "The answer could not be assessed. Please try again. "
            "Your mastery score has not been modified."
        ) from error
