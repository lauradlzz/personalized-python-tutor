import time

from config.settings import LLM_MODEL

from src.models.learner import (
    LearnerProfile,
    MasteryRecord
)

from src.guardrails.recovery import (
    safe_generate_explanation,
    safe_generate_exercise
)


scenarios = [
    {
        "objective": "LOOPS_01",
        "difficulty": 1,
        "mastery": 0.3,
        "misconceptions": {
            "range_upper_bound": 2
        }
    },
    {
        "objective": "LOOPS_01",
        "difficulty": 2,
        "mastery": 0.6,
        "misconceptions": {
            "range_step": 2
        }
    },
    {
        "objective": "LOOPS_02",
        "difficulty": 1,
        "mastery": 0.4,
        "misconceptions": {
            "for_iteration": 2
        }
    },
    {
        "objective": "FUNC_03",
        "difficulty": 3,
        "mastery": 0.7,
        "misconceptions": {
            "print_return_confusion": 2
        }
    }
]


explanation_fallbacks = 0

exercise_fallbacks = 0

failed_scenarios = 0

total_start = time.perf_counter()


print("=" * 60)
print(f"GENERATION BENCHMARK - {LLM_MODEL}")
print("=" * 60)


for index, scenario in enumerate(scenarios, start=1):

    print("\n" + "=" * 60)

    print(
        f"SCENARIO {index} - "
        f"{scenario['objective']} - "
        f"Difficulty {scenario['difficulty']}"
    )

    print("=" * 60)

    student = LearnerProfile(
        name="Benchmark Student",
        level="intermediate",
        current_objective=scenario["objective"],
        current_difficulty=scenario["difficulty"],
        diagnostic_completed=True
    )

    student.mastery[scenario["objective"]] = (
        MasteryRecord(
            score=scenario["mastery"],
            attempts=5,
            correct_answers=2,
            misconceptions=scenario["misconceptions"]
        )
    )

    try:

        # ======================================
        # EXPLANATION GENERATION
        # ======================================

        start = time.perf_counter()

        explanation, validation = (
            safe_generate_explanation(student)
        )

        explanation_time = (
            time.perf_counter() - start
        )

        print("\n--- EXPLANATION ---")

        print(explanation.explanation)

        print(
            f"\nFallback: "
            f"{validation['fallback_used']}"
        )

        print(
            f"Time: {explanation_time:.2f} s"
        )

        print(
            f"Issues: "
            f"{validation.get('issues', [])}"
        )

        if validation["fallback_used"]:

            explanation_fallbacks += 1

        # ======================================
        # EXERCISE GENERATION
        # ======================================

        start = time.perf_counter()

        exercise, recovery = safe_generate_exercise(
            student,
            lesson_text=explanation.explanation
        )

        exercise_time = (
            time.perf_counter() - start
        )

        print("\n--- EXERCISE ---")

        print(exercise.question)

        if exercise.code_snippet:

            print(exercise.code_snippet)

        for option in exercise.options:

            print(f"- {option}")

        print(
            f"\nExpected answer: "
            f"{exercise.expected_answer}"
        )

        print(
            f"Explanation: "
            f"{exercise.explanation}"
        )

        print(
            f"Misconceptions: "
            f"{exercise.misconceptions}"
        )

        print(
            f"Requested difficulty: "
            f"{scenario['difficulty']}"
        )

        print(
            f"Actual difficulty: "
            f"{exercise.difficulty}"
        )

        print(
            f"Fallback: "
            f"{recovery['fallback_used']}"
        )

        print(
            f"Time: {exercise_time:.2f} s"
        )

        print(
            f"Recovery reason: "
            f"{recovery.get('reason', 'None')}"
        )

        if recovery["fallback_used"]:

            exercise_fallbacks += 1

    except Exception as error:

        failed_scenarios += 1

        print(
            f"\nScenario failed: "
            f"{type(error).__name__}: {error}"
        )


total_time = time.perf_counter() - total_start


print("\n" + "=" * 60)
print("BENCHMARK SUMMARY")
print("=" * 60)

print(f"Model: {LLM_MODEL}")

print(f"Scenarios: {len(scenarios)}")

print(
    f"Explanation fallbacks: "
    f"{explanation_fallbacks}"
)

print(
    f"Exercise fallbacks: "
    f"{exercise_fallbacks}"
)

print(
    f"Failed scenarios: "
    f"{failed_scenarios}"
)

print(
    f"Total execution time: "
    f"{total_time:.2f} s"
)