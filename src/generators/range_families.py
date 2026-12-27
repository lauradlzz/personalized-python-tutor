"""Trusted variations of reasoning tasks for the range objective."""
from collections import Counter
from src.models.exercise import Exercise
from src.generators.history import get_history

FAMILIES = {
    1: ('output_prediction', 'concept_check', 'error_identification'),
    2: ('output_prediction', 'focused_output', 'claim_check'),
    3: ('code_reasoning', 'debug_reasoning', 'practical_application'),
}
PREFIXES = {
    'concept_check': 'Which statement is correct about ',
    'error_identification': 'A student predicts ',
    'focused_output': 'Read the program and give the single value printed.',
    'claim_check': 'Does the program confirm the prediction? Give the printed Python boolean',
    'debug_reasoning': 'Correct this reasoning: ',
    'practical_application': 'An application assigns numbered labels using ',
}


def infer_range_family(question, difficulty):
    for family, prefix in PREFIXES.items():
        if question.startswith(prefix):
            return family
    return 'code_reasoning' if difficulty == 3 else 'output_prediction'


def choose_range_family(profile):
    level = profile.current_difficulty
    history = get_history(profile)
    families = FAMILIES[level]
    counts = Counter(infer_range_family(entry.question, entry.difficulty)
                     for entry in history if entry.difficulty == level)
    # Balance the whole level, not just a single focus. Tie-break by the
    # declared order for reproducible results, with no extra model call.
    return min(families, key=lambda family: counts[family])


def misconception_details(focus, start, stop, step, values):
    if focus == 'range_start':
        return ('The first value is 0 because a one-argument range defaults to start=0.',
                'The first value is 1 because counting starts at 1.',
                f'The first value is {stop} because the argument is the start.',
                values[1:], 'why the first label is zero')
    if focus == 'range_upper_bound':
        return (f'The stop value {stop} is excluded.',
                f'The stop value {stop} is included as the last value.',
                'The first value is always excluded.',
                values + [stop], f'why the label {stop} is excluded')
    return (f'The step {step} is the change between consecutive values.',
            f'The step {step} is the number of values to generate.',
            'The step is ignored and the change is always 1.',
            list(range(start, stop, -1 if step < 0 else 1)),
            f'how the step {step} determines the order and spacing of labels')


def build_diverse_range_exercise(*, family, focus, difficulty, attempts,
                                 expression, start, stop, step, values, explanation, claim_true=False):
    correct, wrong1, wrong2, wrong_values, why = misconception_details(
        focus, start, stop, step, values)
    common = dict(objective_id='LOOPS_01', difficulty=difficulty)
    if family in ('concept_check', 'error_identification'):
        if family == 'concept_check':
            question = f'Which statement is correct about {expression}?'
            answer, distractors = correct, [wrong1, wrong2]
            mapping = {wrong1: focus, wrong2: 'range_start' if focus == 'range_upper_bound' else focus}
        else:
            question = (f'A student predicts {wrong_values} for {expression}. '
                        'Which explanation identifies the mistake?')
            answer = correct
            # These alternatives are claims, not additional code to execute.
            distractors = [wrong1, 'The prediction is correct as written.']
            mapping = {item: focus for item in distractors}
        options = [answer, *distractors]
        rotation = attempts % 3
        return Exercise(**common, exercise_type='mcq', question=question,
            options=options[rotation:] + options[:rotation], expected_answer=answer,
            explanation=correct + ' ' + explanation, misconceptions=mapping)
    if family == 'focused_output':
        if focus == 'range_start':
            code = f'values = list({expression})\nprint(values[0])'
            hint, output = 'The index [0] selects the first element.', values[0]
            wrong_outputs = [1, stop]
        elif focus == 'range_upper_bound':
            code = f'values = list({expression})\nprint(values[-1])'
            hint, output = 'The index [-1] selects the last element.', values[-1]
            wrong_outputs = [stop]
        else:
            code = f'values = list({expression})\nprint(values[1] - values[0])'
            hint, output = 'The subtraction compares the second and first elements.', step
            wrong_outputs = [1, len(values)]
        return Exercise(**common, exercise_type='code_output',
            question=PREFIXES[family] + f' For {expression}, {hint[0].lower() + hint[1:]}', code_snippet=code,
            expected_answer=str(output), explanation=explanation + f' {hint} Output: {output}.',
            misconceptions={str(wrong): focus for wrong in wrong_outputs if wrong != output})
    if family == 'claim_check':
        # Alternate truth values using the number of earlier claim checks.
        prediction = values if claim_true else wrong_values
        # For a default-start range, wrong_values differs by its first item;
        # for all other cases it differs by boundary or step.
        output = str(values == prediction)
        code = f'values = list({expression})\nprint(values == {prediction})'
        return Exercise(**common, exercise_type='code_output',
            question=PREFIXES[family] + f' (True or False) for {expression}. The operator == tests equality.',
            code_snippet=code, expected_answer=output,
            explanation=explanation + f' Comparing with {prediction} gives {output}.',
            misconceptions={'True': focus} if not claim_true else {})
    if family == 'debug_reasoning':
        question = (f'Correct this reasoning: "{expression} generates {wrong_values}." '
                    f'Give the actual values and explain {why.replace("label", "value")}.')
        return Exercise(**common, exercise_type='open_question', question=question,
            expected_answer=explanation + ' ' + correct, explanation=explanation + ' ' + correct)
    if family == 'practical_application':
        question = (f'An application assigns numbered labels using {expression}. '
                    f'How many labels are assigned, what are they, and explain {why}.')
        reference = f'{len(values)} labels: {values}. {correct} {explanation}'
        return Exercise(**common, exercise_type='open_question', question=question,
            expected_answer=reference, explanation=reference)
    raise ValueError(f'Unsupported range exercise family: {family}')
