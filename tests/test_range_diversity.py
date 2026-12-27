"""Range task-family regression tests. No real LLM calls."""
from collections import Counter
from contextlib import redirect_stdout
from io import StringIO
from unittest.mock import patch

from src.models.learner import LearnerProfile, MasteryRecord
from src.generators.history import record_delivery, get_history
from src.generators.range_families import FAMILIES, infer_range_family
from src.skills.range_generator import RANGE_FOCUS_IDS, generate_hybrid_range_exercise
from src.guardrails.exercise_quality import extract_range_signatures, exercise_quality_issue
from src.tools.answer_validator import assess_deterministic_answer


def make_profile(focus, level):
    p = LearnerProfile(name='Range diversity', current_objective='LOOPS_01',
        current_difficulty=level, diagnostic_completed=True)
    p.mastery['LOOPS_01'] = MasteryRecord(score=.5, attempts=2,
        misconceptions={focus: 2}, active_misconceptions={focus: 2})
    return p


def main():
    count = 0
    with patch('src.skills.range_generator.generate_structured_response') as llm:
        for focus in RANGE_FOCUS_IDS:
            for level in (1, 2, 3):
                p = make_profile(focus, level)
                counts = Counter()
                seen = set(extract_range_signatures('range(3, 7)'))
                prev_q, prev_code = '', ''
                for _ in range(6):
                    exercise, meta = generate_hybrid_range_exercise(p,
                        lesson_text='range(3, 7)', previous_question=prev_q, previous_code=prev_code)
                    assert meta['focus'] == focus
                    assert not meta['llm_called']
                    family = meta['exercise_family']
                    assert family == infer_range_family(exercise.question, level)
                    counts[family] += 1
                    signatures = extract_range_signatures(exercise.question + '\n' + (exercise.code_snippet or ''))
                    assert len(signatures) == 1 and not (seen & signatures)
                    seen.update(signatures)
                    assert exercise_quality_issue(exercise, lesson_text='range(3, 7)',
                        previous_question=prev_q, previous_code=prev_code) is None
                    if level == 1:
                        assert exercise.exercise_type == 'mcq'
                        assert len(set(exercise.options)) == 3
                        assert assess_deterministic_answer(exercise, exercise.expected_answer).score == 1
                        for option in exercise.options:
                            if option != exercise.expected_answer:
                                assert assess_deterministic_answer(exercise, option).score == 0
                    elif level == 2:
                        assert exercise.exercise_type == 'code_output'
                        # Only execute code from trusted templates, never user/model code.
                        stdout = StringIO()
                        with redirect_stdout(stdout):
                            exec(compile(exercise.code_snippet, '<trusted range template>', 'exec'),
                                 {'__builtins__': {'print': print, 'range': range, 'list': list}})
                        assert stdout.getvalue().strip() == exercise.expected_answer
                        assert assess_deterministic_answer(exercise, exercise.expected_answer).score == 1
                    else:
                        assert exercise.exercise_type == 'open_question'
                        values = list(range(*next(iter(signatures))))
                        assert str(values) in exercise.expected_answer
                    record_delivery(p, exercise, focus)
                    prev_q, prev_code = exercise.question, exercise.code_snippet or ''
                    count += 1
                assert counts == Counter({family: 2 for family in FAMILIES[level]})
                restored = LearnerProfile.model_validate_json(p.model_dump_json())
                assert get_history(restored) == get_history(p)
                assert len(get_history(restored)) == 6
                print(f'{focus} / level {level}: {dict(counts)} PASS')
        llm.assert_not_called()
    print(f'\nPassed: {count}/54 exercise cases')
    print('All range diversity tests passed!')


if __name__ == '__main__':
    main()
