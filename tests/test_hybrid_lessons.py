"""Controlled lesson coverage and RAG/LLM planning tests; no real calls by default."""
from contextlib import redirect_stdout
from io import StringIO
from types import SimpleNamespace
from unittest.mock import patch
import sys
import time

from src.models.learner import LearnerProfile, MasteryRecord
from src.tools.data_loader import load_learning_objectives
from src.skills.lesson_catalog import LESSONS
from src.skills.explanation import (
    LessonPlan, LessonPresentation, create_lesson_plan_schema, select_lesson_plan,
    lesson_priorities, render_lesson, generate_explanation,
)
from src.guardrails.content_validator import guard_explanation


def make_profile(objective_id, focus):
    p = LearnerProfile(name="Lesson test", level="intermediate", current_objective=objective_id,
                       diagnostic_completed=True)
    p.mastery[objective_id] = MasteryRecord(score=0.5, misconceptions={focus: 2},
                                            active_misconceptions={focus: 2})
    return p


def main():
    start = time.perf_counter()
    objectives = load_learning_objectives()
    assert set(LESSONS) == {objective.id for objective in objectives}
    count = 0
    for objective in objectives:
        lesson = LESSONS[objective.id]
        assert set(lesson.focuses) == set(objective.common_mistakes)
        for card in lesson.focuses.values():
            # Execute only the known static code in our own catalog, never arbitrary user/model code.
            output = StringIO()
            with redirect_stdout(output):
                exec(compile(card.code, "<trusted lesson example>", "exec"), {})
            assert output.getvalue().rstrip("\n") == card.output
            count += 1
    assert count == sum(len(o.common_mistakes) for o in objectives)
    print(f"TEST 1 - CATALOG COVERAGE AND REAL EXAMPLE OUTPUTS: {count}/{count} PASS")

    count = 0
    for objective in objectives:
        for focus in objective.common_mistakes:
            p = make_profile(objective.id, focus)
            for approach in ("rule_first", "example_first", "mistake_first"):
                plan = LessonPlan(focus=focus, approach=approach)
                text = render_lesson(p, objective.id, plan)
                assert LESSONS[objective.id].focuses[focus].tip in text
                assert LESSONS[objective.id].focuses[focus].code in text
                assert "### Remember" in text
                first = {"rule_first": "Key concept", "example_first": "Worked example",
                         "mistake_first": "Focus on your current difficulty"}[approach]
                assert text.split("### ", 1)[1].startswith(first)
                count += 1
    assert count == 3*sum(len(o.common_mistakes) for o in objectives)
    print(f"TEST 2 - FOCUS AND PRESENTATION APPROACHES: {count}/{count} PASS")

    p = make_profile("LOOPS_01", "range_start")
    p.mastery["LOOPS_01"].misconceptions["range_upper_bound"] = 9
    assert lesson_priorities(p, "LOOPS_01") == (["range_start"], ["range_start"])
    try:
        render_lesson(p, "LOOPS_01", LessonPlan(focus="range_upper_bound", approach="rule_first"))
    except ValueError:
        pass
    else:
        raise AssertionError("A resolved focus must not displace an active priority.")
    print("TEST 3 - ACTIVE NOT HISTORICAL PRIORITY: PASS")

    p.mastery["LOOPS_01"].active_misconceptions = {}
    text = render_lesson(p, "LOOPS_01", LessonPlan(focus="range_step", approach="mistake_first"))
    assert "Focus on your current difficulty" not in text
    assert "Other difficulties to review" not in text
    print("TEST 4 - NO FALSE PERSONAL ATTRIBUTION: PASS")

    for focus in LESSONS["LOOPS_01"].focuses:
        p = make_profile("LOOPS_01", focus)
        document = SimpleNamespace(page_content="A retrieved teaching passage about range().",
                                   metadata={"source": "LOOPS_01.md", "chunk_id": "test_chunk"})
        with patch("src.skills.explanation.retrieve_documents", return_value=[document]) as rag, \
             patch("src.skills.explanation.generate_structured_response",
                   return_value=LessonPlan(focus=focus, approach="example_first")) as llm:
            result = generate_explanation(p)
        rag.assert_called_once()
        llm.assert_called_once()
        assert result.targeted_misconceptions == [focus]
        assert result.retrieved_chunks == ["test_chunk"]
        assert "lesson_catalog.py" in result.sources
        _, metadata = guard_explanation(result)
        assert not metadata["fallback_used"], metadata
    print("TEST 5 - RAG, STRUCTURED PLAN AND RANGE GUARD: 3/3 PASS")

    # These integration checks use the real project recovery, graph and storage.
    from src.guardrails.recovery import safe_generate_explanation
    p = make_profile("LOOPS_01", "range_upper_bound")
    with patch("src.skills.explanation.retrieve_documents", return_value=[document]), \
         patch("src.skills.explanation.generate_structured_response", side_effect=ConnectionError("Offline")):
        result, metadata = safe_generate_explanation(p)
    assert metadata["fallback_used"] and result.model_name == "curated_fallback"
    assert result.explanation.strip()
    print("TEST 6 - RECOVERY WHEN THE PLANNER IS OFFLINE: PASS")

    from pathlib import Path
    from tempfile import TemporaryDirectory
    from src.memory.repository import SessionRepository
    from src.services.session_service import SessionService
    with TemporaryDirectory() as directory:
        repo = SessionRepository(Path(directory) / "lessons.db")
        service = SessionService(repo)
        state = service.create_session("Lesson integration")
        p.student_id = state["profile"].student_id
        state["profile"] = p
        state["status"] = "ready_to_learn"
        repo.save_session(state)
        plan = LessonPlan(focus="range_upper_bound", approach="rule_first")
        with patch("src.skills.explanation.retrieve_documents", return_value=[document]), \
             patch("src.skills.explanation.generate_structured_response", return_value=plan) as llm:
            state = service.prepare_activity(p.student_id)
            original = state["explanation"].model_dump()
            assert not state["trace"][-2]["details"]["guardrail"]["fallback_used"]
            exercise = state["exercise"]
            state = service.submit_answer(p.student_id, exercise.exercise_id, exercise.expected_answer)
            state = service.prepare_activity(p.student_id)
            assert state["explanation"].model_dump() == original
            assert llm.call_count == 1
            exercise = state["exercise"]
            wrong = next(answer for answer, focus in exercise.misconceptions.items()
                         if focus == "range_upper_bound")
            state = service.submit_answer(p.student_id, exercise.exercise_id, wrong)
            assert state["adaptation"].next_action == "remediation"
            state = service.prepare_activity(p.student_id)
            assert llm.call_count == 2
            assert sum(event["node"] == "explain" for event in state["trace"]) == 2
    print("TEST 7 - REUSE DURING PRACTICE, REFRESH ON REMEDIATION: PASS")

    # Validate the actual schema, not just the result of a mocked planner.
    from pydantic import ValidationError
    fixed = ["print_return_confusion"]
    schema = create_lesson_plan_schema(fixed)
    assert set(schema.model_json_schema()["properties"]) == {"approach"}
    with patch("src.skills.explanation.generate_structured_response",
               return_value=LessonPresentation(approach="example_first")) as llm:
        plan = select_lesson_plan("test", fixed)
    llm.assert_called_once_with("test", LessonPresentation)
    assert plan.focus == fixed[0] and plan.approach == "example_first"
    tied = ["range_start", "range_step"]
    schema = create_lesson_plan_schema(tied)
    assert schema.model_json_schema()["properties"]["focus"]["enum"] == tied
    try:
        schema(focus="range_upper_bound", approach="rule_first")
    except ValidationError:
        pass
    else:
        raise AssertionError("An irrelevant focus passed the schema.")
    with patch("src.skills.explanation.generate_structured_response",
               side_effect=lambda prompt, schema: schema(focus="range_step", approach="rule_first")):
        plan = select_lesson_plan("test", tied)
    assert plan.focus == "range_step"
    print("TEST 8 - CONSTRAINED LESSON PLANNING SCHEMA: PASS")

    if "--live" in sys.argv:
        p = make_profile("FUNC_03", "print_return_confusion")
        from src.guardrails.recovery import safe_generate_explanation
        result, metadata = safe_generate_explanation(p)
        print("\nLIVE LESSON:\n", result.explanation)
        print("Sources:", result.sources)
        print("Trace:", metadata)
        print(f"Retrieval: {result.retrieval_time:.2f} s; generation: {result.generation_time:.2f} s")
        assert not metadata["fallback_used"], "Live planner used recovery; inspect the reason."
    print(f"\nPassed: 8/8 test groups\nExecution time: {time.perf_counter()-start:.4f} s")
    print("All hybrid lesson tests passed!")


if __name__ == "__main__":
    main()
