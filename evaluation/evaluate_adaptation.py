"""Offline comparison on frozen, annotated checkpoints (no LLM/DB required).

From project root: python -m evaluation.evaluate_adaptation
Use --split development for the separate development examples.
"""
import argparse
import csv
import hashlib
import json
import platform
import statistics
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory

from src.models.learner import LearnerProfile, MasteryRecord, PracticeLevelRecord
from src.models.exercise import Exercise
from src.skills.diagnostic import run_diagnostic
from src.skills.adaptation import select_next_objective, adapt_learning
from src.tools.answer_validator import assess_deterministic_answer
from src.tools.data_loader import load_learning_objectives, load_diagnostic_questions

DATASET = Path(__file__).with_name("learner_scenarios.json")
ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "evaluation_results"


def load_cases(split):
    data = json.loads(DATASET.read_text(encoding="utf-8"))
    all_cases = data["scenarios"]
    assert len({c["id"] for c in all_cases}) == len(all_cases)
    dev_codes = {c["exercise"]["code_snippet"] for c in all_cases
                 if c["split"] == "development" and c["kind"] == "practice"}
    test_codes = {c["exercise"]["code_snippet"] for c in all_cases
                  if c["split"] == "test" and c["kind"] == "practice"}
    assert not dev_codes.intersection(test_codes), "Program leakage"
    return [c for c in all_cases if c["split"] == split]


def diagnostic_answers(case):
    questions = load_diagnostic_questions()
    overrides = case["wrong_diagnostic_answers"]
    assert set(overrides) <= {q.exercise_id for q in questions}
    answers = {q.exercise_id: overrides.get(q.exercise_id, q.expected_answer)
               for q in questions}
    for q in questions:
        if q.exercise_id in overrides:
            assert answers[q.exercise_id] in q.options and answers[q.exercise_id] != q.expected_answer
    return answers


def diagnostic_profile(case):
    return run_diagnostic(LearnerProfile(name=case["id"]), diagnostic_answers(case))


def shared_checkpoint(case):
    point = case["checkpoint"]
    current = point["objective"]
    level = point["level"]
    gaps = {**point["other_gaps"], current: point["mastery"]}
    profile = LearnerProfile(name=case["id"], level="intermediate",
                             current_objective=current, current_difficulty=level,
                             diagnostic_completed=True)
    for objective in load_learning_objectives():
        o = objective.id
        if o not in gaps:
            profile.mastery[o] = MasteryRecord(score=1, diagnostic_score=1,
                 diagnostic_attempts=2, diagnostic_correct_answers=2, attempts=2,
                 correct_answers=2, progression_version=2, active_misconceptions={})
        else:
            profile.mastery[o] = MasteryRecord(score=gaps[o], diagnostic_score=.5,
                 diagnostic_attempts=2, diagnostic_correct_answers=1, attempts=2,
                 correct_answers=1, progression_version=2, active_misconceptions={})
    record = profile.mastery[current]
    record.active_misconceptions = dict(point["active_misconceptions"])
    record.misconceptions = dict(point["active_misconceptions"])
    record.focus_recovery_streaks = dict(point["focus_recovery_streaks"])
    for previous in range(1, level):
        record.practice_by_level[previous] = PracticeLevelRecord(
            attempts=3, correct_answers=3, consecutive_correct=3, validated=True)
    record.practice_by_level[level] = PracticeLevelRecord(
        attempts=point["attempts"], correct_answers=point["streak"],
        consecutive_correct=point["streak"])
    record.attempts += sum(r.attempts for r in record.practice_by_level.values())
    record.correct_answers += sum(r.correct_answers for r in record.practice_by_level.values())
    record.consecutive_correct = point["streak"]
    return profile


def fixed_next(profile, scheduled_completed=()):
    """Strong fixed baseline: same diagnostic exemptions and prerequisite DAG.

    Remaining objectives are ordered by the curriculum rather than mastery.
    Checkpoints contain common prior validated levels, not baseline histories.
    """
    mastered = set(scheduled_completed)
    for objective_id, record in profile.mastery.items():
        if record.diagnostic_score == 1 or all(
            level in record.practice_by_level and record.practice_by_level[level].validated
            for level in (1, 2, 3)
        ):
            mastered.add(objective_id)
    for objective in load_learning_objectives():
        if objective.id not in mastered and set(objective.prerequisites) <= mastered:
            return objective.id
    return None


def decision(objective, level, action):
    return {"objective":objective,"level":level if objective else None,"action":action}


def fixed_transition(profile):
    """Three scheduled attempts per level, regardless of correctness.

    Same feedback is shown, but it does not affect the schedule. The baseline
    reports schedule completion, not demonstrated mastery.
    """
    current, level = profile.current_objective, profile.current_difficulty
    record = profile.mastery[current].practice_by_level[level]
    if record.attempts + 1 < 3:
        return decision(current, level, "practice")
    if level < 3:
        return decision(current, level + 1, "practice")
    following = fixed_next(profile, scheduled_completed=(current,))
    return decision(following, 1, "next_objective" if following else "completed")


