"""Integration regression tests for all registered hybrid generators; no real LLM calls."""

from tempfile import TemporaryDirectory
from pathlib import Path
from unittest.mock import patch

from src.models.learner import LearnerProfile, MasteryRecord
from src.skills.range_generator import RangePlan
from src.generators.planner import ExercisePlan
from src.generators.registry import GENERATORS
from src.guardrails.recovery import safe_generate_exercise, safe_assess_answer
from src.guardrails.exercise_quality import exercise_quality_issue, extract_range_signatures
from src.tools.data_loader import load_learning_objectives
from src.services.session_service import SessionService
from src.memory.repository import SessionRepository

RANGE_PLANNER = "src.skills.range_generator.generate_structured_response"
COMMON_PLANNER = "src.generators.planner.generate_structured_response"
LEGACY_GENERATOR = "src.guardrails.recovery.generate_exercise"
EXPLANATION_GENERATOR = "src.guardrails.recovery.generate_explanation"
TYPES = {1: "mcq", 2: "code_output", 3: "code_output"}


def make_student(objective, difficulty, mistakes):
    profile = LearnerProfile(name="Integration Student", level="intermediate",
        current_objective=objective, current_difficulty=difficulty,
        diagnostic_completed=True)
    profile.mastery[objective] = MasteryRecord(score=0.5, attempts=3,
        correct_answers=1, misconceptions=mistakes)
    return profile


def check_exercise(exercise, metadata, objective, difficulty):
    assert exercise.objective_id == objective
    assert exercise.difficulty == difficulty
    assert exercise.exercise_type == TYPES[difficulty]
    assert metadata["generation_method"] == "hybrid"
    assert metadata["answer_computed_by"] == "python"
    assert metadata["quality_check"] == "passed"
    assert metadata["actual_difficulty"] == difficulty
    assert exercise_quality_issue(exercise) is None
    if difficulty == 1:
        assert len(set(exercise.options)) == 3
        assert exercise.expected_answer in exercise.options
    else:
        assert not exercise.options


def main():
    objectives = load_learning_objectives()
    assert len(objectives) == len(GENERATORS)
    assert set(GENERATORS) == {objective.id for objective in objectives}
    print(f"\nTEST 1 - REGISTRY COVERAGE\nPassed: {len(objectives)}/{len(objectives)}")

    print("\nTEST 2 - ROUTING AND PRIORITIES")
    count = 0
    with (patch(RANGE_PLANNER) as range_llm,
          patch(COMMON_PLANNER) as common_llm,
          patch(LEGACY_GENERATOR) as legacy):
        for objective in objectives:
            for focus in objective.common_mistakes:
                for difficulty in (1, 2, 3):
                    profile = make_student(objective.id, difficulty, {focus: 3})
                    exercise, metadata = safe_generate_exercise(profile)
                    check_exercise(exercise, metadata, objective.id, difficulty)
                    assert metadata["focus"] == focus
                    assert not metadata["llm_called"]
                    assert not metadata["fallback_used"]
                    count += 1
            print(f"{objective.id}: PASS")
        range_llm.assert_not_called()
        common_llm.assert_not_called()
        legacy.assert_not_called()
    assert count == 3*sum(len(o.common_mistakes) for o in objectives)
    print(f"Passed: {count}/{count}")

    print("\nTEST 3 - FRESH EXERCISES AND DETERMINISTIC ASSESSMENT")
    for objective in objectives:
        focus = next(iter(objective.common_mistakes))
        profile = make_student(objective.id, 2, {focus: 3})
        first, _ = safe_generate_exercise(profile)
        second, _ = safe_generate_exercise(profile,
            lesson_text=first.code_snippet or first.question,
            previous_question=first.question,
            previous_code=first.code_snippet or "")
        if objective.id == "LOOPS_01":
            assert extract_range_signatures(first.code_snippet or first.question).isdisjoint(
                extract_range_signatures(second.code_snippet or second.question))
        else:
            assert first.code_snippet != second.code_snippet
        result = safe_assess_answer(profile, second, second.expected_answer)
        assert result.score == 1.0
        assert result.evaluation_method == "deterministic"
        print(f"{objective.id}: PASS")
    print(f"Passed: {len(objectives)}/{len(objectives)}")

    print("\nTEST 4 - VALID LLM PLAN (MOCKED)")
    for objective in objectives:
        focuses = list(objective.common_mistakes)[:2]
        profile = make_student(objective.id, 2, dict.fromkeys(focuses, 2))
        plan_class = RangePlan if objective.id == "LOOPS_01" else ExercisePlan
        path = RANGE_PLANNER if objective.id == "LOOPS_01" else COMMON_PLANNER
        with patch(path, return_value=plan_class(focus=focuses[1], variant=4)) as llm:
            exercise, metadata = safe_generate_exercise(profile)
            llm.assert_called_once()
        check_exercise(exercise, metadata, objective.id, 2)
        assert metadata["planner"] == "llm"
        assert metadata["focus"] == focuses[1]
        assert not metadata["fallback_used"]
    print(f"Passed: {len(objectives)}/{len(objectives)}")

    print("\nTEST 5 - OFFLINE PLANNING (MOCKED)")
    with (patch(RANGE_PLANNER, side_effect=ConnectionError("Offline")),
          patch(COMMON_PLANNER, side_effect=ConnectionError("Offline")),
          patch(LEGACY_GENERATOR) as legacy):
        for objective in objectives:
            focuses = list(objective.common_mistakes)[:2]
            profile = make_student(objective.id, 3, dict.fromkeys(focuses, 2))
            exercise, metadata = safe_generate_exercise(profile)
            check_exercise(exercise, metadata, objective.id, 3)
            assert metadata["fallback_used"]
            assert metadata["planner"] == "deterministic_fallback"
            assert metadata["focus"] in focuses
        legacy.assert_not_called()
    print(f"Passed: {len(objectives)}/{len(objectives)}")

    print("\nTEST 6 - LANGGRAPH AND SQLITE PERSISTENCE")
    # Deliberately seed one profile per objective to exercise every route.
    # This is an integration fixture, not a real diagnostic or learner study.
    with TemporaryDirectory() as directory:
        repository = SessionRepository(Path(directory) / "integration.db")
        service = SessionService(repository)
        with (patch(EXPLANATION_GENERATOR, side_effect=ConnectionError("Offline")),
              patch(RANGE_PLANNER) as range_llm,
              patch(COMMON_PLANNER) as common_llm,
              patch(LEGACY_GENERATOR) as legacy):
            for objective in objectives:
                state = service.create_session("Integration " + objective.id)
                profile = state["profile"]
                student_id = str(profile.student_id)
                profile.diagnostic_completed = True
                profile.current_objective = objective.id
                profile.current_difficulty = 1
                focus = next(iter(objective.common_mistakes))
                profile.mastery[objective.id] = MasteryRecord(score=0.5,
                    attempts=2, misconceptions={focus: 2})
                state["status"] = "ready_to_learn"
                repository.save_session(state)
                state = service.prepare_activity(student_id)
                restored = service.get_session(student_id)
                assert restored["status"] == "awaiting_answer"
                assert restored["exercise"] == state["exercise"]
                metadata = restored["trace"][-1]["details"]["recovery"]
                check_exercise(restored["exercise"], metadata, objective.id, 1)
                assert not metadata["fallback_used"]
                print(f"{objective.id}: PASS")
            range_llm.assert_not_called()
            common_llm.assert_not_called()
            legacy.assert_not_called()
    print(f"Passed: {len(objectives)}/{len(objectives)}")
    print("\nAll 6 hybrid integration test groups passed!")


if __name__ == "__main__":
    main()
