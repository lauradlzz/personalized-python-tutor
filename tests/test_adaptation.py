"""Regression tests for the V2 adaptation policy (no Ollama calls)."""

from uuid import uuid4
from math import isclose
from time import perf_counter

from src.models.learner import LearnerProfile, MasteryRecord, PracticeLevelRecord
from src.models.assessment import AssessmentResult
from src.skills.diagnostic import run_diagnostic
from src.skills.adaptation import (
    adapt_learning, is_objective_mastered, select_next_objective,
    PRACTICE_CORRECT_REQUIRED,
)
from src.tools.data_loader import load_diagnostic_questions, load_learning_objectives


OBJECTIVE = "LOOPS_01"


def diagnostic_profile(all_correct=False):
    questions = load_diagnostic_questions()
    answers = {q.exercise_id: q.expected_answer for q in questions}
    if not all_correct:
        question = next(q for q in questions if q.objective_id == OBJECTIVE)
        answers[question.exercise_id] = next(option for option in question.options if option != question.expected_answer)
    profile, _ = run_diagnostic(LearnerProfile(name="Progression Student"), answers)
    return profile


def answer(profile, score=1.0, mistakes=()):
    assessment = AssessmentResult(
        exercise_id=str(uuid4()), objective_id=profile.current_objective,
        student_answer="Test answer", score=score, feedback="Test feedback",
        misconceptions=list(mistakes), evaluation_method="deterministic",
    )
    return adapt_learning(profile, assessment)


def practice(profile, level):
    return profile.mastery[OBJECTIVE].practice_by_level[level]


