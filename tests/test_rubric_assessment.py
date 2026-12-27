"""Deterministic and mocked policy tests; optional actual model judgments.

The seven live cases are development regressions, not a held-out benchmark.
Run from the project root using python -m tests.test_rubric_assessment --live.
"""
import argparse
from itertools import product
from unittest.mock import patch
from src.models.exercise import Exercise
from src.models.learner import LearnerProfile
from src.skills.rubric_assessment import (RubricJudgment, ReasoningJudgment, ReasoningSelection, RubricSelection, source_spans, resolve_selection, assess_answer,
    rubric_score, check_explicit_output, grade_open_answer, build_feedback)
from src.guardrails.recovery import safe_assess_answer, AssessmentUnavailableError


def make_case():
    return Exercise(objective_id='LOOPS_03', difficulty=3, exercise_type='open_question',
        question='Give the output and explain why the update of i prevents an infinite loop here.',
        code_snippet='result = []\ni = 27\nwhile i < 33:\n    result.append(i)\n    i += 2\nprint(result)',
        expected_answer='Output: [27, 29, 31]\n\ni increases by 2 each iteration. When i reaches 33, the condition becomes false and the loop stops.',
        explanation='The update moves i toward 33 so the condition eventually becomes false.')


CASES = [
    ('exact', '[27, 29, 31]. i increases by 2 until it reaches 33 and i < 33 becomes false.', 'correct','correct','accurate',1.0),
    ('short paraphrase', '[27,29,31]. Adding two eventually makes the test false.', 'correct','correct','accurate',1.0),
    ('typos', '[27,29,31]. i increses by 2 every time so it eventualy reaches the limit and the loop ends.', 'correct','correct','accurate',1.0),
    ('tester answer', '[27,29,31]. the update of i prevents an infinite loop because i will increase 2 by 2 and become equal or above 31, which will stop the loop', 'correct','correct','minor_error',.9),
    ('output only', '[27,29,31]', 'correct','incorrect','accurate',.4),
    ('wrong concept', '[27,29,31]. Python automatically increments i and the update is unnecessary.', 'correct','incorrect','accurate',.4),
    ('wrong answer', 'It prints 0 forever. The condition never changes.', 'incorrect','incorrect','accurate',0.0),
]
PATH = 'src.skills.assessment.generate_structured_response'


def mock_judgment(r, c, p, mistakes=None):
    return RubricJudgment(result=r, reasoning=c, precision=p, result_evidence='',
        reasoning_evidence='', precision_evidence='', misconceptions=mistakes or [])


def reasoning_judgment(answer, c, p, exercise, mistakes=None):
    checked = check_explicit_output(exercise, answer)
    assert checked is not None
    return ReasoningSelection(reasoning=c, precision=p,
        reasoning_id=1 if checked.remainder else 0, precision_id=1 if p=='minor_error' else 0,
        misconceptions=mistakes or [])


