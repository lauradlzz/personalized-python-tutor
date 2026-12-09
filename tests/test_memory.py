import time

from pathlib import Path
from tempfile import TemporaryDirectory

from src.memory.repository import SessionRepository

from src.agent.graph import (
    agent,
    create_initial_state
)

from src.models.learner import LearnerProfile
from src.models.exercise import Exercise
from src.models.assessment import AssessmentResult
from src.models.adaptation import AdaptationResult

from src.tools.data_loader import (
    load_diagnostic_questions
)


def print_step(title: str):

    print("\n" + "=" * 50)
    print(title)
    print("=" * 50)


start = time.perf_counter()


# Use an isolated temporary database

with TemporaryDirectory() as temp_dir:

    db_path = Path(temp_dir) / "test_tutor.db"

    repository = SessionRepository(db_path)

    # ==========================================
    # STEP 1 - Create a learner
    # ==========================================

    print_step("STEP 1 - CREATE SESSION")

    state = create_initial_state("Student A")

    student_id = repository.save_session(state)

    print(f"Student ID: {student_id}")
    print(f"Status: {state['status']}")

    assert len(repository.list_sessions()) == 1

    print("Status: PASS")

    # ==========================================
    # STEP 2 - Complete the diagnostic
    # ==========================================

    print_step("STEP 2 - SAVE DIAGNOSTIC")

    questions = load_diagnostic_questions()

    answers = {
        question.exercise_id: question.expected_answer
        for question in questions
    }

    answers["DIAG_01"] = "0, 1, 2, 3, 4"

    state["command"] = "diagnose"

    state["diagnostic_answers"] = answers

    state = agent.invoke(state)

    repository.save_session(state)

    print(
        f"Current objective: "
        f"{state['profile'].current_objective}"
    )

    print(
        f"Mastery: "
        f"{state['profile'].mastery['LOOPS_01'].score:.0%}"
    )

    assert state["profile"].diagnostic_completed

    assert state["profile"].current_objective == "LOOPS_01"

    assert len(repository.list_sessions()) == 1

    print("Status: PASS")

    # ==========================================
    # STEP 3 - Simulate a generated exercise
    # ==========================================

    print_step("STEP 3 - SAVE ACTIVE EXERCISE")

    exercise = Exercise(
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

    state["exercise"] = exercise

    state["status"] = "awaiting_answer"

    repository.save_session(state)

    print(f"Exercise ID: {exercise.exercise_id}")
    print(f"Status: {state['status']}")

    print("Status: PASS")

    # ==========================================
    # STEP 4 - Simulate closing the application
    # ==========================================

    print_step("STEP 4 - RESTORE SESSION")

    del state
    del repository

    repository = SessionRepository(db_path)

    restored_state = repository.load_session(
        student_id
    )

    assert restored_state is not None

    assert isinstance(
        restored_state["profile"],
        LearnerProfile
    )

    assert isinstance(
        restored_state["exercise"],
        Exercise
    )

    assert restored_state["status"] == "awaiting_answer"

    assert restored_state["exercise"] == exercise

    print(
        f"Restored learner: "
        f"{restored_state['profile'].name}"
    )

    print(
        f"Restored question: "
        f"{restored_state['exercise'].question}"
    )

    print(
        f"Restored mastery: "
        f"{restored_state['profile'].mastery['LOOPS_01'].score:.0%}"
    )

    print("Status: PASS")

    # ==========================================
    # STEP 5 - Continue the learning session
    # ==========================================

    print_step("STEP 5 - RESUME LEARNING")

    restored_state["command"] = "submit_answer"

    restored_state["student_answer"] = (
        "0, 1, 2, 3, 4"
    )

    updated_state = agent.invoke(restored_state)

    repository.save_session(updated_state)

    decision = updated_state["adaptation"]

    print(f"Score: {updated_state['assessment'].score}")

    print(
        f"Previous mastery: "
        f"{decision.previous_mastery:.0%}"
    )

    print(
        f"Updated mastery: "
        f"{decision.updated_mastery:.0%}"
    )

    assert updated_state["assessment"].score == 1.0

    assert abs(
        decision.updated_mastery - 0.65
    ) < 0.0001

    print("Status: PASS")

    # ==========================================
    # STEP 6 - Verify saved progression
    # ==========================================

    print_step("STEP 6 - VERIFY PERSISTENCE")

    saved_state = repository.load_session(
        student_id
    )

    assert saved_state is not None

    assert isinstance(
        saved_state["assessment"],
        AssessmentResult
    )

    assert isinstance(
        saved_state["adaptation"],
        AdaptationResult
    )

    assert abs(
        saved_state["profile"].mastery["LOOPS_01"].score
        - 0.65
    ) < 0.0001

    assert saved_state["trace"] == updated_state["trace"]

    assert len(repository.list_sessions()) == 1

    print("Mastery successfully persisted.")
    print("Assessment successfully persisted.")
    print("Adaptation successfully persisted.")
    print("Execution trace successfully persisted.")

    print("Status: PASS")

    # ==========================================
    # STEP 7 - Multiple learners
    # ==========================================

    print_step("STEP 7 - MULTIPLE LEARNERS")

    second_state = create_initial_state("Student B")

    second_id = repository.save_session(second_state)

    sessions = repository.list_sessions()

    assert len(sessions) == 2

    assert student_id != second_id

    for session in sessions:

        print(
            f"{session['student_name']}: "
            f"{session['status']}"
        )

    assert repository.load_session(
        second_id
    )["profile"].diagnostic_completed is False

    print("Status: PASS")

    # ==========================================
    # STEP 8 - Delete a session
    # ==========================================

    print_step("STEP 8 - DELETE SESSION")

    deleted = repository.delete_session(second_id)

    assert deleted is True

    assert repository.load_session(second_id) is None

    assert len(repository.list_sessions()) == 1

    assert repository.load_session(student_id) is not None

    print("Session successfully deleted.")

    print("Status: PASS")


elapsed = time.perf_counter() - start

print("\n" + "=" * 50)
print("MEMORY TEST SUMMARY")
print("=" * 50)

print("Passed: 8/8")

print(f"Total execution time: {elapsed:.4f} s")

print("\nAll memory tests passed!")