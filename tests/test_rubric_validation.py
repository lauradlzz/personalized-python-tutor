"""Fresh evaluation set for indexed-evidence grading; no changes to the tutor.

Run python -m tests.test_rubric_validation to check the fixed test set.
Run with --live to call the configured Ollama model and save a JSON report.
This is a new human-reviewable candidate validation set, not training data.
"""
import argparse
from dataclasses import dataclass
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import subprocess
import sys
import time


@dataclass(frozen=True)
class Task:
    objective: str
    question: str
    code: str
    output: str
    rule: str
    # (category, answer, expected score)
    answers: tuple


TASKS = (
    Task('LOOPS_01', 'Give the output and explain why 0 is not included in the sequence.',
         'print(list(range(9, 0, -3)))', '[9, 6, 3]',
         'The stop argument is excluded, even when the step is negative. The sequence starts at 9 and decreases by 3.', (
             ('exact', '[9, 6, 3]. The stop argument is excluded even with a negative step.', 1.0),
             ('paraphrase', '9, 6, 3. The lower endpoint is not part of this range.', 1.0),
             ('output_only', '[9, 6, 3]', .4),
             ('wrong_reasoning', '[9, 6, 3]. range includes zero, but print removes zeros automatically.', .4),
             ('wrong_all', '[0, 3, 6, 9]. A negative step makes Python sort the numbers in ascending order.', 0.0),
             ('minor_error', '[9, 6, 3]. The stop argument is always excluded, including with a negative step. The sequence starts at 8.', .9),
         )),
    Task('LOOPS_02', 'Give the output and explain why each stored value includes the values from earlier iterations.',
         'total = 0\nresult = []\nfor value in [4, 5, 6]:\n    total += value\n    result.append(total)\nprint(result)', '[4, 9, 15]',
         'total keeps its previous value between iterations and += adds the current value to it.', (
             ('exact', '[4, 9, 15]. total retains the previous sum and adds the current value each iteration.', 1.0),
             ('paraphrase', '[4,9,15]. It keeps a running sum instead of starting from scratch.', 1.0),
             ('output_only', '[4,9,15]', .4),
             ('wrong_reasoning', '[4,9,15]. Python resets total to zero at the beginning of every iteration.', .4),
             ('wrong_all', '[4,5,6]. Each assignment discards the old total and replaces it with value.', 0.0),
         )),
    Task('LOOPS_03', 'Give the output and explain why the first stored value is 4.',
         'i = 4\nresult = []\nwhile i < 12:\n    result.append(i)\n    i += 3\nprint(result)', '[4, 7, 10]',
         'i is initialized to 4 before the loop and the append occurs before the increment.', (
             ('exact', '[4,7,10]. i starts at 4 and is appended before it is increased.', 1.0),
             ('paraphrase', '[4,7,10]. The initial value is stored before the first update.', 1.0),
             ('output_only', '[4,7,10]', .4),
             ('wrong_reasoning', '[4,7,10]. The first increment happens before the first append and creates the value 4.', .4),
             ('wrong_all', '[0,3,6,9]. All while loops initialize their counter to zero automatically.', 0.0),
             ('minor_error', '[4,7,10]. i is initialized to 4 and appended before the update. The loop later stops when i reaches 12.', .9),
         )),
    Task('LOOPS_04', 'Give the output and explain why the outer loop continues after break runs.',
         'result = []\nfor base in [10, 20]:\n    for n in [1, 2]:\n        if n == 2:\n            break\n        result.append(base)\nprint(result)', '[10, 20]',
         'break exits only the nearest enclosing loop, the inner loop. The outer loop still processes its next base.', (
             ('exact', '[10,20]. break exits the inner loop only, so the outer loop proceeds to the next base.', 1.0),
             ('paraphrase', '[10,20]. Only the nested loop is stopped; the other loop keeps going.', 1.0),
             ('output_only', '[10,20]', .4),
             ('wrong_reasoning', '[10,20]. break terminates both loops and Python automatically restarts the outer one.', .4),
             ('wrong_all', '[10]. break ends every enclosing loop at once.', 0.0),
         )),
    Task('FUNC_01', 'Give the printed list and explain the difference between callback and callback() in this program.',
         'items = []\ndef record():\n    items.append(7)\ncallback = record\ncallback\ncallback()\nprint(items)', '[7]',
         'callback refers to a function object without calling it. callback() invokes the function once.', (
             ('exact', '[7]. callback alone refers to the function, whereas callback() executes it.', 1.0),
             ('paraphrase', '[7]. Just naming it does nothing; the parentheses make it run.', 1.0),
             ('output_only', '[7]', .4),
             ('wrong_reasoning', '[7]. Both callback and callback() execute the function, but Python deletes the duplicate entry.', .4),
             ('wrong_all', '[7,7]. Both expressions invoke the function once.', 0.0),
         )),
    Task('FUNC_02', 'Give the printed number and explain how the positional arguments bind to a and b.',
         'def difference(a, b):\n    return a - b\nprint(difference(15, 2))', '13',
         'Positional arguments bind in order: a receives 15 and b receives 2; 15 - 2 is 13.', (
             ('exact', '13. The first argument 15 is assigned to a and the second argument 2 to b.', 1.0),
             ('paraphrase', '13. The values go into a then b in the order supplied.', 1.0),
             ('output_only', '13', .4),
             ('wrong_reasoning', '13. Python binds the first argument to b and the second to a.', .4),
             ('wrong_all', '-13. Python binds the arguments in reverse order.', 0.0),
         )),
    Task('FUNC_03', 'Give both printed lines in order and explain the difference between print(6) and return 9.',
         'def f():\n    print(6)\n    return 9\nprint(f())', '6\n9',
         'print(6) displays 6 inside the function. return 9 passes 9 to the caller, which displays it with the outer print.', (
             ('exact', '6 then 9. print(6) displays 6; return 9 sends 9 to the caller, where it is printed.', 1.0),
             ('paraphrase', '6 then 9. The first is shown inside f, the second is handed back and shown outside.', 1.0),
             ('output_only', '6\n9', .4),
             ('wrong_reasoning', '6 then 9. print(6) returns 6 to the caller and return 9 displays 9 by itself.', .4),
             ('wrong_all', '9 only. print inside a function never displays anything.', 0.0),
         )),
    Task('FUNC_04', 'Give both printed lines in order and explain why the outer x has its final value.',
         'x = 3\ndef f():\n    x = 8\n    return x\nprint(f())\nprint(x)', '8\n3',
         'The assignment inside f creates a local x. It does not modify the global x, which remains 3.', (
             ('exact', '8 then 3. The assignment in f is local and does not change the global x.', 1.0),
             ('paraphrase', '8 then 3. The two x names refer to separate variables in different scopes.', 1.0),
             ('output_only', '8\n3', .4),
             ('wrong_reasoning', '8 then 3. The assignment overwrites global x and Python resets it after the call.', .4),
             ('wrong_all', '8 then 8. Assignments inside functions always overwrite global variables.', 0.0),
         )),
)


