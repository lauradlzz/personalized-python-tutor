"""Independent candidate evaluation set for the revised reasoning-only prompt.

Run python -m tests.test_rubric_final_validation to check the fixed test set.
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
    Task('LOOPS_01', 'Give the output and explain the default starting value.',
         'print(list(range(4)))', '[0, 1, 2, 3]',
         'With one argument, range starts at zero by default; the argument is the excluded stop.', (
             ('exact', '[0,1,2,3]. A single argument specifies stop, so start defaults to 0.', 1.),
             ('wrong_reasoning', '[0,1,2,3]. Python begins at one and print inserts a zero.', .4),
             ('output_only', '[0,1,2,3]', .4),)),
    Task('LOOPS_01', 'Give the output and explain how the step affects the values.',
         'print(list(range(12, 2, -4)))', '[12, 8, 4]',
         'The negative step subtracts four from each successive value until the next value would be at or below stop.', (
             ('paraphrase', '12, 8, 4. Each jump goes down by four.', 1.),
             ('wrong_all', '[12, 11, 10]. The third argument sets the number of items.', 0.),)),
    Task('LOOPS_02', 'Give the output and explain why the final append happens only once.',
         'items = []\nfor n in [2, 5]:\n    items.append(n)\nitems.append(99)\nprint(items)', '[2, 5, 99]',
         'The last append is outside the indented loop body and runs once after iteration.', (
             ('exact', '[2,5,99]. The last append is outside the loop body.', 1.),
             ('wrong_reasoning', '[2,5,99]. The last append is inside the loop but repeated values are automatically removed.', .4),)),
    Task('LOOPS_02', 'Give the output and explain which values the loop variable receives.',
         'result = []\nfor n in [8, 2, 8]:\n    result.append(n + 1)\nprint(result)', '[9, 3, 9]',
         'The loop variable receives the list items in order, including duplicates, not their indices.', (
             ('paraphrase', '[9,3,9]. n takes each actual item, one after another.', 1.),
             ('wrong_all', '[1,2,3]. n is always the index of the item.', 0.),)),
    Task('LOOPS_03', 'Give the output and explain why the loop terminates.',
         'i = 10\nresult = []\nwhile i > 2:\n    result.append(i)\n    i -= 3\nprint(result)', '[10, 7, 4]',
         'Subtracting three moves i toward a value that makes i > 2 false; i becomes 1.', (
             ('exact', '[10,7,4]. Decreasing i eventually makes the condition false.', 1.),
             ('wrong_reasoning', '[10,7,4]. while has an automatic iteration limit, so the decrement does not matter.', .4),
             ('minor_error', '[10,7,4]. Subtracting three eventually makes the condition false. i ends at 0.', .9),)),
    Task('LOOPS_03', 'Give the output and explain why the body does not execute.',
         'i = 7\nresult = []\nwhile i < 3:\n    result.append(i)\n    i += 1\nprint(result)', '[]',
         'The condition is checked before the first iteration and is initially false.', (
             ('paraphrase', '[]. The test fails before it gets into the body.', 1.),
             ('wrong_all', '[7]. A while loop always runs at least once.', 0.),)),
    Task('LOOPS_04', 'Give the output and explain what continue does.',
         'result = []\nfor n in [1, 2, 3, 4]:\n    if n == 3:\n        continue\n    result.append(n)\nprint(result)', '[1, 2, 4]',
         'continue skips the remaining statements of the current iteration, then the loop proceeds.', (
             ('exact', '[1,2,4]. continue skips the rest of the iteration for 3, not the whole loop.', 1.),
             ('wrong_reasoning', '[1,2,4]. continue ends the entire loop and Python restarts it later.', .4),)),
    Task('LOOPS_04', 'Give the output and explain the effect of break.',
         'result = []\nfor n in [5, 6, 7]:\n    if n == 6:\n        break\n    result.append(n)\nprint(result)', '[5]',
         'break exits the enclosing loop immediately; neither 6 nor 7 is appended.', (
             ('paraphrase', '[5]. On hitting break it leaves the loop altogether.', 1.),
             ('wrong_all', '[5,7]. break skips just the current iteration.', 0.),)),
    Task('FUNC_01', 'Give the output and explain when the body executes.',
         'items = []\ndef add():\n    items.append(3)\nprint(items)', '[]',
         'Defining a function does not execute its body; no call occurs.', (
             ('exact', '[]. def creates the function but it is never called.', 1.),
             ('wrong_reasoning', '[]. The function runs during definition but its side effects are erased.', .4),)),
    Task('FUNC_01', 'Give the output and explain why the second append runs before the first.',
         'items = []\ndef mark():\n    items.append(1)\nitems.append(2)\nmark()\nprint(items)', '[2, 1]',
         'The append outside the definition runs before the call; the function body executes only on the call.', (
             ('paraphrase', '[2,1]. Two is added at top level; one is added when mark is called.', 1.),
             ('wrong_all', '[1,2]. The definition executes its body immediately.', 0.),)),
    Task('FUNC_02', 'Give the output and explain how the arguments are bound.',
         'def encode(a, b):\n    return 10*a + b\nprint(encode(2, 6))', '26',
         'Positional binding puts 2 into a and 6 into b in supplied order.', (
             ('exact', '26. The first supplied value goes to a, the second to b.', 1.),
             ('wrong_reasoning', '26. Positional arguments are assigned to parameters in reverse order.', .4),
             ('output_only', '26', .4),)),
    Task('FUNC_02', 'Give the output and explain the difference between parameter and argument.',
         'def double(amount):\n    return amount * 2\nprint(double(11))', '22',
         'amount is the parameter in the definition; 11 is the argument supplied at the call.', (
             ('paraphrase', '22. amount is the placeholder; 11 is the value passed in.', 1.),
             ('wrong_all', '11. 11 is the parameter and amount is the supplied argument.', 0.),)),
    Task('FUNC_03', 'Give both printed lines and explain why the second is None.',
         'def show():\n    print(4)\nprint(show())', '4\nNone',
         'The inner print displays 4; without an explicit return the function returns None, displayed by the outer print.', (
             ('exact', '4 then None. The inner print displays 4, and no return means None is returned.', 1.),
             ('wrong_reasoning', '4 then None. print returns 4 but the outer print converts that number to None.', .4),
             ('output_only', '4\nNone', .4),)),
    Task('FUNC_03', 'Give the output and explain why the second return is not reached.',
         'def f():\n    return 8\n    return 12\nprint(f())', '8',
         'Executing return exits the function immediately, so the later return is unreachable.', (
             ('paraphrase', '8. The first return leaves the function, so nothing after it runs.', 1.),
             ('wrong_all', '12. Every return executes and the final one wins.', 0.),)),
    Task('FUNC_04', 'Give both printed lines and explain why the outer variable is unchanged.',
         'x = 2\ndef f():\n    x = 9\n    print(x)\nf()\nprint(x)', '9\n2',
         'The assignment inside f is local to f and does not change the global variable.', (
             ('exact', '9 then 2. x inside the function is local, independent of global x.', 1.),
             ('wrong_reasoning', '9 then 2. The assignment changes global x but Python undoes it after every call.', .4),)),
    Task('FUNC_04', 'Give the output and explain why global x changes.',
         'x = 3\ndef f():\n    global x\n    x = 10\nf()\nprint(x)', '10',
         'The global declaration makes the assignment target the module-level x.', (
             ('paraphrase', '10. global tells the function to write to the outer x instead of creating a local one.', 1.),
             ('wrong_all', '3. global forces the assignment to be local.', 0.),)),
)


def check_dataset():
    assert len(TASKS) == 16 and len({t.objective for t in TASKS}) == 8
    for task in TASKS:
        assert len({c[0] for c in task.answers}) == len(task.answers)
        assert all(a.strip() and s in {0., .4, .9, 1.} for _, a, s in task.answers)
        # Only the fixed, author-written snippets above are executed here.
        # Neither the student's answers nor model-generated code are executed.
        output = subprocess.run([sys.executable, '-I', '-c', task.code], capture_output=True,
                                text=True, timeout=5, check=True).stdout.rstrip('\r\n')
        assert output == task.output, (task.objective, output, task.output)
    count = sum(len(t.answers) for t in TASKS)
    assert count == 36
    print(f'DATASET: 8 objectives, {len(TASKS)} programs, {count} fresh answer cases; all 16 trusted outputs verified.')


def summarize(rows):
    graded = [r for r in rows if r['score'] is not None]
    exact = sum(abs(r['score'] - r['expected']) < 1e-8 for r in graded)
    correct = [r for r in rows if r['expected'] == 1]
    false_full = sum(r['score'] == 1 and r['expected'] < 1 for r in graded)
    return dict(total=len(rows), graded=len(graded), exact=exact,
                exact_rate=exact / len(rows), false_full_credits=false_full, severe_overgrades=sum(r['expected'] <= .4 and r['score'] >= .8 for r in graded),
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
                row = dict(run=run, objective=task.objective, category=category, task=task.question, answer=answer,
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
              and metrics['false_full_credits'] == 0 and metrics['severe_overgrades'] == 0 and metrics['accepted_correct'] == metrics['correct_total']
              and metrics['mae_graded_pp'] is not None and metrics['mae_graded_pp'] <= 5)
    report_dir = Path(report_dir)
    report_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    model_name = re.sub(r'[^A-Za-z0-9._-]+', '_', LLM_MODEL)
    path = report_dir / f'rubric_final_validation_{model_name}_{stamp}.json'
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
