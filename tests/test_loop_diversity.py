"""Exercise-family rotation and reference checks for LOOPS_02..04."""
from collections import Counter
from contextlib import redirect_stdout
from io import StringIO
from unittest.mock import patch

from src.models.learner import LearnerProfile, MasteryRecord
from src.generators.history import get_history, record_delivery, normalize_code
from src.generators.loops import LOOP_FOCUSES, generate_hybrid_loop_exercise, make_example
from src.generators.loop_families import FAMILIES, infer_loop_family, build_diverse_loop_exercise, details
from src.guardrails.exercise_quality import exercise_quality_issue
from src.tools.answer_validator import assess_deterministic_answer


def student(objective, focus, level):
    p = LearnerProfile(name='Loop diversity', current_objective=objective,
        current_difficulty=level, diagnostic_completed=True)
    p.mastery[objective] = MasteryRecord(score=.5, attempts=2,
        misconceptions={focus: 2}, active_misconceptions={focus: 2})
    return p


def run_trusted(code):
    # Only the fixed templates constructed by our own generators are executed.
    output = StringIO()
    with redirect_stdout(output):
        exec(compile(code, '<trusted loop template>', 'exec'),
             {'__builtins__': {'print': print, 'len': len}})
    return output.getvalue().strip()


def check_exercise(exercise, focus, family, level):
    assert exercise.code_snippet
    output = run_trusted(exercise.code_snippet)
    if level == 1:
        assert exercise.exercise_type == 'mcq'
        assert len(set(exercise.options)) == 3
        assert assess_deterministic_answer(exercise, exercise.expected_answer).score == 1
        for option in exercise.options:
            if option != exercise.expected_answer:
                assert assess_deterministic_answer(exercise, option).score == 0
        if family == 'output_prediction':
            assert exercise.expected_answer == output
        else:
            assert exercise.expected_answer in exercise.explanation
            assert focus in exercise.misconceptions.values()
    elif level == 2:
        assert exercise.exercise_type == 'code_output'
        assert exercise.expected_answer == output
        assert assess_deterministic_answer(exercise, output).score == 1
    else:
        assert exercise.exercise_type == 'open_question'
        assert exercise.expected_answer.splitlines()[0] == f'Output: {output}'
    assert exercise_quality_issue(exercise) is None


def main():
    count = 0
    with patch('src.generators.planner.generate_structured_response') as llm:
        for objective, focuses in LOOP_FOCUSES.items():
            for focus in focuses:
                for level in (1, 2, 3):
                    p = student(objective, focus, level)
                    counts = Counter()
                    programs = set()
                    prev_q, prev_code = '', ''
                    claim_outputs = set()
                    # Even with fixed attempts, history should enforce diversity.
                    for _ in range(6):
                        exercise, meta = generate_hybrid_loop_exercise(p,
                            previous_question=prev_q, previous_code=prev_code)
                        assert meta['focus'] == focus and not meta['llm_called']
                        family = meta['exercise_family']
                        assert family == infer_loop_family(exercise.question, level)
                        counts[family] += 1
                        code = normalize_code(exercise.code_snippet)
                        assert code not in programs
                        programs.add(code)
                        check_exercise(exercise, focus, family, level)
                        if family == 'claim_check':
                            claim_outputs.add(exercise.expected_answer)
                        assert exercise_quality_issue(exercise, previous_question=prev_q,
                            previous_code=prev_code) is None
                        record_delivery(p, exercise, focus)
                        prev_q, prev_code = exercise.question, exercise.code_snippet
                        count += 1
                    assert counts == Counter({family: 2 for family in FAMILIES[level]})
                    if level == 2:
                        assert claim_outputs == {'True', 'False'}
                    restored = LearnerProfile.model_validate_json(p.model_dump_json())
                    assert get_history(restored) == get_history(p)
                    print(f'{focus} / level {level}: {dict(counts)} PASS')
        llm.assert_not_called()
    assert count == 144
    print(f'\nPassed: {count}/144 exercise cases')

    count = 0
    for objective, focuses in LOOP_FOCUSES.items():
        for focus in focuses:
            for level in (1, 2, 3):
                for n in range(3, 24):
                    example = make_example(focus, n, level)
                    for family in FAMILIES[level][1:]:
                        exercise = build_diverse_loop_exercise(objective=objective,
                            difficulty=level, focus=focus, family=family,
                            example=example, n=n, attempts=n, claim_true=n % 2 == 0)
                        check_exercise(exercise, focus, family, level)
                        if level == 1:
                            assert exercise.expected_answer == details(focus, example)[0]
                        count += 1
    assert count == 1008
    print(f'Additional family template cases: {count}/1008 PASS')
    print('All loop diversity tests passed!')


if __name__ == '__main__':
    main()