def check_dataset():
    assert len(TASKS) == 8 and len({t.objective for t in TASKS}) == 8
    for task in TASKS:
        assert len({c[0] for c in task.answers}) == len(task.answers)
        assert all(a.strip() and s in {0., .4, .9, 1.} for _, a, s in task.answers)
        # Only the fixed, author-written snippets above are executed here.
        # Neither the student's answers nor model-generated code are executed.
        output = subprocess.run([sys.executable, '-I', '-c', task.code], capture_output=True,
                                text=True, timeout=5, check=True).stdout.rstrip('\r\n')
        assert output == task.output, (task.objective, output, task.output)
    count = sum(len(t.answers) for t in TASKS)
    assert count == 42
    print(f'DATASET: {len(TASKS)} objectives, {count} fresh answer cases; all 8 trusted outputs verified.')


def summarize(rows):
    graded = [r for r in rows if r['score'] is not None]
    exact = sum(abs(r['score'] - r['expected']) < 1e-8 for r in graded)
    correct = [r for r in rows if r['expected'] == 1]
    false_full = sum(r['score'] == 1 and r['expected'] < 1 for r in graded)
    return dict(total=len(rows), graded=len(graded), exact=exact,
                exact_rate=exact / len(rows), false_full_credits=false_full,
                accepted_correct=sum(r['score'] == 1 for r in correct), correct_total=len(correct),
                mae_graded_pp=round(100*sum(abs(r['score']-r['expected']) for r in graded)/len(graded), 4) if graded else None,
                mean_seconds=round(sum(r['seconds'] for r in rows)/len(rows), 4))


