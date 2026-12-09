"""Regression tests for the trusted function templates. No real LLM call."""
import io
import time
from contextlib import redirect_stdout
from unittest.mock import patch

from src.models.learner import LearnerProfile, MasteryRecord
from src.generators.planner import ExercisePlan, generate_plan
from src.generators.functions import (
    FUNCTION_FOCUSES, build_function_exercise, generate_hybrid_function_exercise,
)
from src.guardrails.exercise_quality import exercise_quality_issue
from src.tools.data_loader import get_objective_by_id

PLANNER_PATH = "src.generators.planner.generate_structured_response"


def student_for(objective, difficulty, mistakes):
    student = LearnerProfile(name="Test Student", level="intermediate",
        current_objective=objective, current_difficulty=difficulty,
        diagnostic_completed=True)
    student.mastery[objective] = MasteryRecord(score=0.5, attempts=3,
        correct_answers=1, misconceptions=mistakes)
    return student


def actual_output(code):
    # Only execute code from our own fixed, trusted templates in these tests.
    # Never use this helper with LLM-generated or user-submitted Python.
    output = io.StringIO()
    try:
        with redirect_stdout(output):
            exec(compile(code, "<trusted_template>", "exec"),
                 {"__builtins__": {"print": print}})
    except (TypeError, NameError) as error:
        assert output.getvalue() == "", "Unexpected output before exception"
        return type(error).__name__
    return output.getvalue().strip()


def main():
    start = time.perf_counter()
    counts = 0
    priority_count = 0
    expected_types = {1: "mcq", 2: "code_output", 3: "open_question"}
    print("\nTEST 1 - PEDAGOGICAL PRIORITIES")
    with patch(PLANNER_PATH) as llm:
        for objective, focuses in FUNCTION_FOCUSES.items():
            assert set(focuses) == set(get_objective_by_id(objective).common_mistakes)
            for focus in focuses:
                for difficulty in (1, 2, 3):
                    student = student_for(objective, difficulty, {focus: 3})
                    exercise, metadata = generate_hybrid_function_exercise(student)
                    assert metadata["focus"] == focus
                    assert not metadata["llm_called"]
                    assert not metadata["fallback_used"]
                    assert exercise.difficulty == difficulty
                    priority_count += 1
        llm.assert_not_called()
    assert priority_count == 36
    print(f"Passed: {priority_count}/36")

    print("\nTEST 2 - TEMPLATE OUTPUTS AND FORMATS")
    for objective, focuses in FUNCTION_FOCUSES.items():
        for focus in focuses:
            for difficulty in (1, 2, 3):
                student = student_for(objective, difficulty, {focus: 3})
                for variant in range(21):
                    exercise = build_function_exercise(student, ExercisePlan(focus=focus, variant=variant))
                    assert exercise.code_snippet
                    output = actual_output(exercise.code_snippet)
                    assert exercise.exercise_type == expected_types[difficulty]
                    assert exercise_quality_issue(exercise) is None
                    if difficulty in (1, 2):
                        assert exercise.expected_answer == output
                        assert output not in exercise.misconceptions
                        assert focus in exercise.misconceptions.values()
                    else:
                        label = "Exception" if focus in {"argument_count", "local_access"} else "Output"
                        assert exercise.expected_answer.startswith(f"{label}:\n{output}\n\n")
                    if difficulty == 1:
                        assert len(set(exercise.options)) == 3
                        assert output in exercise.options
                        assert set(exercise.misconceptions).issubset(exercise.options)
                    else:
                        assert exercise.options == []
                    counts += 1
        print(f"{objective}: PASS")
    assert counts == 756
    print(f"Passed: {counts}/756")

    print("\nTEST 3 - AVOID LESSON AND PREVIOUS PROGRAM")
    for objective, focuses in FUNCTION_FOCUSES.items():
        for focus in focuses:
            student = student_for(objective, 1, {focus: 3})
            plan = ExercisePlan(focus=focus, variant=2)
            first = build_function_exercise(student, plan)
            second = build_function_exercise(student, plan, lesson_text=first.code_snippet)
            third = build_function_exercise(student, plan, lesson_text=first.code_snippet,
                previous_question=second.question, previous_code=second.code_snippet)
            assert len({first.code_snippet, second.code_snippet, third.code_snippet}) == 3
    print("Status: PASS")

    print("\nTEST 4 - VALID LLM PLAN")
    student = student_for("FUNC_03", 2, {"print_return_confusion": 2, "implicit_none": 2})
    with patch(PLANNER_PATH, return_value=ExercisePlan(focus="implicit_none", variant=5)):
        exercise, metadata = generate_hybrid_function_exercise(student)
    assert metadata["planner"] == "llm" and metadata["llm_called"]
    assert not metadata["fallback_used"]
    assert metadata["focus"] == "implicit_none"
    print("Status: PASS")

    print("\nTEST 5 - INVALID LLM PLAN")
    with patch(PLANNER_PATH, return_value=ExercisePlan(focus="return_execution", variant=5)):
        plan, metadata = generate_plan(student)
    assert plan.focus in {"print_return_confusion", "implicit_none"}
    assert metadata["fallback_used"]
    print("Status: PASS")

    print("\nTEST 6 - OFFLINE PLANNER")
    with patch(PLANNER_PATH, side_effect=ConnectionError("Simulated Ollama failure")):
        exercise, metadata = generate_hybrid_function_exercise(student)
    assert metadata["fallback_used"]
    assert metadata["planner"] == "deterministic_fallback"
    assert actual_output(exercise.code_snippet) == exercise.expected_answer
    print("Status: PASS")

    print("\nFUNCTION GENERATOR TEST SUMMARY")
    print(f"Pedagogical combinations: {priority_count}/36")
    print(f"Template cases: {counts}/756")
    print("Test groups: 6/6")
    print(f"Execution time: {time.perf_counter() - start:.4f} s")
    print("All function generator tests passed!")


if __name__ == "__main__":
    main()
