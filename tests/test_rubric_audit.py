"""Experimental contradiction audit; does not change application grading.

Offline: python -m tests.test_rubric_audit
Live: python -m tests.test_rubric_audit --report PATH_TO_EXISTING_FINAL_VALIDATION_JSON --live
The report is reused, not regenerated. No learner DB writes and no learner code execution.
"""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import time
from tempfile import TemporaryDirectory
from typing import Literal
from unittest.mock import patch

from pydantic import BaseModel
from tests.test_rubric_final_validation import TASKS, summarize


from src.skills.reasoning_verifier import (AuditVerdict, audit_prompt, needs_audit, conservative_candidate,
    audit_reasoning as _audit_reasoning)


def audit_reasoning(exercise, answer):
    from src.skills import assessment as legacy
    return _audit_reasoning(exercise, answer, generate=legacy.generate_structured_response)


def load_report(path):
    from src.skills.rubric_assessment import RubricJudgment, rubric_score
    report = json.loads(Path(path).read_text(encoding='utf-8-sig'))
    if report.get('repeat') != 1 or len(report.get('rows', [])) != 36:
        raise ValueError('Use the report from a single complete 36-case final validation run.')
    # Match exact code, question, reference and answer against the fixed dataset.
    expected = {(t.objective, t.question, c, a): (t, score)
                for t in TASKS for c, a, score in t.answers}
    rows = []
    for row in report['rows']:
        key = (row['objective'], row['question'], row['category'], row['answer'])
        if key not in expected:
            raise ValueError('Report has a duplicate or unexpected case: ' + str(key[:3]))
        task, score = expected.pop(key)
        if (row['expected'] != score or row['code'] != task.code or
                row['reference'] != f'Output: {task.output}\n\n{task.rule}'):
            raise ValueError('Report contents differ from the fixed final dataset.')
        if row.get('score') is None or row.get('method') not in {'llm', 'deterministic'}:
            raise ValueError('This experiment requires a complete graded baseline.')
        judgment = RubricJudgment.model_validate(row['judgment'])
        if abs(rubric_score(judgment) - row['score']) > 1e-8:
            raise ValueError('Stored grade and stored judgment disagree.')
        if row['method'] == 'deterministic' and judgment.reasoning != 'incorrect':
            raise ValueError('Unexpected reasoning in deterministic-only baseline.')
        rows.append((task, row, judgment))
    if expected:
        raise ValueError('Report is missing benchmark cases.')
    return report, rows


def run_live(path, report_dir):
    from config.settings import LLM_MODEL
    from src.models.exercise import Exercise
    report, original = load_report(path)
    if report.get('model') != LLM_MODEL:
        raise ValueError(f'Use the same model as the baseline ({report.get("model")}); current model: {LLM_MODEL}.')
    n = sum(needs_audit(j, r['method']) for _, r, j in original)
    print(f'AUDIT | model={LLM_MODEL} | reuse 36 baseline grades | {n} additional judgments', flush=True)
    rows = []
    for task, row, judgment in original:
        updated = dict(row, baseline_score=row['score'], audit_verdict=None, audit_error=None,
                       audit_seconds=0., review_required=False, audit_performed=False)
        if needs_audit(judgment, row['method']):
            exercise = Exercise(objective_id=task.objective, difficulty=3, exercise_type='open_question',
                                question=task.question, code_snippet=task.code,
                                expected_answer=row['reference'], explanation=task.rule)
            start = time.perf_counter()
            try:
                verdict = audit_reasoning(exercise, row['answer']).verdict
                score, review = conservative_candidate(judgment, verdict)
                updated.update(score=score, review_required=review, audit_verdict=verdict)
            except Exception as exc:
                updated.update(score=None, review_required=True,
                               audit_error=f'{type(exc).__name__}: {exc}')
            updated['audit_performed'] = True
            updated['audit_seconds'] = round(time.perf_counter()-start, 4)
        updated['seconds'] = row['seconds'] + updated['audit_seconds']
        # If reviewers disagree, a production system must not silently lower
        # mastery or mark the student correct. This column simulates that gate.
        updated['safe_score'] = None if updated['review_required'] else updated['score']
        rows.append(updated)
        if updated['audit_performed']:
            score = 'ungraded' if updated['score'] is None else f'{updated["score"]:.0%}'
            print(f'{row["objective"]}/{row["category"]}: {row["score"]:.0%} -> {score} '
                  f'(expected {row["expected"]:.0%}) | {updated["audit_verdict"] or updated["audit_error"]} '
                  f'| {updated["audit_seconds"]:.2f}s', flush=True)
    baseline = summarize([row for _, row, _ in original])
    candidate = summarize(rows)
    safe = summarize([dict(r, score=r['safe_score']) for r in rows])
    metrics = dict(baseline=baseline, tentative_candidate=candidate, safe_agreement_only=safe,
                   additional_model_calls=n, review_required=sum(r['review_required'] for r in rows),
                   mean_added_seconds=round(sum(r['audit_seconds'] for r in rows)/len(rows), 4),
                   mean_added_seconds_audited=round(sum(r['audit_seconds'] for r in rows)/n, 4) if n else 0)
    report_dir = Path(report_dir)
    report_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    output = report_dir / f'rubric_audit_{stamp}.json'
    output.write_text(json.dumps(dict(model=LLM_MODEL, baseline_report=str(path), metrics=metrics, rows=rows),
                                 indent=2, ensure_ascii=False), encoding='utf-8')
    print('\nAUDIT SUMMARY:', json.dumps(metrics, indent=2))
    print('Report:', output)
    print('EXPERIMENT ONLY: no changes to application grading or progression.')


