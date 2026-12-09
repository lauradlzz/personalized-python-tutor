import time

from src.models.learner import (
    LearnerProfile,
    MasteryRecord
)

from src.skills.range_generator import (
    generate_hybrid_range_exercise
)

from src.guardrails.exercise_quality import (
    extract_range_signatures
)


lesson = """
Examples:

list(range(4))  # [0, 1, 2, 3]

list(range(2, 10, 3))  # [2, 5, 8]

list(range(10, 0, -2))  # [10, 8, 6, 4, 2]
"""


scenarios = [
    (
        1,
        "range_upper_bound"
    ),
    (
        2,
        "range_step"
    ),
    (
        3,
        "range_start"
    )
]


total_start = time.perf_counter()

fallbacks = 0

passed = 0


for difficulty, misconception in scenarios:

    print("\n" + "=" * 60)

    print(
        f"DIFFICULTY {difficulty} "
        f"- {misconception}"
    )

    print("=" * 60)

    student = LearnerProfile(
        name="Student A",
        level="intermediate",
        current_objective="LOOPS_01",
        current_difficulty=difficulty,
        diagnostic_completed=True
    )

    student.mastery["LOOPS_01"] = MasteryRecord(
        score=0.5,
        attempts=3,
        correct_answers=1,
        misconceptions={
            misconception: 3
        }
    )

    start = time.perf_counter()

    exercise, metadata = (
        generate_hybrid_range_exercise(
            student,
            lesson_text=lesson
        )
    )

    elapsed = time.perf_counter() - start

    print(f"\nQuestion: {exercise.question}")

    if exercise.code_snippet:

        print(exercise.code_snippet)

    for option in exercise.options:

        print(f"- {option}")

    print(
        f"\nExpected answer: "
        f"{exercise.expected_answer}"
    )

    print(f"Explanation: {exercise.explanation}")

    print(
        f"Exercise type: "
        f"{exercise.exercise_type}"
    )

    print(
        f"Misconceptions: "
        f"{exercise.misconceptions}"
    )

    print(f"Metadata: {metadata}")

    print(f"Execution time: {elapsed:.2f} s")

    # ======================================
    # QUALITY CHECKS
    # ======================================

    signatures = extract_range_signatures(
        exercise.question
        + "\n"
        + (exercise.code_snippet or "")
    )

    lesson_signatures = extract_range_signatures(
        lesson
    )

    assert signatures

    assert signatures.isdisjoint(
        lesson_signatures
    )

    assert exercise.difficulty == difficulty

    assert len(signatures) == 1

    # Verify the computed answer

    parameters = next(iter(signatures))

    correct_values = str(
        list(range(*parameters))
    )

    if difficulty in (1, 2):

        assert exercise.expected_answer == correct_values

    else:

        assert correct_values in exercise.expected_answer

    # Verify exercise format

    if difficulty == 1:

        assert exercise.exercise_type == "mcq"

        assert len(set(exercise.options)) == 3

        assert exercise.expected_answer in exercise.options

    elif difficulty == 2:

        assert exercise.exercise_type == "code_output"

        assert exercise.code_snippet

    else:

        assert exercise.exercise_type == "open_question"

        assert exercise.options == []

    if metadata["fallback_used"]:

        fallbacks += 1

    print(
        f"Targeted misconception respected: "
        f"{metadata['focus'] == misconception}"
    )

    passed += 1

    print("Status: PASS")


total_time = time.perf_counter() - total_start


print("\n" + "=" * 60)

print("HYBRID GENERATION SUMMARY")

print("=" * 60)

print(f"Passed: {passed}/{len(scenarios)}")

print(f"Planner fallbacks: {fallbacks}")

print(f"Total execution time: {total_time:.2f} s")