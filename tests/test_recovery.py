import time

from unittest.mock import patch

from src.models.learner import (
    LearnerProfile,
    MasteryRecord
)

from src.models.exercise import Exercise

from src.guardrails.recovery import (
    safe_generate_explanation,
    safe_generate_exercise,
    safe_assess_answer,
    AssessmentUnavailableError
)

from src.agent.graph import (
    agent,
    create_initial_state
)


PLANNER_PATH = (
    "src.skills.range_generator."
    "generate_structured_response"
)


student = LearnerProfile(
    name="Student A",
    level="beginner",
    current_objective="LOOPS_01",
    current_difficulty=1,
    diagnostic_completed=True
)

student.mastery["LOOPS_01"] = MasteryRecord(
    score=0.5,
    attempts=2,
    correct_answers=1,
    misconceptions={
        "range_upper_bound": 1,
        "range_step": 1
    }
)


def print_step(title: str):

    print("\n" + "=" * 50)
    print(title)
    print("=" * 50)


start = time.perf_counter()


# ==========================================
# TEST 1 - EXPLANATION FALLBACK
# ==========================================

print_step("TEST 1 - EXPLANATION FALLBACK")

with patch(
    "src.guardrails.recovery.generate_explanation",
    side_effect=ConnectionError("Ollama unavailable")
):

    explanation, validation = safe_generate_explanation(
        student
    )

assert validation["fallback_used"] is True

assert explanation.model_name == "curated_fallback"

assert explanation.objective_id == "LOOPS_01"

assert explanation.retrieved_chunks == []

assert len(explanation.explanation) > 0

print(f"Model: {explanation.model_name}")

print(f"Sources: {explanation.sources}")

print("Status: PASS")


# ==========================================
# TEST 2 - HYBRID PLANNER FAILURE
# ==========================================

print_step("TEST 2 - HYBRID PLANNER FALLBACK")

with patch(
    PLANNER_PATH,
    side_effect=ConnectionError("Ollama unavailable")
):

    exercise, recovery = safe_generate_exercise(
        student,
        lesson_text=explanation.explanation
    )

assert recovery["fallback_used"] is True

assert recovery["planner"] == "deterministic_fallback"

assert recovery["generation_method"] == "hybrid"

assert recovery["source"] == "hybrid_range_generator"

assert recovery["llm_called"] is True

assert exercise.objective_id == "LOOPS_01"

assert exercise.expected_answer in exercise.options

assert exercise.difficulty == 1

assert "range_upper_bound" in (
    exercise.misconceptions.values()
)

print(f"Question: {exercise.question}")

print(f"Expected answer: {exercise.expected_answer}")

print(f"Recovery: {recovery}")

print("Status: PASS")


# ==========================================
# TEST 3 - TIMEOUT RECOVERY
# ==========================================

print_step("TEST 3 - TIMEOUT RECOVERY")

with patch(
    "src.guardrails.recovery.generate_explanation",
    side_effect=TimeoutError("Request timed out")
):

    explanation, validation = safe_generate_explanation(
        student
    )

assert validation["fallback_used"] is True

assert validation["error_type"] == "TimeoutError"

print(f"Error type: {validation['error_type']}")

print("Status: PASS")


# ==========================================
# TEST 4 - DETERMINISTIC ASSESSMENT
# ==========================================

print_step("TEST 4 - DETERMINISTIC ASSESSMENT")

assessment = safe_assess_answer(
    student,
    exercise,
    exercise.expected_answer
)

assert assessment.score == 1.0

assert assessment.evaluation_method == "deterministic"

print(f"Score: {assessment.score}")

print(f"Method: {assessment.evaluation_method}")

print("Status: PASS")


# ==========================================
# TEST 5 - OPEN ANSWER ASSESSMENT FAILURE
# ==========================================

print_step("TEST 5 - OPEN ANSWER ASSESSMENT FAILURE")

open_exercise = Exercise(
    objective_id="LOOPS_01",
    difficulty=3,
    exercise_type="open_question",
    question="Explain the stop parameter of range().",
    expected_answer="The stop value is excluded.",
    explanation="The stop parameter is an exclusive boundary."
)

original_profile = student.model_dump()

with patch(
    "src.guardrails.recovery.assess_answer",
    side_effect=ConnectionError("Ollama unavailable")
):

    try:

        safe_assess_answer(
            student,
            open_exercise,
            "The stop value is excluded."
        )

    except AssessmentUnavailableError as error:

        print(f"Controlled error: {error}")

    else:

        raise AssertionError(
            "Expected AssessmentUnavailableError."
        )

assert student.model_dump() == original_profile

print("Mastery unchanged.")

print("Status: PASS")


# ==========================================
# TEST 6 - OFFLINE WORKFLOW
# ==========================================

print_step("TEST 6 - OFFLINE WORKFLOW")

state = create_initial_state("Offline Student")

state["profile"] = student.model_copy(deep=True)

state["status"] = "ready_to_learn"

state["command"] = "prepare"

with (
    patch(
        "src.guardrails.recovery.generate_explanation",
        side_effect=ConnectionError(
            "Ollama unavailable"
        )
    ),
    patch(
        PLANNER_PATH,
        side_effect=ConnectionError(
            "Ollama unavailable"
        )
    )
):

    state = agent.invoke(state)

    assert state["status"] == "awaiting_answer"

    assert state["explanation"].model_name == (
        "curated_fallback"
    )

    state["command"] = "submit_answer"

    state["student_answer"] = (
        state["exercise"].expected_answer
    )

    state = agent.invoke(state)

assert state["assessment"].score == 1.0

assert state["status"] == "ready_to_learn"

assert abs(
    state["profile"].mastery["LOOPS_01"].score
    - 0.65
) < 0.0001

assert state["trace"][0]["details"]["guardrail"][
    "fallback_used"
] is True

practice_metadata = state["trace"][1][
    "details"
]["recovery"]

assert practice_metadata["generation_method"] == (
    "hybrid"
)

assert practice_metadata["fallback_used"] is True

assert practice_metadata["planner"] == (
    "deterministic_fallback"
)

print(f"Updated mastery: {state['adaptation'].updated_mastery:.0%}")

print(
    f"Executed nodes: "
    f"{[event['node'] for event in state['trace']]}"
)

print("Status: PASS")


# ==========================================
# SUMMARY
# ==========================================

elapsed = time.perf_counter() - start

print("\n" + "=" * 50)
print("RECOVERY TEST SUMMARY")
print("=" * 50)

print("Passed: 6/6")

print(f"Total execution time: {elapsed:.4f} s")

print("\nAll recovery tests passed!")