"""Regression tests for active misconception tracking, without real LLM calls."""
from uuid import uuid4
from unittest.mock import patch
from time import perf_counter

from src.models.learner import LearnerProfile, MasteryRecord
from src.models.assessment import AssessmentResult
from src.skills.adaptation import adapt_learning
from src.skills.range_generator import generate_range_plan, get_priority_focuses
from src.generators.planner import generate_plan
from src.skills.misconceptions import get_assessed_focus
from src.tools.data_loader import load_diagnostic_questions
from src.skills.diagnostic import run_diagnostic
from src.agent.nodes import adapt_node

OBJECTIVE = "LOOPS_01"
FOCUS = "range_upper_bound"
OTHER = "range_step"


def student():
    profile = LearnerProfile(name="Misconception test", current_objective=OBJECTIVE,
                             current_difficulty=1, diagnostic_completed=True)
    profile.mastery[OBJECTIVE] = MasteryRecord(score=0.5, progression_version=2,
        misconceptions={FOCUS: 3, OTHER: 1}, active_misconceptions={FOCUS: 3, OTHER: 1})
    return profile


def result(score=1.0, mistakes=(), objective=OBJECTIVE):
    return AssessmentResult(exercise_id=str(uuid4()), objective_id=objective,
        student_answer="Test answer", score=score, feedback="Test feedback",
        misconceptions=list(mistakes), evaluation_method="deterministic")


def answer(profile, focus=FOCUS, score=1.0, mistakes=()):
    return adapt_learning(profile, result(score, mistakes), targeted_focus=focus)


def record(profile):
    return profile.mastery[OBJECTIVE]


def main():
    start = perf_counter()
    questions = load_diagnostic_questions()
    answers = {q.exercise_id: q.expected_answer for q in questions}
    q = next(q for q in questions if q.objective_id == OBJECTIVE and FOCUS in q.misconceptions.values())
    answers[q.exercise_id] = next(a for a, m in q.misconceptions.items() if m == FOCUS)
    diagnostic, _ = run_diagnostic(LearnerProfile(name="New student"), answers)
    assert record(diagnostic).active_misconceptions == {FOCUS: 1}
    assert record(diagnostic).focus_recovery_streaks == {}
    print("TEST 1 - DIAGNOSTIC INITIALIZATION: PASS")

    original = student()
    first, _ = answer(original)
    assert record(first).focus_recovery_streaks[FOCUS] == 1
    assert record(first).active_misconceptions[FOCUS] == 3
    assert record(original).focus_recovery_streaks == {}
    second, _ = answer(first)
    assert FOCUS not in record(second).active_misconceptions
    assert record(second).misconceptions[FOCUS] == 3
    assert record(second).active_misconceptions[OTHER] == 1
    print("TEST 2 - TWO TARGETED CORRECT ANSWERS RESOLVE A MISCONCEPTION: PASS")

    unrelated, _ = answer(first, None)
    assert record(unrelated).focus_recovery_streaks[FOCUS] == 1
    assert FOCUS in record(unrelated).active_misconceptions
    wrong, _ = answer(first, FOCUS, 0.5)
    assert FOCUS not in record(wrong).focus_recovery_streaks
    assert FOCUS in record(wrong).active_misconceptions
    print("TEST 3 - UNRELATED AND PARTIAL ANSWERS: PASS")

    recurrence, decision = answer(second, FOCUS, 0.0, [FOCUS, FOCUS, "unknown"])
    assert record(recurrence).misconceptions[FOCUS] == 4
    assert record(recurrence).active_misconceptions[FOCUS] == 1
    assert "unknown" not in record(recurrence).misconceptions
    assert decision.next_action != "remediation"  # one recurrence, score still above 40%
    repeated, decision = answer(recurrence, FOCUS, 0.0, [FOCUS])
    assert record(repeated).active_misconceptions[FOCUS] == 2
    assert decision.next_action == "remediation"
    print("TEST 4 - RECURRENCE AND REMEDIATION: PASS")

    with patch("src.skills.range_generator.generate_structured_response") as llm:
        plan, metadata = generate_range_plan(second)
        assert plan.focus == OTHER and not metadata["llm_called"]
        llm.assert_not_called()
    record(second).active_misconceptions = {}
    assert set(get_priority_focuses(second)) == {FOCUS, OTHER, "range_start"}
    profile = LearnerProfile(name="Generic planner", current_objective="FUNC_03")
    profile.mastery["FUNC_03"] = MasteryRecord(
        misconceptions={"print_return_confusion": 20, "implicit_none": 1},
        active_misconceptions={"implicit_none": 1})
    with patch("src.generators.planner.generate_structured_response") as llm:
        plan, metadata = generate_plan(profile)
        assert plan.focus == "implicit_none" and not metadata["llm_called"]
        llm.assert_not_called()
    print("TEST 5 - BOTH PLANNERS USE ACTIVE MISCONCEPTIONS: PASS")

    legacy = student()
    record(legacy).active_misconceptions = None
    assert record(legacy).planning_misconceptions == record(legacy).misconceptions
    migrated, _ = answer(legacy)
    assert record(migrated).active_misconceptions == {FOCUS: 3, OTHER: 1}
    restored = LearnerProfile.model_validate_json(migrated.model_dump_json())
    assert restored == migrated
    print("TEST 6 - LEGACY COMPATIBILITY AND SERIALIZATION: PASS")

    assessment = result()
    trace = [{"node": "practise", "details": {"exercise_id": assessment.exercise_id,
             "objective": OBJECTIVE, "recovery": {"focus": FOCUS}}},
             {"node": "practise", "details": {"exercise_id": "different",
             "objective": OBJECTIVE, "recovery": {"focus": OTHER}}}]
    assert get_assessed_focus(trace, assessment) == FOCUS
    assert get_assessed_focus(trace, result()) is None
    state = {"profile": first, "assessment": assessment, "trace": trace}
    updated = adapt_node(state)
    assert FOCUS not in record(updated["profile"]).active_misconceptions
    assert updated["trace"][-1]["details"]["resolved_misconceptions"] == [FOCUS]
    assert record(first).active_misconceptions[FOCUS] == 3
    print("TEST 7 - TRACE LINK AND ADAPT NODE: PASS")

    print("\nPassed: 7/7")
    print(f"Execution time: {perf_counter() - start:.4f} s")
    print("All misconception tracking tests passed!")


if __name__ == "__main__":
    main()