def self_test():
    from src.skills.rubric_assessment import RubricJudgment
    from src.models.exercise import Exercise
    from src.skills import assessment as legacy
    j = RubricJudgment(result='correct', reasoning='correct', precision='accurate',
                       result_evidence='[2,5,99]', reasoning_evidence='The last append is inside the loop.',
                       precision_evidence='', misconceptions=[])
    assert needs_audit(j, 'llm') and not needs_audit(j, 'deterministic')
    assert not needs_audit(j.model_copy(update={'reasoning':'incorrect'}), 'llm')
    assert conservative_candidate(j, 'contradicted') == (.4, True)
    assert conservative_candidate(j, 'not_demonstrated') == (.4, True)
    assert conservative_candidate(j, 'incomplete') == (.65, True)
    assert conservative_candidate(j, 'supported_with_minor_error') == (.9, True)
    assert conservative_candidate(j, 'supported') == (1., False)
    assert conservative_candidate(j, 'uncertain') == (None, True)
    assert conservative_candidate(j.model_copy(update={'precision':'minor_error'}), 'supported') == (.9, True)
    assert conservative_candidate(j.model_copy(update={'result':'incorrect'}), 'contradicted') == (0., True)
    task = TASKS[2]
    ex = Exercise(objective_id=task.objective, difficulty=3, exercise_type='open_question',
                  question=task.question, code_snippet=task.code,
                  expected_answer=f'Output: {task.output}\n\n{task.rule}', explanation=task.rule)
    answer = task.answers[1][1]
    prompt = audit_prompt(ex, answer)
    data = json.loads(prompt.split('DATA (JSON):\n',1)[1])
    assert 'inside the loop' in data['learner_text'] and not data['learner_text'].startswith('[')
    assert 'outside' in data['trusted_rule'] and 'expected' not in data and 'score' not in data
    with patch.object(legacy, 'generate_structured_response', return_value={'verdict':'contradicted'}) as llm:
        assert audit_reasoning(ex, answer).verdict == 'contradicted'
        assert llm.call_count == 1 and llm.call_args.args[1] is AuditVerdict
    print('AUDIT POLICY, SCORE BOUNDS, PROMPT ISOLATION AND MOCKED CALL: PASS')
    # Synthetic fixture for checking report matching only, not a model evaluation.
    rows = [dict(objective=t.objective, question=t.question, category=c, answer=a,
                 expected=score, code=t.code, reference=f'Output: {t.output}\n\n{t.rule}',
                 score=1., method='llm', judgment=j.model_dump(), seconds=0.)
            for t in TASKS for c, a, score in t.answers]
    with TemporaryDirectory() as tmp:
        fixture = Path(tmp)/'synthetic.json'
        fixture.write_text(json.dumps(dict(repeat=1, model='test_fixture', rows=rows)), encoding='utf-8')
        _, matched = load_report(fixture)
        assert len(matched)==36
        rows[-1] = rows[0]
        fixture.write_text(json.dumps(dict(repeat=1, model='test_fixture', rows=rows)), encoding='utf-8')
        try:
            load_report(fixture)
        except ValueError:
            pass
        else:
            raise AssertionError('Duplicate report case was accepted')
    print('BASELINE REPORT MATCHING AND DUPLICATE REJECTION: PASS')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--live', action='store_true')
    parser.add_argument('--report')
    parser.add_argument('--report-dir', default='evaluation_results')
    args = parser.parse_args()
    self_test()
    if args.live:
        if not args.report:
            parser.error('--report is required with --live')
        run_live(args.report, args.report_dir)
