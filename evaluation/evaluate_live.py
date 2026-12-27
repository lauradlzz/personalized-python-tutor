"""Measure actual Ollama/RAG/LangGraph behavior, separately from policy tests.

Run with an installed local Ollama model and populated Chroma database:
    python -m evaluation.evaluate_live
The 12 objective cases are synthetic intermediate checkpoints. No learner
account or production SQLite database is accessed. A controlled offline
fault is injected separately after the live cases.
"""
import argparse
from collections import Counter
import json
import platform
import statistics
import time
from unittest.mock import patch

from config.settings import LLM_MODEL, EMBEDDING_MODEL
from evaluation.evaluate_adaptation import (
    load_cases, diagnostic_answers, run_trusted_program, RESULTS, timestamp,
)
from src.agent.graph import agent, create_initial_state
from src.models.learner import PracticeLevelRecord
from src.skills.lesson_catalog import LESSONS
from src.tools.data_loader import load_diagnostic_questions

GRAPH_CONFIG={"recursion_limit":10}


def invoke(state, command):
    return agent.invoke({**state,"command":command},config=GRAPH_CONFIG)


def prepare_checkpoint(case):
    state=create_initial_state(case["id"])
    state["diagnostic_answers"]=diagnostic_answers(case)
    state=invoke(state,"diagnose")
    target=case["expected"]["objective"]
    assert state["profile"].current_objective==target
    # Controlled, intermediate (level 2) checkpoint so all generated answers
    # are executable outputs rather than MCQ text. This is not an observed
    # learner trajectory; three prior correct answers are synthetic.
    profile=state["profile"]
    profile.current_difficulty=2
    record=profile.mastery[target]
    record.practice_by_level[1]=PracticeLevelRecord(
        attempts=3, correct_answers=3, consecutive_correct=3, validated=True)
    record.attempts+=3
    record.correct_answers+=3
    record.consecutive_correct=3
    record.score=.657  # 0 -> .3 -> .51 -> .657, with alpha .3
    return state


def annotated_focuses(case):
    target=case["expected"]["objective"]
    wrong=case["wrong_diagnostic_answers"]
    counts=Counter(q.misconceptions[wrong[q.exercise_id]]
        for q in load_diagnostic_questions() if q.objective_id==target
        and q.exercise_id in wrong and wrong[q.exercise_id] in q.misconceptions)
    assert counts, "Live case needs an annotated misconception"
    return sorted(k for k,v in counts.items() if v==max(counts.values()))


def inspect_activity(case,state,elapsed):
    target=case["expected"]["objective"]
    lesson=state["explanation"]
    exercise=state["exercise"]
    trace=state["trace"]
    explain=next(x for x in reversed(trace) if x["node"]=="explain")
    practise=next(x for x in reversed(trace) if x["node"]=="practise")
    meta=practise["details"]["recovery"]
    allowed=annotated_focuses(case)
    matches=[focus for focus,card in LESSONS[target].focuses.items()
        if f"```python\n{card.code}\n```" in lesson.explanation
        and f"```text\n{card.output}\n```" in lesson.explanation]
    lesson_focus=matches[0] if len(matches)==1 else None
    lesson_example_verified=False
    if lesson_focus:
        card=LESSONS[target].focuses[lesson_focus]
        # Only execute code already present in the authored catalog.
        lesson_example_verified=run_trusted_program(card.code)==card.output
    lesson_fallback=bool(explain["details"]["guardrail"]["fallback_used"])
    live_lesson=(not lesson_fallback and lesson.model_name==LLM_MODEL
        and f"{target}.md" in lesson.sources and bool(lesson.retrieved_chunks)
        and lesson_focus in allowed and lesson_example_verified)
    if not (exercise.exercise_type=="code_output"
            and meta.get("generation_method")=="hybrid"
            and meta.get("quality_check")=="passed"
            and meta.get("answer_computed_by")=="python"):
        raise ValueError("Unexpected exercise source; will not execute its code")
    # The LLM only chooses a plan; the source is built by the trusted registry.
    actual=run_trusted_program(exercise.code_snippet)
    output_correct=actual==exercise.expected_answer
    start=time.perf_counter()
    after=invoke({**state,"student_answer":actual},"submit_answer")
    assessment=after["assessment"]
    adaptation=after["adaptation"]
    expected_decision=(adaptation.next_action=="practice"
        and adaptation.next_objective==target and adaptation.updated_difficulty==2)
    return {
        "id":case["id"],"objective":target,"allowed_focuses":allowed,
        "lesson_focus":lesson_focus,"lesson_focus_correct":lesson_focus in allowed,
        "lesson_example_verified":lesson_example_verified,"live_lesson_success":live_lesson,
        "lesson_fallback":lesson_fallback,
        "exercise_focus":meta.get("focus"),"exercise_focus_correct":meta.get("focus") in allowed,
        "exercise_planner":meta.get("planner"),"exercise_planner_llm_called":meta.get("llm_called",False),
        "exercise_planner_fallback":meta.get("fallback_used",False),
        "exercise_output_verified":output_correct,"actual_python_output":actual,
        "grade_correct":assessment.score==1.0 and output_correct,"decision_correct":expected_decision,
        "prepare_seconds":round(elapsed,4),"assess_adapt_seconds":round(time.perf_counter()-start,4),
        "lesson":lesson.model_dump(mode="json"),"exercise":exercise.model_dump(mode="json"),
        "assessment":assessment.model_dump(mode="json"),
        "adaptation":adaptation.model_dump(mode="json"),"trace":after["trace"],
    }