def run_trusted_program(code):
    """Independent Python reference for only the authored test/template code.

    This is not a sandbox for model or learner code. Run isolated from project
    state, with a timeout. No input from a learner is executed.
    """
    with TemporaryDirectory() as directory:
        process = subprocess.run([sys.executable, "-I", "-c", code], cwd=directory,
                                 capture_output=True, text=True, timeout=3)
    if process.returncode:
        # Some production program families test an exception, not stdout.
        lines = process.stderr.strip().splitlines()
        last = lines[-1].split(":",1)[0].strip() if lines else ""
        if not process.stdout and last in ("NameError", "TypeError"):
            return last
        raise RuntimeError(f"Trusted program failed: {process.stderr}")
    return process.stdout.rstrip("\n").replace("\r\n","\n")


def match_label(actual, expected):
    return all(actual[field] == expected[field] for field in ("objective","level","action"))


def timed(call):
    start=time.perf_counter()
    result=call()
    return result, round((time.perf_counter()-start)*1000,4)


def run_case(case):
    label=case["expected"]
    output={"id":case["id"],"split":case["split"],"kind":case["kind"],
            "description":case["description"],"expected":label}
    if case["kind"]=="placement":
        # Run the actual production diagnostic, then benchmark selection at the
        # exact same checkpoint for both policies (excludes quiz grading time).
        (profile, results), diag_ms=timed(lambda: diagnostic_profile(case))
        chosen,adaptive_ms=timed(lambda: select_next_objective(profile))
        assert chosen==profile.current_objective, "Diagnostic/selector mismatch"
        fixed,baseline_ms=timed(lambda: fixed_next(profile))
        adaptive=decision(chosen,1,"start" if chosen else "completed")
        baseline=decision(fixed,1,"start" if fixed else "completed")
        output.update(profile=profile.model_dump(mode="json"),
            diagnostic_correct=sum(x.is_correct for x in results),
            diagnostic_ms=diag_ms,
            diagnostic_results=[x.model_dump(mode="json") for x in results])
    else:
        profile=shared_checkpoint(case)
        exercise=Exercise.model_validate(case["exercise"])
        actual=run_trusted_program(exercise.code_snippet)
        assert actual==exercise.expected_answer, (case["id"],actual,exercise.expected_answer)
        assessed,assessment_ms=timed(lambda: assess_deterministic_answer(exercise,case["answer"]))
        # Both policies share the identical verified exercise, answer and grader.
        (updated,result),adaptive_ms=timed(lambda: adapt_learning(
            profile,assessed,targeted_focus=case["targeted_focus"]))
        baseline,baseline_ms=timed(lambda: fixed_transition(profile))
        adaptive=decision(result.next_objective,result.updated_difficulty,result.next_action)
        active=updated.mastery[exercise.objective_id].planning_misconceptions
        progress=updated.mastery[exercise.objective_id].practice_by_level[exercise.difficulty]
        expected_active=label["active_misconceptions"]
        output.update(profile=profile.model_dump(mode="json"),
            exercise=exercise.model_dump(mode="json"), student_answer=case["answer"],
            actual_python_output=actual, assessment=assessed.model_dump(mode="json"),
            assessment_ms=assessment_ms,
            grading_match=assessed.score==label["grade"],
            misconception_match=sorted(assessed.misconceptions)==sorted(label["misconceptions"]),
            feedback_rule_included=label["feedback_rule"] in assessed.feedback,
            feedback_status_matches=(assessed.feedback.startswith("Correct!") if label["grade"]==1
                                      else assessed.feedback.startswith("Incorrect.")),
            streak_match=progress.consecutive_correct==label["current_level_streak"],
            active_match=active==expected_active if expected_active is not None else None,
            adaptive_state=updated.model_dump(mode="json"),
            adaptive_trace=result.model_dump(mode="json"))
    output.update(adaptive=adaptive,baseline=baseline,adaptive_ms=adaptive_ms,baseline_ms=baseline_ms,
                  adaptive_match=match_label(adaptive,label),baseline_match=match_label(baseline,label))
    return output