def main():
    start = perf_counter()
    profile = diagnostic_profile()
    record = profile.mastery[OBJECTIVE]
    assert record.diagnostic_score == 0.5
    assert record.diagnostic_attempts == 2
    assert record.diagnostic_correct_answers == 1
    assert not record.practice_by_level
    assert profile.current_objective == OBJECTIVE
    assert profile.current_difficulty == 1
    assert sum(is_objective_mastered(profile, item.id) for item in load_learning_objectives()) == len(load_learning_objectives())-1
    print("TEST 1 - SEPARATE DIAGNOSTIC AND PRACTICE: PASS")

    before = profile.model_dump()
    first, decision = answer(profile)
    assert profile.model_dump() == before
    assert isclose(first.mastery[OBJECTIVE].score, 0.65)
    assert first.current_difficulty == 1
    assert practice(first, 1).consecutive_correct == 1
    assert not practice(first, 1).validated
    assert first.mastery[OBJECTIVE].diagnostic_score == 0.5
    assert first.mastery[OBJECTIVE].diagnostic_attempts == 2
    assert decision.next_action == "practice"
    print("TEST 2 - FIRST CORRECT ANSWER DOES NOT ADVANCE: PASS")

    second, _ = answer(first)
    assert second.current_difficulty == 1
    assert practice(second, 1).consecutive_correct == 2
    third, decision = answer(second)
    assert third.current_difficulty == 2
    assert practice(third, 1).validated
    assert isclose(third.mastery[OBJECTIVE].score, 0.8285)
    assert not is_objective_mastered(third, OBJECTIVE)
    print("TEST 3 - THREE ANSWERS REQUIRED AT LEVEL ONE: PASS")

    level2, _ = answer(third)
    assert level2.current_difficulty == 2
    assert practice(level2, 2).consecutive_correct == 1
    assert practice(level2, 1).consecutive_correct == 3
    level2, _ = answer(level2)
    level3, _ = answer(level2)
    assert level3.current_difficulty == 3
    assert practice(level3, 2).validated
    assert not is_objective_mastered(level3, OBJECTIVE)
    print("TEST 4 - INDEPENDENT LEVEL TWO STREAK: PASS")

    final = level3
    for _ in range(2):
        final, decision = answer(final)
        assert decision.next_action == "practice"
        assert final.current_objective == OBJECTIVE
    final, decision = answer(final)
    assert decision.next_action == "completed"
    assert final.current_objective is None
    assert is_objective_mastered(final, OBJECTIVE)
    assert all(practice(final, level).validated for level in (1, 2, 3))
    assert final.mastery[OBJECTIVE].score >= 0.8
    print("TEST 5 - FINAL LEVEL AND CURRICULUM COMPLETION: PASS")

    reset, decision = answer(second, 0.0)
    assert reset.current_difficulty == 1
    assert practice(reset, 1).consecutive_correct == 0
    assert practice(reset, 1).correct_answers == 2
    assert practice(reset, 1).attempts == 3
    assert not practice(reset, 1).validated
    reset, _ = answer(reset)
    assert practice(reset, 1).consecutive_correct == 1
    assert reset.current_difficulty == 1
    partial, _ = answer(level2, 0.5)
    assert partial.current_difficulty == 2
    assert practice(partial, 2).consecutive_correct == 0
    assert practice(partial, 1).validated
    print("TEST 6 - WRONG/PARTIAL ANSWERS RESET ONLY ACTIVE STREAK: PASS")

    low = level3.model_copy(deep=True)
    low.mastery[OBJECTIVE].score = 0.0
    for _ in range(3):
        low, _ = answer(low)
    assert practice(low, 3).consecutive_correct == 3
    assert low.mastery[OBJECTIVE].score < 0.8
    assert low.current_difficulty == 3
    assert not is_objective_mastered(low, OBJECTIVE)
    assert not practice(low, 3).validated
    for _ in range(2):
        low, _ = answer(low)
    assert is_objective_mastered(low, OBJECTIVE)
    assert low.current_objective is None
    print("TEST 7 - FINAL MASTERY THRESHOLD: PASS")

    repeated = diagnostic_profile()
    repeated.mastery[OBJECTIVE].misconceptions["range_upper_bound"] = 1
    repeated, decision = answer(repeated, 0.0, ["range_upper_bound"])
    assert decision.next_action == "remediation"
    assert "range_upper_bound" in decision.targeted_misconceptions
    assert repeated.current_difficulty == 1
    assert practice(repeated, 1).consecutive_correct == 0
    print("TEST 8 - REMEDIATION: PASS")

    all_correct = diagnostic_profile(all_correct=True)
    assert all_correct.current_objective is None
    assert all(is_objective_mastered(all_correct, item.id) for item in load_learning_objectives())
    blocked = LearnerProfile(name="Prerequisite test", diagnostic_completed=True)
    assert select_next_objective(blocked) in [item.id for item in load_learning_objectives() if not item.prerequisites]
    print("TEST 9 - DIAGNOSTIC EXEMPTION AND PREREQUISITES: PASS")

    old = LearnerProfile(name="Legacy Student", current_objective=OBJECTIVE,
                         diagnostic_completed=True, current_difficulty=2)
    old.mastery[OBJECTIVE] = MasteryRecord(score=0.5, attempts=5, correct_answers=3, consecutive_correct=2)
    upgraded, _ = answer(old)
    assert upgraded.mastery[OBJECTIVE].progression_version == 2
    assert upgraded.mastery[OBJECTIVE].diagnostic_score is None
    assert upgraded.mastery[OBJECTIVE].attempts == 6
    assert upgraded.current_difficulty == 1
    assert practice(upgraded, 2).consecutive_correct == 1
    assert not practice(upgraded, 2).validated
    old.mastery["FUNC_01"] = MasteryRecord(score=0.95, attempts=4, consecutive_correct=2)
    assert is_objective_mastered(old, "FUNC_01")
    restored = LearnerProfile.model_validate_json(third.model_dump_json())
    assert practice(restored, 1).validated
    assert restored.mastery[OBJECTIVE].diagnostic_score == 0.5
    print("TEST 10 - LEGACY COMPATIBILITY AND SERIALIZATION: PASS")

    print("\nPassed: 10/10")
    print(f"Execution time: {perf_counter() - start:.4f} s")
    print("All adaptation tests passed!")


if __name__ == "__main__":
    main()