def run_live(repeat, report_dir):
    from config.settings import LLM_MODEL
    from src.models.exercise import Exercise
    from src.skills.rubric_assessment import grade_open_answer, rubric_score, build_feedback
    rows = []
    print(f'LIVE VALIDATION | model={LLM_MODEL} | repeats={repeat}', flush=True)
    for run in range(1, repeat+1):
        for task in TASKS:
            exercise = Exercise(objective_id=task.objective, difficulty=3, exercise_type='open_question',
                                question=task.question, code_snippet=task.code,
                                expected_answer=f'Output: {task.output}\n\n{task.rule}', explanation=task.rule)
            for category, answer, expected in task.answers:
                row = dict(run=run, objective=task.objective, category=category, answer=answer,
                           question=task.question, code=task.code, reference=exercise.expected_answer,
                           expected=expected, score=None, method=None, error=None)
                start = time.perf_counter()
                try:
                    judgment, method = grade_open_answer(exercise, answer)
                    score = rubric_score(judgment)
                    row.update(score=score, method=method, judgment=judgment.model_dump(),
                               feedback=build_feedback(exercise, judgment, score))
                except Exception as exc:
                    row['error'] = f'{type(exc).__name__}: {exc}'
                row['seconds'] = round(time.perf_counter()-start, 4)
                rows.append(row)
                status = 'ERROR' if row['score'] is None else 'PASS' if abs(row['score']-expected)<1e-8 else 'REVIEW'
                obtained = 'ungraded' if row['score'] is None else f"{row['score']:.0%}"
                print(f"[{run}] {task.objective}/{category}: expected {expected:.0%}, obtained {obtained} | {status} | {row['seconds']:.2f}s", flush=True)
                if status != 'PASS':
                    print('  ' + (row['error'] or row['feedback']), flush=True)
    metrics = summarize(rows)
    by_objective = {t.objective:summarize([r for r in rows if r['objective']==t.objective]) for t in TASKS}
    by_category = {c:summarize([r for r in rows if r['category']==c]) for c in sorted({r['category'] for r in rows})}
    # Gate applies to this candidate set only; report the individual scores regardless.
    passed = (metrics['graded'] == metrics['total'] and metrics['exact_rate'] >= .9
              and metrics['false_full_credits'] == 0 and metrics['accepted_correct'] == metrics['correct_total']
              and metrics['mae_graded_pp'] is not None and metrics['mae_graded_pp'] <= 5)
    report_dir = Path(report_dir)
    report_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    model_name = re.sub(r'[^A-Za-z0-9._-]+', '_', LLM_MODEL)
    path = report_dir / f'rubric_validation_{model_name}_{stamp}.json'
    path.write_text(json.dumps(dict(model=LLM_MODEL, repeat=repeat, metrics=metrics, by_objective=by_objective,
                                    by_category=by_category, gate_passed=passed, rows=rows), indent=2, ensure_ascii=False), encoding='utf-8')
    print('\nSUMMARY:', json.dumps(metrics, indent=2))
    print('PER OBJECTIVE:')
    for objective, m in by_objective.items():
        print(f"  {objective}: {m['exact']}/{m['total']} exact; {m['graded']}/{m['total']} graded")
    print(f'Report: {path}')
    print('VALIDATION GATE:', 'PASS' if passed else 'REVIEW')
    return passed


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--live', action='store_true')
    parser.add_argument('--repeat', type=int, default=1)
    parser.add_argument('--report-dir', default='evaluation_results')
    args = parser.parse_args()
    if args.repeat < 1:
        parser.error('--repeat must be positive')
    check_dataset()
    if args.live:
        sys.exit(0 if run_live(args.repeat, args.report_dir) else 1)
