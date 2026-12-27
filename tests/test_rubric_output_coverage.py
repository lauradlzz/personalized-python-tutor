"""Regression tests for output parsing and single-source reasoning.
No live LLM required; mocked grades test plumbing, not semantic accuracy.
The 42 previously evaluated cases are now regression data, not a held-out set.
"""
from unittest.mock import patch
from src.models.exercise import Exercise
from src.skills.rubric_assessment import (check_explicit_output, grade_open_answer,
    rubric_score, ReasoningSelection)
from tests.test_rubric_validation import TASKS, check_dataset

PATH = 'src.skills.assessment.generate_structured_response'


def make(task):
    return Exercise(objective_id=task.objective, difficulty=3, exercise_type='open_question',
                    question=task.question, code_snippet=task.code,
                    expected_answer=f'Output: {task.output}\n\n{task.rule}', explanation=task.rule)


def main():
    check_dataset()
    count = 0
    for task in TASKS:
        exercise = make(task)
        for category, answer, expected in task.answers:
            checked = check_explicit_output(exercise, answer)
            assert checked is not None, (task.objective, category, answer)
            assert checked.grade == ('incorrect' if category == 'wrong_all' else 'correct'), (task.objective, category, checked)
            assert bool(checked.remainder) == (category != 'output_only'), (task.objective, category)
            # Intentionally omit IDs: the complete reasoning is the one known source.
            judgment = ReasoningSelection(reasoning='correct' if expected >= .9 else 'incorrect',
                precision='minor_error' if expected == .9 else 'accurate')
            with patch(PATH, return_value=judgment) as llm:
                graded, method = grade_open_answer(exercise, answer)
                assert rubric_score(graded) == expected, (task.objective, category, graded)
                assert llm.call_count == (0 if category == 'output_only' else 1)
                if category != 'output_only':
                    assert llm.call_args.args[1] is ReasoningSelection
                if expected >= .9:
                    assert graded.reasoning_evidence == checked.remainder
                if expected == .9:
                    assert graded.precision_evidence == checked.remainder
            count += 1
    print(f'OUTPUT COVERAGE AND MOCKED SCORE ROUTING: {count}/{count} PASS')
    # Exercise shapes from the actual range / loops / functions generators.
    base = make(TASKS[0])
    range_exercise = base.model_copy(update={
        'question':'Explain which values range(9, 0, -3) generates and why 0 is excluded.',
        'expected_answer':'The sequence starts at 9, uses a step of -3, and excludes the stop value 0. The resulting values are [9, 6, 3].'})
    assert check_explicit_output(range_exercise, '[9,6,3]').grade == 'correct'
    debug = range_exercise.model_copy(update={'question':'Correct this reasoning: "range(9, 0, -3) generates [9, 6, 3, 0]." Give the actual values and explain why the value 0 is excluded.'})
    assert check_explicit_output(debug, '[9,6,3]. The endpoint is excluded.').grade == 'correct'
    count_exercise = range_exercise.model_copy(update={'question':'An application assigns numbered labels using range(9, 0, -3). How many labels are assigned, what are they, and explain why 0 is excluded?', 'expected_answer':'3 labels: [9, 6, 3]. The stop is excluded.'})
    assert check_explicit_output(count_exercise, '[9,6,3]') is None  # count also required
    assert check_explicit_output(count_exercise, '3 labels: [9,6,3]. The endpoint is excluded.').grade == 'correct'
    assert check_explicit_output(count_exercise, '4 labels: [9,6,3]').grade == 'partial'
    assert check_explicit_output(count_exercise, '4 labels: [0,3,6,9]').grade == 'incorrect'
    f = make(TASKS[4])
    f = f.model_copy(update={'question':'Give the output and explain when the function body executes.', 'expected_answer':'Output:\n[7]\n\nThe body executes on a call.'})
    assert check_explicit_output(f, '[7]').grade == 'correct'
    e = f.model_copy(update={'question':'Identify the exception class and explain why the arguments do not match.', 'expected_answer':'Exception:\nTypeError\n\nWrong argument count.'})
    assert check_explicit_output(e, 'TypeError. The count is wrong.').grade == 'correct'
    e = e.model_copy(update={'question':'Give the output and explain why the function returns this value.', 'expected_answer':'Output:\nNone\n\nThere is no return.'})
    assert check_explicit_output(e, 'None').grade == 'correct'
    e = e.model_copy(update={'expected_answer':'Output:\nTrue\n\nThe comparison is true.'})
    assert check_explicit_output(e, 'True').grade == 'correct'
    e = make(TASKS[6]).model_copy(update={'expected_answer':'Output:\n6\n9\n\nThe first print displays 6.'})
    for answer in ['6 then 9','6\n9','6, 9','Output: 6\n9']:
        assert check_explicit_output(e, answer).grade == 'correct', answer
    assert check_explicit_output(e, '9 only. The first is not printed.').grade == 'incorrect'
    assert check_explicit_output(e, '[6,9]') is None  # shorthand or literal list? semantic path
    print('GENERATOR REFERENCE FORMATS: PASS')
    scalar = make(TASKS[5])
    for answer in ['13.5','13 + 2','13 or 15','13. Actually 15','13, 14 or 15','13. 14','13e2','13/2']:
        assert check_explicit_output(scalar, answer) is None, answer
    assert check_explicit_output(scalar, '[13]').grade == 'incorrect'
    for answer in ['[9,6,3] + [0]', '[9,6,3]. Actually [0]', '[9,6,3]. or [0]', '9,6,3.5']:
        assert check_explicit_output(base, answer) is None, answer
    print('AMBIGUOUS OUTPUTS AND TYPE SEPARATION: PASS')
    print('All rubric output coverage tests passed!')


if __name__ == '__main__':
    main()
