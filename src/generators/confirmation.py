"""Fresh, deterministic, focus-specific checks after disputed open answers."""
from src.models.learner import LearnerProfile
from src.models.exercise import Exercise
from src.skills.range_generator import RangePlan, build_range_exercise
from src.generators.planner import ExercisePlan
from src.generators.loops import LOOP_FOCUSES, build_loop_exercise
from src.generators.functions import FUNCTION_FOCUSES, build_function_exercise
from src.generators.history import get_history
from src.generators.conditions import CONDITION_FOCUSES, build_condition_exercise
from src.guardrails.exercise_quality import exercise_quality_issue


def generate_confirmation(profile: LearnerProfile, *, lesson_text: str = "", previous_question: str = "", previous_code: str = "") -> tuple[Exercise, dict]:
    focus = profile.pending_confirmation_focus
    objective = profile.current_objective
    if not focus or not objective:
        raise ValueError("No pending concept check.")
    # Use the validated MCQ template pool without changing actual learner difficulty.
    temp = profile.model_copy(deep=True)
    temp.current_difficulty = 1
    variant = len(get_history(profile)) % 21
    kwargs = dict(lesson_text=lesson_text, previous_question=previous_question,
                  previous_code=previous_code, family_override="concept_check")
    if objective == "LOOPS_01":
        exercise = build_range_exercise(temp, RangePlan(focus=focus, variant=variant), **kwargs)
    elif objective in LOOP_FOCUSES:
        exercise = build_loop_exercise(temp, ExercisePlan(focus=focus, variant=variant), **kwargs)
    elif objective in FUNCTION_FOCUSES:
        exercise = build_function_exercise(temp, ExercisePlan(focus=focus, variant=variant), **kwargs)
    elif objective in CONDITION_FOCUSES:
        exercise, _ = build_condition_exercise(temp, ExercisePlan(focus=focus, variant=variant), **kwargs)
    else:
        raise ValueError("Unsupported confirmation objective.")
    # Retain the current stage for display and trace; no advanced-level credit.
    exercise = Exercise.model_validate({**exercise.model_dump(), "difficulty": profile.current_difficulty,
                                        "confirmation": True})
    issue = exercise_quality_issue(exercise, lesson_text, previous_question, previous_code)
    if issue is not None:
        raise RuntimeError(issue)
    return exercise, dict(source="trusted_concept_check", focus=focus, generation_method="deterministic",
        planner="confirmation_policy", llm_called=False, fallback_used=False, quality_check="passed",
        requested_difficulty=profile.current_difficulty, actual_difficulty=exercise.difficulty,
        exercise_family="concept_check", status="generated", confirmation=True)