def run_live(case):
    state=prepare_checkpoint(case)
    start=time.perf_counter()
    state=invoke(state,"prepare")
    return inspect_activity(case,state,time.perf_counter()-start)


def injected_failure(case):
    state=prepare_checkpoint(case)
    # This is deliberately fault injection (not evidence that the actual server
    # went offline). Patch only network boundaries, leaving recovery/registry/
    # graph/assessment logic untouched.
    with patch("src.skills.explanation.retrieve_documents",side_effect=ConnectionError("Simulated RAG unavailable")), \
         patch("src.generators.planner.generate_structured_response",side_effect=ConnectionError("Simulated planner unavailable")), \
         patch("src.skills.range_generator.generate_structured_response",side_effect=ConnectionError("Simulated planner unavailable")):
        start=time.perf_counter()
        state=invoke(state,"prepare")
        result=inspect_activity(case,state,time.perf_counter()-start)
    result["fault_injection_passed"]=(
        result["lesson_fallback"] and result["lesson"]["model_name"]=="curated_fallback"
        and result["exercise_output_verified"] and result["grade_correct"]
        and result["exercise_focus_correct"] and result["decision_correct"]
        and (not result["exercise_planner_llm_called"] or result["exercise_planner_fallback"]))
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--limit",type=int,default=12,help="Limit live cases for a quick smoke test (default: all 12)")
    args=parser.parse_args()
    if not 1<=args.limit<=12:
        parser.error("--limit must be between 1 and 12")
    cases=[c for c in load_cases("test") if c.get("live_case")]
    assert len(cases)==12
    RESULTS.mkdir(exist_ok=True)
    path=RESULTS/f"adaptive_live_{timestamp()}.json"
    report={"description":__doc__,"model":LLM_MODEL,"embedding_model":EMBEDDING_MODEL,
            "python":platform.python_version(),"platform":platform.platform(),
            "requested":args.limit,"cases":[],"fault_injection":None}
    def save():
        path.write_text(json.dumps(report,indent=2,ensure_ascii=False)+"\n",encoding="utf-8")
    print(f"LIVE EVALUATION | model={LLM_MODEL} | embedding={EMBEDDING_MODEL} | cases={args.limit}",flush=True)
    for case in cases[:args.limit]:
        try:
            result=run_live(case)
            print(f'{case["id"]} {result["objective"]}: lesson_live={result["live_lesson_success"]} '
                  f'fallback={result["lesson_fallback"]} exercise_output={result["exercise_output_verified"]} '
                  f'focus={result["exercise_focus_correct"]} grade={result["grade_correct"]} '
                  f'prepare={result["prepare_seconds"]:.2f}s',flush=True)
        except Exception as error:
            result={"id":case["id"],"objective":case["expected"]["objective"],"error":f"{type(error).__name__}: {error}"}
            print(f'{case["id"]}: ERROR {result["error"]}',flush=True)
        report["cases"].append(result)
        save() # checkpoint after every case, even if a later request fails
    # LOOP_03's two different diagnostic errors give the planner a choice.
    try:
        report["fault_injection"]=injected_failure(cases[2])
        print("INJECTED OFFLINE FAILURE:", "PASS" if report["fault_injection"]["fault_injection_passed"] else "REVIEW",flush=True)
    except Exception as error:
        report["fault_injection"]={"error":f"{type(error).__name__}: {error}","fault_injection_passed":False}
        print("INJECTED OFFLINE FAILURE: ERROR", report["fault_injection"]["error"],flush=True)
    rows=report["cases"]; completed=[r for r in rows if "error" not in r]
    fields=("live_lesson_success","lesson_fallback","lesson_focus_correct","lesson_example_verified",
            "exercise_focus_correct","exercise_planner_llm_called","exercise_planner_fallback",
            "exercise_output_verified","grade_correct","decision_correct")
    report["summary"]={"requested":args.limit,"completed":len(completed),"errors":len(rows)-len(completed),
        **{field:sum(bool(r.get(field)) for r in completed) for field in fields},
        "mean_prepare_seconds":round(statistics.mean(r["prepare_seconds"] for r in completed),4) if completed else None,
        "median_prepare_seconds":round(statistics.median(r["prepare_seconds"] for r in completed),4) if completed else None,
        "mean_assess_adapt_seconds":round(statistics.mean(r["assess_adapt_seconds"] for r in completed),4) if completed else None,
        "fault_injection_passed":report["fault_injection"]["fault_injection_passed"]}
    save()
    print("\nSUMMARY:",json.dumps(report["summary"],indent=2))
    print("Raw report:",path)


if __name__=="__main__":
    main()
