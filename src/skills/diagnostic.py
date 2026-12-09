"""Initial diagnostic and explicit separation of diagnostic/practice data."""

from datetime import datetime, timezone

from config.settings import MASTERY_THRESHOLD, REMEDIATION_THRESHOLD, MIN_DIFFICULTY
from src.models.learner import LearnerProfile, MasteryRecord
from src.models.assessment import AssessmentResult
from src.tools.answer_validator import assess_deterministic_answer
from src.tools.data_loader import load_diagnostic_questions
from src.skills.adaptation import select_next_objective


def determine_level(score: float) -> str:
    if score < REMEDIATION_THRESHOLD:
        return "beginner"
    if score < MASTERY_THRESHOLD:
        return "intermediate"
    return "advanced"


def select_initial_objective(profile: LearnerProfile) -> str | None:
    return select_next_objective(profile)


def run_diagnostic(profile: LearnerProfile, answers: dict[str, str]) -> tuple[LearnerProfile, list[AssessmentResult]]:
    if profile.diagnostic_completed:
        raise ValueError("The diagnostic has already been completed.")
    questions = load_diagnostic_questions()
    if not questions:
        raise ValueError("No diagnostic questions available.")
    expected_ids = {question.exercise_id for question in questions}
    missing = expected_ids - answers.keys()
    unknown = answers.keys() - expected_ids
    if missing:
        raise ValueError(f"Missing diagnostic answers: {sorted(missing)}")
    if unknown:
        raise ValueError(f"Unknown diagnostic question IDs: {sorted(unknown)}")

    # Evaluate all answers before changing the profile.
    results = [assess_deterministic_answer(question, answers[question.exercise_id]) for question in questions]
    grouped: dict[str, list[AssessmentResult]] = {}
    for result in results:
        grouped.setdefault(result.objective_id, []).append(result)

    updated_profile = profile.model_copy(deep=True)
    for objective_id, assessments in grouped.items():
        score = sum(result.score for result in assessments) / len(assessments)
        correct = sum(result.score == 1.0 for result in assessments)
        mistakes: dict[str, int] = {}
        streak = 0
        for result in assessments:
            streak = streak + 1 if result.score == 1.0 else 0
            for mistake in result.misconceptions:
                mistakes[mistake] = mistakes.get(mistake, 0) + 1
        updated_profile.mastery[objective_id] = MasteryRecord(
            score=score,
            attempts=len(assessments),
            correct_answers=correct,
            consecutive_correct=streak,  # legacy lifetime counter only
            misconceptions=mistakes,
            active_misconceptions=mistakes.copy(),
            progression_version=2,
            diagnostic_score=score,
            diagnostic_attempts=len(assessments),
            diagnostic_correct_answers=correct,
        )

    overall = sum(result.score for result in results) / len(results)
    updated_profile.level = determine_level(overall)
    updated_profile.current_objective = select_initial_objective(updated_profile)
    updated_profile.current_difficulty = MIN_DIFFICULTY
    updated_profile.diagnostic_completed = True
    updated_profile.updated_at = datetime.now(timezone.utc)
    return updated_profile, results
