import time

from src.guardrails.content_validator import (
    validate_range_examples,
    guard_explanation
)

from src.models.explanation import ExplanationResult


def create_explanation(
    text: str,
    objective_id: str = "LOOPS_01"
) -> ExplanationResult:

    return ExplanationResult(
        objective_id=objective_id,
        learner_level="beginner",
        difficulty=1,
        explanation=text,
        targeted_misconceptions=[],
        sources=[f"{objective_id}.md"],
        retrieved_chunks=[f"{objective_id}_test"],
        model_name="qwen3:1.7b",
        retrieval_time=0.0,
        generation_time=0.0
    )


scenarios = [
    (
        "Correct range example",
        "list(range(4)) # Output: [0, 1, 2, 3]",
        "LOOPS_01",
        "verified_examples"
    ),
    (
        "Hallucinated range example",
        "list(range(4)) # Output: [0, 1, 2]",
        "LOOPS_01",
        "fallback"
    ),
    (
        "Correct range with step",
        "range(2, 10, 3) produces [2, 5, 8]",
        "LOOPS_01",
        "verified_examples"
    ),
    (
        "Correct negative step",
        "range(5, 0, -2) produces [5, 3, 1]",
        "LOOPS_01",
        "verified_examples"
    ),
    (
        "Invalid zero step",
        "range(0, 5, 0) produces []",
        "LOOPS_01",
        "fallback"
    ),
    (
        "Empty range",
        "list(range(0)) # Output: []",
        "LOOPS_01",
        "verified_examples"
    ),
    (
        "No verifiable example",
        "The stop value of range() is excluded.",
        "LOOPS_01",
        "fallback"
    ),
    (
        "Excessively large range",
        "range(100000) produces [0, 1, 2]",
        "LOOPS_01",
        "fallback"
    ),
    (
        "Multiple examples with one error",
        (
            "range(3) produces [0, 1, 2].\n"
            "range(4) produces [0, 1, 2]."
        ),
        "LOOPS_01",
        "fallback"
    ),
    (
        "Unsupported learning objective",
        "A function can return a value.",
        "FUNC_03",
        "not_covered"
    ),
    (
    "Incorrect range using is",
    "range(4) is [0, 1, 2]",
    "LOOPS_01",
    "fallback"
    ),
    (
        "Correct range using is",
        "range(4) is [0, 1, 2, 3]",
        "LOOPS_01",
        "verified_examples"
    ),
    (
        "Incorrect Markdown example",
        "**range(4)** is [0, 1, 2]",
        "LOOPS_01",
        "fallback"
    ),
    (
        "Incorrect range using arrow",
        "range(4) → [0, 1, 2]",
        "LOOPS_01",
        "fallback"
    ),
    (
        "Real agent hallucination regression",
        (
            "The stop value is excluded, "
            "so range(4) is [0, 1, 2].\n\n"
            "Correct example:\n"
            "list(range(2, 10, 3)) # [2, 5, 8]"
        ),
        "LOOPS_01",
        "fallback"
    )
]


passed = 0

start = time.perf_counter()


for name, text, objective_id, expected_status in scenarios:

    print("\n" + "=" * 50)
    print(f"TEST: {name}")
    print("=" * 50)

    original = create_explanation(
        text,
        objective_id
    )

    result, validation = guard_explanation(
        original
    )

    print(f"Original: {original.explanation}")
    print(f"Expected status: {expected_status}")
    print(f"Actual status: {validation['status']}")
    print(f"Checked examples: {validation['checked_examples']}")
    print(f"Fallback used: {validation['fallback_used']}")
    print(f"Issues: {validation['issues']}")

    checks = [
        validation["status"] == expected_status,
        validation["fallback_used"]
        == (expected_status == "fallback")
    ]

    if expected_status == "fallback":

        fallback_valid, _, _ = (
            validate_range_examples(
                result.explanation
            )
        )

        checks.extend([
            fallback_valid,
            result.model_name == "curated_fallback",
            result.explanation != original.explanation
        ])

    else:

        checks.append(
            result.explanation == original.explanation
        )

    if all(checks):

        passed += 1

        print("Status: PASS")

    else:

        print("Status: FAIL")


elapsed = time.perf_counter() - start


print("\n" + "=" * 50)
print("GUARDRAIL TEST SUMMARY")
print("=" * 50)

print(f"Passed: {passed}/{len(scenarios)}")

print(
    f"Accuracy: {passed / len(scenarios) * 100:.0f}%"
)

print(f"Total execution time: {elapsed:.4f} s")


assert passed == len(scenarios)