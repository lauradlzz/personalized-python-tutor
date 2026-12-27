import time

from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from src.services.session_service import SessionService
from src.memory.repository import SessionRepository

from src.models.exercise import Exercise

from src.guardrails.recovery import (
    AssessmentUnavailableError
)

from src.tools.data_loader import (
    load_diagnostic_questions, load_learning_objectives
)


def print_step(title: str):

    print("\n" + "=" * 50)
    print(title)
    print("=" * 50)


start = time.perf_counter()


with TemporaryDirectory() as temp_dir:

    db_path = Path(temp_dir) / "test_service.db"

    repository = SessionRepository(db_path)

    service = SessionService(repository)

    # ==========================================
    # TEST 1 - Session creation
    # ==========================================

    print_step("TEST 1 - SESSION CREATION")

    state = service.create_session("Student A")

    student_id = str(state["profile"].student_id)

    saved_state = service.get_session(student_id)

    assert saved_state["status"] == (
        "awaiting_diagnostic"
    )

    assert len(service.list_sessions()) == 1

    print(f"Student ID: {student_id}")
    print("Status: PASS")

    # ==========================================
    # TEST 2 - Automatic diagnostic persistence
    # ==========================================

    print_step("TEST 2 - AUTOMATIC DIAGNOSTIC SAVE")

    questions = load_diagnostic_questions()

    answers = {
        question.exercise_id: question.expected_answer
        for question in questions
    }

    answers["DIAG_01"] = "0, 1, 2, 3, 4"

    state = service.complete_diagnostic(
        student_id,
        answers
    )

    saved_state = service.get_session(student_id)

    assert saved_state["profile"].diagnostic_completed

    assert saved_state["status"] == "ready_to_learn"

    assert saved_state["profile"].mastery[
        "LOOPS_01"
    ].score == 0.5

    print("Diagnostic automatically saved.")
    print("Status: PASS")

    # ==========================================
    # TEST 3 - Automatic activity persistence
    # ==========================================

    print_step("TEST 3 - AUTOMATIC ACTIVITY SAVE")

    with (
        patch(
            "src.guardrails.recovery.generate_explanation",
            side_effect=ConnectionError(
                "Simulated offline mode"
            )
        ),
        patch(
            "src.guardrails.recovery.generate_exercise",
            side_effect=ConnectionError(
                "Simulated offline mode"
            )
        )
    ):

        state = service.prepare_activity(student_id)

    saved_state = service.get_session(student_id)

    assert saved_state["status"] == "awaiting_answer"

    assert saved_state["exercise"] == state["exercise"]

    exercise = saved_state["exercise"]

    print(f"Question: {exercise.question}")
    print("Activity automatically saved.")
    print("Status: PASS")

    # ==========================================
    # TEST 4 - Automatic adaptation persistence
    # ==========================================

    print_step("TEST 4 - AUTOMATIC ADAPTATION SAVE")

    state = service.submit_answer(
        student_id,
        exercise.exercise_id,
        exercise.expected_answer
    )

    saved_state = service.get_session(student_id)

    assert saved_state["assessment"].score == 1.0

    assert saved_state["status"] == "ready_to_learn"

    assert abs(
        saved_state["profile"].mastery[
            "LOOPS_01"
        ].score - 0.65
    ) < 0.0001

    print("Mastery: 65%")
    print("Adaptation automatically saved.")
    print("Status: PASS")

    # ==========================================
    # TEST 5 - Duplicate answer protection
    # ==========================================

    print_step("TEST 5 - DUPLICATE ANSWER PROTECTION")

    try:

        service.submit_answer(
            student_id,
            exercise.exercise_id,
            exercise.expected_answer
        )

    except ValueError as error:

        print(f"Controlled rejection: {error}")

    else:

        raise AssertionError(
            "Duplicate answer should be rejected."
        )

    saved_state = service.get_session(student_id)

    assert abs(
        saved_state["profile"].mastery[
            "LOOPS_01"
        ].score - 0.65
    ) < 0.0001

    print("Mastery unchanged.")
    print("Status: PASS")

    # ==========================================
    # TEST 6 - Session summary
    # ==========================================

    print_step("TEST 6 - SESSION SUMMARY")

    summary = service.get_session_summary(student_id)

    assert summary["exercises_completed"] == 1

    assert summary["correct_exercises"] == 1

    assert summary["total_objectives"] == len(load_learning_objectives())

    print(f"Student: {summary['student_name']}")
    print(f"Level: {summary['level']}")

    print(
        f"Average mastery: "
        f"{summary['average_mastery']:.1%}"
    )

    print(
        f"Mastered objectives: "
        f"{len(summary['mastered_objectives'])}"
        f"/{summary['total_objectives']}"
    )

    print(
        f"Exercises completed: "
        f"{summary['exercises_completed']}"
    )

    print("Status: PASS")

    # ==========================================
    # TEST 7 - Stale exercise and failure recovery
    # ==========================================

    print_step("TEST 7 - ASSESSMENT FAILURE RECOVERY")

    # Prepare a controlled open-question fixture

    state = service.get_session(student_id)

    state["profile"].current_difficulty = 3

    repository.save_session(state)

    open_exercise = Exercise(
        objective_id="LOOPS_01",
        difficulty=3,
        exercise_type="open_question",
        question="Explain the stop parameter of range().",
        expected_answer="The stop value is excluded.",
        explanation="The stop parameter is an exclusive boundary."
    )

    with patch(
        "src.agent.nodes.safe_generate_exercise",
        return_value=(
            open_exercise,
            {
                "status": "generated",
                "fallback_used": False,
                "model": "test_fixture"
            }
        )
    ):

        state = service.prepare_activity(student_id)

    # Verify that an old exercise ID is rejected

    try:

        service.submit_answer(
            student_id,
            exercise.exercise_id,
            exercise.expected_answer
        )

    except ValueError as error:

        print(f"Outdated exercise rejected: {error}")

    else:

        raise AssertionError(
            "Outdated exercise should be rejected."
        )

    original_profile = state["profile"].model_dump()

    # Simulate an assessment failure

    with patch(
        "src.guardrails.recovery.assess_practice_answer",
        side_effect=ConnectionError(
            "Simulated Ollama failure"
        )
    ):

        try:

            service.submit_answer(
                student_id,
                open_exercise.exercise_id,
                "The stop value is excluded."
            )

        except AssessmentUnavailableError as error:

            print(f"Controlled failure: {error}")

        else:

            raise AssertionError(
                "Expected assessment failure."
            )

    restored_state = service.get_session(student_id)

    assert restored_state["status"] == "awaiting_answer"

    assert restored_state["profile"].model_dump() == (
        original_profile
    )

    assert restored_state["exercise"] == open_exercise

    assert restored_state["assessment"] is None

    trace = service.get_trace(student_id)

    assert trace[-1]["node"] == "assess_failed"

    assert trace[-1]["details"]["mastery_updated"] is False

    print("Failure trace saved.")
    print("Exercise remains available.")
    print("Mastery unchanged.")
    print("Status: PASS")

    # ==========================================
    # TEST 8 - Restore session in a new service
    # ==========================================

    print_step("TEST 8 - SESSION RESTORATION")

    new_repository = SessionRepository(db_path)

    new_service = SessionService(new_repository)

    state = new_service.get_session(student_id)

    assert state["status"] == "awaiting_answer"

    assert state["exercise"] == open_exercise

    assert len(new_service.list_sessions()) == 1

    assert state["trace"][-1]["node"] == "assess_failed"

    print("Session successfully restored.")
    print("Status: PASS")


elapsed = time.perf_counter() - start

print("\n" + "=" * 50)
print("SESSION SERVICE TEST SUMMARY")
print("=" * 50)

print("Passed: 8/8")

print(f"Total execution time: {elapsed:.4f} s")

print("\nAll session service tests passed!")