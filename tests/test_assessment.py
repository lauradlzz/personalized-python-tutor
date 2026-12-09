import time

from src.models.learner import LearnerProfile
from src.models.exercise import Exercise

from src.skills.assessment import assess_answer


student = LearnerProfile(
    name="Student A",
    level="beginner",
    diagnostic_completed=True
)


# ==========================================
# TEST 1 - Multiple-choice question
# ==========================================

mcq = Exercise(
    objective_id="LOOPS_01",
    difficulty=1,
    exercise_type="mcq",
    question="What values does range(5) generate?",
    options=[
        "0, 1, 2, 3, 4",
        "0, 1, 2, 3, 4, 5",
        "1, 2, 3, 4, 5"
    ],
    expected_answer="0, 1, 2, 3, 4",
    explanation=(
        "range(5) starts at 0 and excludes 5."
    ),
    misconceptions={
        "0, 1, 2, 3, 4, 5": "range_upper_bound",
        "1, 2, 3, 4, 5": "range_start"
    }
)


# ==========================================
# TEST 2 - Open question
# ==========================================

open_question = Exercise(
    objective_id="FUNC_03",
    difficulty=3,
    exercise_type="open_question",
    question="Explain the difference between print() and return.",
    expected_answer=(
        "print() displays a value on the screen, "
        "whereas return sends a value back to the "
        "caller and ends the function call."
    ),
    explanation=(
        "Printed values are displayed, while returned "
        "values can be stored and reused."
    )
)


# ==========================================
# Evaluation scenarios
# ==========================================

scenarios = [
    (
        "Correct MCQ",
        mcq,
        "0, 1, 2, 3, 4",
        1.0
    ),
    (
        "Incorrect MCQ",
        mcq,
        "0, 1, 2, 3, 4, 5",
        0.0
    ),
    (
        "Correct open answer",
        open_question,
        "Print shows information on the screen. "
        "Return sends a value back to the caller "
        "and exits the function.",
        1.0
    ),
    (
        "Partially correct open answer",
        open_question,
        "Return stops the function.",
        0.5
    ),
    (
        "Incorrect open answer",
        open_question,
        "Print and return both display values "
        "on the screen.",
        0.0
    )
]


passed = 0


for name, exercise, answer, expected_score in scenarios:

    print("\n" + "=" * 50)
    print(f"TEST: {name}")
    print("=" * 50)

    start = time.perf_counter()

    result = assess_answer(
        student,
        exercise,
        answer
    )

    elapsed = time.perf_counter() - start

    print(f"Question: {exercise.question}")
    print(f"Student answer: {answer}")
    print(f"Expected score: {expected_score}")
    print(f"Actual score: {result.score}")
    print(f"Feedback: {result.feedback}")
    print(f"Misconceptions: {result.misconceptions}")
    print(f"Method: {result.evaluation_method}")
    print(f"Execution time: {elapsed:.2f} s")

    if result.score == expected_score:

        print("Status: PASS")
        passed += 1

    else:

        print("Status: FAIL")


print("\n" + "=" * 50)
print("ASSESSMENT TEST SUMMARY")
print("=" * 50)

print(f"Passed: {passed}/{len(scenarios)}")

print(
    f"Accuracy: {passed / len(scenarios) * 100:.0f}%"
)