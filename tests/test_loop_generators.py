"""Regression tests for the trusted loop templates. No real LLM call."""
import io
import time
from contextlib import redirect_stdout
from unittest.mock import patch

from src.models.learner import LearnerProfile, MasteryRecord
from src.generators.planner import ExercisePlan, generate_plan
from src.generators.loops import (
    LOOP_FOCUSES, build_loop_exercise, generate_hybrid_loop_exercise,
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
    with redirect_stdout(output):
        exec(compile(code, "<trusted_template>", "exec"),
             {"__builtins__": {"print": print}})
    return output.getvalue().strip()


def main():
    start = time.perf_counter()
    counts = 0
    priority_count = 0
    expected_types = {1: "mcq", 2: "code_output", 3: "open_question"}
    print("\nTEST 1 - PEDAGOGICAL PRIORITIES")
    with patch(PLANNER_PATH) as llm:
        for objective, focuses in LOOP_FOCUSES.items():
            assert set(focuses) == set(get_objective_by_id(objective).common_mistakes)
            for focus in focuses:
                for difficulty in (1, 2, 3):
                    student = student_for(objective, difficulty, {focus: 3})
                    exercise, metadata = generate_hybrid_loop_exercise(student)
                    assert metadata["focus"] == focus
                    assert not metadata["llm_called"]
                    assert not metadata["fallback_used"]
                    assert exercise.difficulty == difficulty
                    priority_count += 1
        llm.assert_not_called()
    assert priority_count == 24
    print(f"Passed: {priority_count}/24")

    print("\nTEST 2 - TEMPLATE OUTPUTS AND FORMATS")
    for objective, focuses in LOOP_FOCUSES.items():
        for focus in focuses:
            for difficulty in (1, 2, 3):
                student = student_for(objective, difficulty, {focus: 3})
                for variant in range(21):
                    exercise = build_loop_exercise(student, ExercisePlan(focus=focus, variant=variant))
                    assert exercise.code_snippet
                    output = actual_output(exercise.code_snippet)
                    assert exercise.exercise_type == expected_types[difficulty]
                    assert exercise_quality_issue(exercise) is None
                    if difficulty in (1, 2):
                        assert exercise.expected_answer == output
                        assert output not in exercise.misconceptions
                        assert focus in exercise.misconceptions.values()
                    else:
                        assert exercise.expected_answer.splitlines()[0] == f"Output: {output}"
                    if difficulty == 1:
                        assert len(set(exercise.options)) == 3
                        assert output in exercise.options
                        assert set(exercise.misconceptions).issubset(exercise.options)
                    else:
                        assert exercise.options == []
                    counts += 1
        print(f"{objective}: PASS")
    assert counts == 504
    print(f"Passed: {counts}/504")

    print("\nTEST 3 - AVOID LESSON AND PREVIOUS PROGRAM")
    for objective, focuses in LOOP_FOCUSES.items():
        for focus in focuses:
            student = student_for(objective, 1, {focus: 3})
            plan = ExercisePlan(focus=focus, variant=2)
            first = build_loop_exercise(student, plan)
            second = build_loop_exercise(student, plan, lesson_text=first.code_snippet)
            third = build_loop_exercise(student, plan, lesson_text=first.code_snippet,
                previous_question=second.question, previous_code=second.code_snippet)
            assert len({first.code_snippet, second.code_snippet, third.code_snippet}) == 3
    print("Status: PASS")

    print("\nTEST 4 - VALID LLM PLAN")
    student = student_for("LOOPS_02", 2, {"for_iteration": 2, "for_accumulator": 2})
    with patch(PLANNER_PATH, return_value=ExercisePlan(focus="for_accumulator", variant=5)):
        exercise, metadata = generate_hybrid_loop_exercise(student)
    assert metadata["planner"] == "llm" and metadata["llm_called"]
    assert not metadata["fallback_used"]
    assert metadata["focus"] == "for_accumulator"
    print("Status: PASS")

    print("\nTEST 5 - INVALID LLM PLAN")
    with patch(PLANNER_PATH, return_value=ExercisePlan(focus="for_indentation", variant=5)):
        plan, metadata = generate_plan(student)
    assert plan.focus in {"for_iteration", "for_accumulator"}
    assert metadata["fallback_used"]
    print("Status: PASS")

    print("\nTEST 6 - OFFLINE PLANNER")
    with patch(PLANNER_PATH, side_effect=ConnectionError("Simulated Ollama failure")):
        exercise, metadata = generate_hybrid_loop_exercise(student)
    assert metadata["fallback_used"]
    assert metadata["planner"] == "deterministic_fallback"
    assert actual_output(exercise.code_snippet) == exercise.expected_answer
    print("Status: PASS")

    print("\nLOOP GENERATOR TEST SUMMARY")
    print(f"Pedagogical combinations: {priority_count}/24")
    print(f"Template cases: {counts}/504")
    print("Test groups: 6/6")
    print(f"Execution time: {time.perf_counter() - start:.4f} s")
    print("All loop generator tests passed!")


if __name__ == "__main__":
    main()
