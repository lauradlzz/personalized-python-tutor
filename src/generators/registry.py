"""Route all supported objectives to trusted hybrid exercise builders."""

from collections.abc import Callable

from src.models.learner import LearnerProfile
from src.models.exercise import Exercise
from src.skills.range_generator import generate_hybrid_range_exercise, generate_range_plan
from src.generators.loops import LOOP_FOCUSES, generate_hybrid_loop_exercise
from src.generators.functions import FUNCTION_FOCUSES, generate_hybrid_function_exercise

from src.generators.planner import generate_plan
from src.generators.advanced import build_advanced_exercise
from src.generators.conditions import CONDITION_FOCUSES, generate_hybrid_condition_exercise

Generator = Callable[..., tuple[Exercise, dict]]

GENERATORS: dict[str, tuple[Generator, str]] = {
    "LOOPS_01": (generate_hybrid_range_exercise, "hybrid_range_generator"),
    **{objective: (generate_hybrid_loop_exercise, "hybrid_loop_generator")
       for objective in LOOP_FOCUSES},
    **{objective: (generate_hybrid_function_exercise, "hybrid_function_generator")
       for objective in FUNCTION_FOCUSES},
    **{objective: (generate_hybrid_condition_exercise, "hybrid_condition_generator")
       for objective in CONDITION_FOCUSES},
}


def generate_registered_exercise(
    profile: LearnerProfile,
    lesson_text: str = "",
    previous_question: str = "",
    previous_code: str = "",
) -> tuple[Exercise, dict]:
    """Generate an exercise without falling back to unrestricted LLM code."""
    objective_id = profile.current_objective
    if objective_id not in GENERATORS:
        raise ValueError(f"No hybrid generator registered for {objective_id}.")

    generator, source = GENERATORS[objective_id]
    if profile.current_difficulty == 3 and objective_id not in CONDITION_FOCUSES:
        plan, metadata = (generate_range_plan(profile) if objective_id == "LOOPS_01"
                          else generate_plan(profile))
        exercise, family = build_advanced_exercise(profile, plan, lesson_text,
                                                  previous_question, previous_code)
        metadata = {**metadata, "generation_method": "hybrid", "focus": plan.focus,
                    "variant": plan.variant, "exercise_family": family,
                    "answer_computed_by": "python", "quality_check": "passed"}
    else:
        exercise, metadata = generator(
            profile, lesson_text=lesson_text,
            previous_question=previous_question, previous_code=previous_code,
        )

    if exercise.objective_id != objective_id:
        raise RuntimeError("The generator returned an exercise for another objective.")
    if exercise.difficulty != profile.current_difficulty:
        raise RuntimeError("The generator returned an unexpected difficulty.")
    expected_type = {1: "mcq", 2: "code_output", 3: "code_output"}[
        profile.current_difficulty
    ]
    if exercise.exercise_type != expected_type:
        raise RuntimeError("The generator returned an unexpected exercise type.")
    if expected_type != "mcq" and exercise.options:
        raise RuntimeError("A non-MCQ exercise must not contain answer options.")

    return exercise, {**metadata, "source": source}