def main(live=False):
    profile = LearnerProfile(name='Rubric test', current_objective='LOOPS_03', current_difficulty=3)
    exercise = make_case()
    for r,c,p in product(('correct','partial','incorrect'),('correct','partial','incorrect'),('accurate','minor_error')):
        score = rubric_score(mock_judgment(r,c,p))
        assert 0 <= score <= 1
        assert (score == 1) == (r == c == 'correct' and p == 'accurate')
    print('TEST 1 - RUBRIC ARITHMETIC AND BOUNDS: 18/18 PASS')
    for name, answer, r,c,p,expected in CASES:
        with patch(PATH, return_value=reasoning_judgment(answer,c,p,exercise)) as llm:
            result = safe_assess_answer(profile, exercise, answer)
            assert result.score == expected, (name,result.score)
            assert result.student_answer == answer and result.exercise_id == exercise.exercise_id
            assert result.evaluation_method == ('deterministic' if name=='output only' else 'llm')
            assert llm.call_count == (0 if name=='output only' else 1)
            if name != 'output only':
                assert llm.call_args.args[1] is ReasoningSelection
        print(f'  {name}: {expected:.0%} PASS (mocked reasoning)')
    print('TEST 2 - EXPECTED SCORE POLICY: 7/7 PASS (mocked reasoning)')
    with patch(PATH, return_value=reasoning_judgment(CASES[3][1],'correct','minor_error',exercise,['while_infinite','unknown'])):
        assert not assess_answer(profile,exercise,CASES[3][1]).misconceptions
    with patch(PATH, return_value=reasoning_judgment(CASES[5][1],'incorrect','accurate',exercise,['while_infinite','unknown','while_infinite'])):
        assert assess_answer(profile,exercise,CASES[5][1]).misconceptions == ['while_infinite']
    print('TEST 3 - MISCONCEPTION FILTER: PASS')
    with patch(PATH, side_effect=ConnectionError('Offline')):
        try:
            safe_assess_answer(profile,exercise,'answer')
        except AssessmentUnavailableError:
            pass
        else:
            raise AssertionError('Expected controlled assessment failure')
        # Unambiguous output-only grading no longer needs a model.
        assert safe_assess_answer(profile,exercise,'[27, 29, 31]').score == .4
    print('TEST 4 - OFFLINE RECOVERY: PASS')
    closed = Exercise(objective_id='LOOPS_03',difficulty=1,exercise_type='mcq',question='Choose the output.',options=['1','2','3'],expected_answer='1',explanation='The answer is 1.')
    with patch(PATH) as llm:
        assert safe_assess_answer(profile,closed,'1').score == 1.0
        assert safe_assess_answer(profile,closed,'2').score == 0.0
        llm.assert_not_called()
    print('TEST 5 - CLOSED ANSWER REGRESSION: PASS')
    explicit = [('Output: [27,29,31]. The condition eventually becomes false.','correct'),
                ('27, 29, 31','correct'),('[27,31,29]','incorrect'),('[27,29,31,33]','incorrect'),
                ('It prints 0 forever. The condition never changes.','incorrect'),
                ('[27,29,31,]','correct'),('It prints [27, 29, 31].','correct')]
    for answer, expected in explicit:
        assert check_explicit_output(exercise,answer).grade == expected
    ambiguous = ['[27,29,31] + [33]', 'It might be [27,29,31]', '[0]. Actually [27,29,31]', '27,29,31.5', 'It prints 27 then 29 then 31.']
    for answer in ambiguous:
        assert check_explicit_output(exercise,answer) is None, answer
    other = exercise.model_copy(update={'question':'Explain the purpose of the update.'})
    assert check_explicit_output(other,'[27,29,31]') is None
    print('TEST 6 - EXACT OUTPUT AND AMBIGUOUS ANSWERS: 13/13 PASS')
    # Invalid source index must never fabricate evidence or award a grade.
    invented = ReasoningSelection(reasoning='correct',reasoning_id=99,precision='accurate')
    valid = reasoning_judgment(CASES[1][1],'correct','accurate',exercise)
    with patch(PATH,side_effect=[invented,valid]) as llm:
        assert safe_assess_answer(profile,exercise,CASES[1][1]).score == 1
        assert llm.call_count == 2
    with patch(PATH,return_value=invented) as llm:
        try:
            safe_assess_answer(profile,exercise,CASES[1][1])
        except AssessmentUnavailableError:
            assert llm.call_count == 2
        else:
            raise AssertionError('An invalid source ID should not produce a grade')
    print('TEST 7 - INVALID SOURCE ID RETRY AND SAFE FAILURE: PASS')
    # Generic path is still available for an open function question and for
    # natural-language output formats that cannot be compared safely in Python.
    generic = Exercise(objective_id='FUNC_03', difficulty=3, exercise_type='open_question',
        question='Explain what is printed and what is returned.', code_snippet='def f():\n    print(5)\n    return 7',
        expected_answer='Prints 5 and returns 7.', explanation='print displays 5; return sends 7 to the caller.')
    answer = 'It displays 5 and passes 7 to the caller.'
    good = RubricSelection(result='correct', result_id=1, reasoning='correct',
        reasoning_id=1, precision='accurate')
    with patch(PATH,return_value=good) as llm:
        assert safe_assess_answer(profile,generic,answer).score == 1
        assert llm.call_args.args[1] is RubricSelection
    bad = good.model_copy(update={'reasoning_id':99})
    with patch(PATH,return_value=bad):
        try:
            safe_assess_answer(profile,generic,answer)
        except AssessmentUnavailableError:
            pass
        else:
            raise AssertionError('Expected safe failure for generic invalid source ID')
    print('TEST 8 - GENERIC OPEN QUESTION AND EVIDENCE: PASS')
    # No exact copying needed, and an unambiguous single span can be resolved
    # even if the model leaves its ID at the default zero.
    text = 'Adding two eventually makes the test false.'
    inferred = resolve_selection(ReasoningSelection(reasoning='correct', precision='accurate'), text)
    assert inferred.reasoning_evidence == text
    assert inferred.precision_evidence == ''
    text = 'The output is correct. The counter changes until the condition is false.'
    assert source_spans(text) == {1:'The output is correct.',2:'The counter changes until the condition is false.'}
    resolved = resolve_selection(RubricSelection(result='correct',result_id=1,reasoning='correct',reasoning_id=2,precision='accurate'),text,text)
    assert resolved.result_evidence == 'The output is correct.'
    assert resolved.reasoning_evidence == 'The counter changes until the condition is false.'
    for selection, source in [(ReasoningSelection(reasoning='correct',precision='accurate'),text),
                              (ReasoningSelection(reasoning='correct',precision='accurate',reasoning_id=99),'Valid passage.'),
                              (ReasoningSelection(reasoning='correct',precision='accurate',reasoning_id=1),'[1, 2, 3]')]:
        try:
            resolve_selection(selection, source)
        except ValueError:
            pass
        else:
            raise AssertionError('Ambiguous, invalid or numeric-only evidence should be rejected')
    # The model can no longer inject arbitrary copied evidence through its schema.
    assert 'reasoning_evidence' not in ReasoningSelection.model_fields
    assert 'result_evidence' not in RubricSelection.model_fields
    print('TEST 9 - SOURCE INDEX RESOLUTION AND SINGLE PASSAGE: PASS')
    if live:
        from config.settings import LLM_MODEL
        failures = []; errors = []; deviations = []; false_full = 0
        print(f'\nLIVE EVALUATION (configured model: {LLM_MODEL}; 7 development cases):')
        for name,answer,_,_,_,expected in CASES:
            try:
                judgment, method = grade_open_answer(exercise,answer)
                score = rubric_score(judgment)
                ok = abs(score-expected) < 1e-8
                print(f'{name}: expected {expected:.0%}, obtained {score:.0%}: {"PASS" if ok else "REVIEW"} ({method})')
                print(f'  result={judgment.result}; reasoning={judgment.reasoning}; precision={judgment.precision}')
                print(f'  result evidence: {judgment.result_evidence!r}')
                print(f'  reasoning evidence: {judgment.reasoning_evidence!r}')
                print(f'  precision evidence: {judgment.precision_evidence!r}')
                print(f'  {build_feedback(exercise,judgment,score)}')
                deviations.append(abs(score-expected))
                false_full += int(score == 1 and expected < 1)
                if not ok: failures.append(name)
            except Exception as error:
                print(f'{name}: ERROR {type(error).__name__}: {error}')
                errors.append(name)
        print(f'Live exact score matches: {len(CASES)-len(failures)-len(errors)}/{len(CASES)}')
        print(f'Graded cases: {len(deviations)}/{len(CASES)}; false full credits: {false_full}; ungraded cases: {len(errors)}')
        if deviations: print(f'Mean absolute grade error (graded cases): {sum(deviations)/len(deviations)*100:.2f} percentage points')
        assert not (failures or errors), f'Live grades require review: {failures}; ungraded: {errors}'
    print('All rubric assessment tests passed!')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--live', action='store_true')
    main(parser.parse_args().live)
