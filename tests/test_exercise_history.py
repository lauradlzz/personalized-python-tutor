"""History and diversity regression tests, no real LLM calls."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from time import perf_counter

from src.models.learner import LearnerProfile, MasteryRecord
from src.generators.history import (
    get_history, priority_focuses, record_delivery, normalize_code,
)
from src.generators.registry import generate_registered_exercise
from src.generators.planner import ExercisePlan, generate_plan
from src.skills.range_generator import RangePlan, generate_range_plan
from src.guardrails.exercise_quality import extract_range_signatures
from src.tools.data_loader import load_learning_objectives

RANGE_LLM = "src.skills.range_generator.generate_structured_response"
COMMON_LLM = "src.generators.planner.generate_structured_response"


def student(objective, focus, difficulty=1):
    p = LearnerProfile(name="History test", current_objective=objective,
                       current_difficulty=difficulty, diagnostic_completed=True)
    p.mastery[objective] = MasteryRecord(score=0.5, attempts=2,
        progression_version=2, misconceptions={focus: 2},
        active_misconceptions={focus: 2})
    return p


def fingerprint(exercise):
    if exercise.objective_id == "LOOPS_01":
        return frozenset(extract_range_signatures(exercise.question + "\n" + (exercise.code_snippet or "")))
    return normalize_code(exercise.code_snippet or "")


def test_core():
    objectives = load_learning_objectives()
    count = 0
    # Keep attempts unchanged on purpose: only history prevents repetitions.
    with patch(RANGE_LLM) as range_llm, patch(COMMON_LLM) as common_llm:
        for objective in objectives:
            focus = next(iter(objective.common_mistakes))
            for difficulty in (1, 2, 3):
                p = student(objective.id, focus, difficulty)
                fingerprints = set()
                for _ in range(5):
                    exercise, metadata = generate_registered_exercise(p)
                    fp = fingerprint(exercise)
                    assert fp and fp not in fingerprints
                    fingerprints.add(fp)
                    assert metadata["focus"] == focus
                    record_delivery(p, exercise, focus)
                    count += 1
                assert len(get_history(p)) == 5
                assert p.mastery[objective.id].attempts == 2
        range_llm.assert_not_called()
        common_llm.assert_not_called()
    assert count == 15*len(objectives)
    print(f"TEST 1 - FULL HISTORY ACROSS OBJECTIVES: {count}/{count} PASS")

    # The same range parameters may not be reused merely by changing format.
    p = student("LOOPS_01", "range_start", 1)
    exercise, metadata = generate_registered_exercise(p)
    record_delivery(p, exercise, metadata["focus"])
    p.current_difficulty = 2
    second, metadata = generate_registered_exercise(p)
    assert fingerprint(second).isdisjoint(fingerprint(exercise))
    record_delivery(p, second, metadata["focus"])
    print("TEST 2 - CROSS-LEVEL REPETITION: PASS")

    # Serialization retains history; replay of the same event is idempotent.
    record_delivery(p, second, metadata["focus"])
    assert len(get_history(p)) == 2
    restored = LearnerProfile.model_validate_json(p.model_dump_json())
    assert restored == p
    third, _ = generate_registered_exercise(restored)
    assert fingerprint(third).isdisjoint(fingerprint(exercise) | fingerprint(second))
    legacy = LearnerProfile.model_validate({"name": "Legacy"})
    assert get_history(legacy) == []
    print("TEST 3 - SERIALIZATION AND DUPLICATE DELIVERY: PASS")

    # With no active errors, choose only the least-exposed focus at this level.
    for objective in objectives:
        focuses = list(objective.common_mistakes)
        p = student(objective.id, focuses[0])
        first, meta = generate_registered_exercise(p)
        record_delivery(p, first, meta["focus"])
        p.mastery[objective.id].active_misconceptions = {}
        assert set(priority_focuses(p, focuses)) == set(focuses[1:])
        planner = generate_range_plan if objective.id == "LOOPS_01" else generate_plan
        plan_class = RangePlan if objective.id == "LOOPS_01" else ExercisePlan
        llm_path = RANGE_LLM if objective.id == "LOOPS_01" else COMMON_LLM
        with patch(llm_path, return_value=plan_class(focus=focuses[0], variant=4)) as llm:
            plan, meta = planner(p)
            assert plan.focus in focuses[1:]
            if len(focuses) > 2:
                assert meta["fallback_used"]  # LLM picked an over-exposed focus.
                llm.assert_called_once()
            else:
                assert not meta["llm_called"]
                llm.assert_not_called()
        p.current_difficulty = 2
        assert set(priority_focuses(p, focuses)) == set(focuses)
        p.current_difficulty = 1
        p.mastery[objective.id].active_misconceptions = {focuses[0]: 1}
        assert priority_focuses(p, focuses) == [focuses[0]]
    print(f"TEST 4 - DIVERSITY AND ACTIVE MISCONCEPTION PRIORITY: {len(objectives)}/{len(objectives)} PASS")

    p = student("LOOPS_01", "range_start")
    # The current range_start template has 18 distinct signatures.
    for _ in range(18):
        exercise, meta = generate_registered_exercise(p)
        record_delivery(p, exercise, meta["focus"])
    try:
        generate_registered_exercise(p)
    except ValueError as error:
        assert "range parameters" in str(error)
    else:
        raise AssertionError("An exhausted pool must not silently repeat exercises.")
    assert len(get_history(p)) == 18
    print("TEST 5 - FINITE TEMPLATE POOL: PASS")


def test_persistence():
    from src.services.session_service import SessionService
    from src.memory.repository import SessionRepository
    with TemporaryDirectory() as directory:
        repository = SessionRepository(Path(directory) / "history.db")
        service = SessionService(repository)
        state = service.create_session("History integration")
        p = student("LOOPS_01", "range_upper_bound")
        p.student_id = state["profile"].student_id
        state["profile"] = p
        state["status"] = "ready_to_learn"
        repository.save_session(state)
        with patch("src.guardrails.recovery.generate_explanation", side_effect=ConnectionError("Offline")):
            state = service.prepare_activity(p.student_id)
        first = state["exercise"]
        restored = SessionService(repository).get_session(p.student_id)
        history = get_history(restored["profile"])
        assert len(history) == 1 and history[0].exercise_id == first.exercise_id
        assert restored["trace"][-1]["details"]["history_size"] == 1
        state = service.submit_answer(p.student_id, first.exercise_id, first.expected_answer)
        assert len(get_history(state["profile"])) == 1
        state = service.prepare_activity(p.student_id)
        assert len(get_history(state["profile"])) == 2
        assert fingerprint(state["exercise"]).isdisjoint(fingerprint(first))
        restored = SessionService(repository).get_session(p.student_id)
        assert len(get_history(restored["profile"])) == 2
    print("TEST 6 - LANGGRAPH AND SQLITE HISTORY: PASS")


def main():
    start = perf_counter()
    test_core()
    test_persistence()
    print("\nPassed: 6/6 test groups")
    print(f"Execution time: {perf_counter() - start:.4f} s")
    print("All exercise history tests passed!")


if __name__ == "__main__":
    main()
