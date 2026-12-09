import time
import sys

from unittest.mock import patch

from src.models.learner import (
    LearnerProfile,
    MasteryRecord
)

from src.skills.range_generator import (
    RangePlan,
    RANGE_FOCUS_IDS,
    build_range_exercise,
    generate_range_plan,
    generate_hybrid_range_exercise
)

from src.guardrails.exercise_quality import (
    exercise_quality_issue,
    extract_range_signatures
)


LESSON = """
list(range(4))  # [0, 1, 2, 3]

list(range(2, 10, 3))  # [2, 5, 8]

list(range(10, 0, -2))  # [10, 8, 6, 4, 2]
"""


PLANNER_PATH = (
    "src.skills.range_generator."
    "generate_structured_response"
)


def create_student(
    difficulty,
    misconceptions
):

    student = LearnerProfile(
        name="Test Student",
        level="intermediate",
        current_objective="LOOPS_01",
        current_difficulty=difficulty,
        diagnostic_completed=True
    )

    student.mastery["LOOPS_01"] = MasteryRecord(
        score=0.5,
        attempts=3,
        correct_answers=1,
        misconceptions=misconceptions
    )

    return student


start = time.perf_counter()


# ==========================================
# TEST 1 - PEDAGOGICAL PRIORITIES
# ==========================================

print("\nTEST 1 - PEDAGOGICAL PRIORITIES")

passed = 0

with patch(PLANNER_PATH) as mocked_llm:

    for focus in RANGE_FOCUS_IDS:

        for difficulty in (1, 2, 3):

            student = create_student(
                difficulty,
                {focus: 3}
            )

            exercise, metadata = (
                generate_hybrid_range_exercise(
                    student,
                    lesson_text=LESSON
                )
            )

            assert metadata["focus"] == focus

            assert metadata["fallback_used"] is False

            assert metadata["llm_called"] is False

            assert exercise.difficulty == difficulty

            print(
                f"{focus} - Level {difficulty}: PASS"
            )

            passed += 1

    mocked_llm.assert_not_called()

assert passed == 9

print("Passed: 9/9")


# ==========================================
# TEST 2 - ALL TEMPLATE VARIANTS
# ==========================================

print("\nTEST 2 - TEMPLATE VARIANTS")

passed = 0

expected_types = {
    1: "mcq",
    2: "code_output",
    3: "open_question"
}


for focus in RANGE_FOCUS_IDS:

    for difficulty in (1, 2, 3):

        student = create_student(
            difficulty,
            {focus: 3}
        )

        for variant in range(21):

            plan = RangePlan(
                focus=focus,
                variant=variant
            )

            exercise = build_range_exercise(
                student,
                plan,
                lesson_text=LESSON
            )

            signatures = extract_range_signatures(
                exercise.question
                + "\n"
                + (exercise.code_snippet or "")
            )

            assert len(signatures) == 1

            parameters = next(iter(signatures))

            correct_answer = str(
                list(range(*parameters))
            )

            assert exercise.exercise_type == (
                expected_types[difficulty]
            )

            assert exercise_quality_issue(
                exercise,
                lesson_text=LESSON
            ) is None

            if difficulty in (1, 2):

                assert exercise.expected_answer == (
                    correct_answer
                )

            else:

                assert correct_answer in (
                    exercise.expected_answer
                )

            if difficulty == 1:

                assert len(set(exercise.options)) == 3

                assert exercise.expected_answer in (
                    exercise.options
                )

            if difficulty == 2:

                assert exercise.code_snippet

            if difficulty == 3:

                assert exercise.options == []

            if focus == "range_start":

                assert parameters[0] == 0

                assert parameters[2] == 1

            if focus == "range_step":

                assert abs(parameters[2]) > 1

            passed += 1

assert passed == 189

print("Passed: 189/189")


# ==========================================
# TEST 3 - VALID LLM DECISION
# ==========================================

print("\nTEST 3 - VALID LLM DECISION")

student = create_student(
    2,
    {
        "range_start": 2,
        "range_step": 2
    }
)

with patch(
    PLANNER_PATH,
    return_value=RangePlan(
        focus="range_step",
        variant=5
    )
):

    plan, metadata = generate_range_plan(student)

assert plan.focus == "range_step"

assert metadata["planner"] == "llm"

assert metadata["llm_called"] is True

assert metadata["fallback_used"] is False

print("Status: PASS")


# ==========================================
# TEST 4 - IRRELEVANT LLM DECISION
# ==========================================

print("\nTEST 4 - IRRELEVANT LLM DECISION")

with patch(
    PLANNER_PATH,
    return_value=RangePlan(
        focus="range_upper_bound",
        variant=5
    )
):

    plan, metadata = generate_range_plan(student)

assert plan.focus in (
    "range_start",
    "range_step"
)

assert metadata["fallback_used"] is True

assert metadata["planner"] == (
    "deterministic_fallback"
)

print(f"Selected focus: {plan.focus}")

print("Status: PASS")


# ==========================================
# TEST 5 - LLM UNAVAILABLE
# ==========================================

print("\nTEST 5 - LLM UNAVAILABLE")

with patch(
    PLANNER_PATH,
    side_effect=ConnectionError(
        "Simulated Ollama failure"
    )
):

    exercise, metadata = (
        generate_hybrid_range_exercise(
            student,
            lesson_text=LESSON
        )
    )

assert metadata["fallback_used"] is True

assert exercise_quality_issue(
    exercise,
    lesson_text=LESSON
) is None

print("Status: PASS")


# ==========================================
# TEST 6 - PREVIOUS EXERCISE REPETITION
# ==========================================

print("\nTEST 6 - PREVIOUS EXERCISE REPETITION")

student = create_student(
    1,
    {"range_upper_bound": 3}
)

first_exercise, _ = (
    generate_hybrid_range_exercise(
        student,
        lesson_text=LESSON
    )
)

second_exercise, _ = (
    generate_hybrid_range_exercise(
        student,
        lesson_text=LESSON,
        previous_question=first_exercise.question,
        previous_code=first_exercise.code_snippet or ""
    )
)

first_signatures = extract_range_signatures(
    first_exercise.question
)

second_signatures = extract_range_signatures(
    second_exercise.question
)

assert first_signatures.isdisjoint(
    second_signatures
)

print(f"First: {first_exercise.question}")

print(f"Second: {second_exercise.question}")

print("Status: PASS")


# ==========================================
# OPTIONAL - REAL LLM TEST
# ==========================================

if "--live" in sys.argv:

    print("\nLIVE TEST - REAL LLM PLANNER")

    student = create_student(
        2,
        {
            "range_start": 2,
            "range_step": 2
        }
    )

    exercise, metadata = (
        generate_hybrid_range_exercise(
            student,
            lesson_text=LESSON
        )
    )

    assert metadata["focus"] in (
        "range_start",
        "range_step"
    )

    print(f"Question: {exercise.question}")

    print(exercise.code_snippet)

    print(f"Expected answer: {exercise.expected_answer}")

    print(f"Metadata: {metadata}")

    print("Status: PASS")


# ==========================================
# SUMMARY
# ==========================================

elapsed = time.perf_counter() - start

print("\n" + "=" * 60)

print("RANGE POLICY TEST SUMMARY")

print("=" * 60)

print("Pedagogical combinations: 9/9")

print("Template variants: 189/189")

print("Test groups: 6/6")

print(f"Execution time: {elapsed:.4f} s")

print("\nAll range policy tests passed!")