def summary(rows):
    placements=[r for r in rows if r["kind"]=="placement"]
    practice=[r for r in rows if r["kind"]=="practice"]
    remediation=[r for r in practice if r["expected"]["action"]=="remediation"]
    recovery=[r for r in practice if r["active_match"] is not None]
    no_advance=[r for r in practice if r["expected"]["action"] in ("practice","remediation")
                and r["expected"]["objective"]==r["profile"]["current_objective"]
                and r["expected"]["level"]==r["profile"]["current_difficulty"]]
    result={"scenarios":len(rows),"placement":len(placements),"practice":len(practice),
            "remediation_cases":len(remediation),"should_not_advance":len(no_advance),
            "reference_outputs_verified":len(practice),
            "shared_grader":{"correct_score":sum(r["grading_match"] for r in practice),
                "correct_misconception":sum(r["misconception_match"] for r in practice),
                "includes_annotated_feedback_rule":sum(r["feedback_rule_included"] for r in practice),
                "correct_feedback_status":sum(r["feedback_status_matches"] for r in practice),
                "total":len(practice)},
            "adaptive_state":{"streak_correct":sum(r["streak_match"] for r in practice),
                "streak_total":len(practice),"active_misconception_correct":sum(r["active_match"] for r in recovery),
                "active_misconception_total":len(recovery)}}
    for system in ("adaptive","baseline"):
        result[system]={
            "decision_matches":sum(r[f"{system}_match"] for r in rows),
            "decision_total":len(rows),
            "decision_rate":round(100*sum(r[f"{system}_match"] for r in rows)/max(len(rows),1),2),
            "placement_matches":sum(r[f"{system}_match"] for r in placements),
            "practice_matches":sum(r[f"{system}_match"] for r in practice),
            "remediation_triggered":sum(r[system]["action"]=="remediation" for r in remediation),
            "unnecessary_remediation":sum(r[system]["action"]=="remediation" and r["expected"]["action"]!="remediation" for r in practice),
            "premature_advances":sum(r[system]["objective"]!=r["expected"]["objective"]
                                     or r[system]["level"]!=r["expected"]["level"] for r in no_advance),
            "median_placement_ms":round(statistics.median(r[f"{system}_ms"] for r in placements),4) if placements else None,
            "median_practice_decision_ms":round(statistics.median(r[f"{system}_ms"] for r in practice),4) if practice else None,
        }
    return result


def timestamp():
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split",choices=("test","development"),default="test")
    args=parser.parse_args()
    cases=load_cases(args.split)
    rows=[]
    for case in cases:
        row=run_case(case)
        rows.append(row)
        e,a,b=row["expected"],row["adaptive"],row["baseline"]
        print(f'{row["id"]:4} {row["kind"]:9} expected={decision(e["objective"],e["level"],e["action"])} '
              f'adaptive={"PASS" if row["adaptive_match"] else "REVIEW"} '
              f'fixed={"PASS" if row["baseline_match"] else "DIFF"}')
    metrics=summary(rows)
    RESULTS.mkdir(exist_ok=True)
    stem=f"adaptive_comparison_{args.split}_{timestamp()}"
    report={"description":"Offline one-step decisions on identical annotated synthetic checkpoints; not a learner study or end-to-end LLM benchmark.",
            "split":args.split,"dataset_sha256":hashlib.sha256(DATASET.read_bytes()).hexdigest(),
            "python":platform.python_version(),"platform":platform.platform(),
            "baseline":"Fixed curriculum order with diagnostic exemptions, shared deterministic feedback, three attempts per level, no corrective routing.",
            "summary":metrics,"cases":rows}
    result_file=RESULTS/f"{stem}.json"
    result_file.write_text(json.dumps(report,indent=2,ensure_ascii=False)+"\n",encoding="utf-8")
    fields=["id","kind","adaptive_match","baseline_match","expected_action","expected_objective","expected_level",
            "adaptive_action","adaptive_objective","adaptive_level","baseline_action","baseline_objective","baseline_level",
            "grading_match","misconception_match","feedback_rule_included","feedback_status_matches","streak_match",
            "active_match","adaptive_ms","baseline_ms"]
    with (RESULTS/f"{stem}.csv").open("w",encoding="utf-8",newline="") as file:
        writer=csv.DictWriter(file,fieldnames=fields,extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            flat=dict(row)
            for label in ("expected","adaptive","baseline"):
                flat.update({f"{label}_{key}":row[label][key] for key in ("action","objective","level")})
            writer.writerow(flat)
    print("\nSUMMARY:",json.dumps(metrics,indent=2))
    print("Raw report:",result_file)
    print("CSV:",RESULTS/f"{stem}.csv")
    # Keep failures visible; report them instead of silently adjusting annotations.
    correctness_checks = ("grading_match", "misconception_match", "feedback_rule_included",
                          "feedback_status_matches", "streak_match", "active_match")
    failures = [r["id"] for r in rows if not r["adaptive_match"] or
                any(r.get(key) is False for key in correctness_checks)]
    print(f"REVIEW REQUIRED: {failures}" if failures else "ALL ADAPTIVE AND SHARED GRADER CHECKS PASSED")
    if failures:
        raise SystemExit(1)


if __name__=="__main__":
    main()
