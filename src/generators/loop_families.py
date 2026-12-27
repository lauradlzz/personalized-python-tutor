"""Controlled reasoning tasks for the three loop objectives.

Family identifiers are inferred from stable question prefixes, so existing
persisted exercise histories remain readable without a schema migration.
"""
from collections import Counter
from src.generators.history import get_history
from src.models.exercise import Exercise

FAMILIES = {
    1: ('output_prediction', 'concept_check', 'error_identification'),
    2: ('output_prediction', 'focused_output', 'claim_check'),
    3: ('code_reasoning', 'debug_reasoning', 'practical_application'),
}
PREFIXES = {
    'concept_check': 'Which rule explains the following program?',
    'error_identification': 'A student makes this claim:',
    'focused_output': 'Trace the specific state requested below.',
    'claim_check': 'Check the prediction by reading the program.',
    'debug_reasoning': 'Correct this reasoning:',
    'practical_application': 'Practical scenario:',
}


def infer_loop_family(question, difficulty):
    for family, prefix in PREFIXES.items():
        if question.startswith(prefix):
            return family
    return 'code_reasoning' if difficulty == 3 else 'output_prediction'


def choose_loop_family(profile):
    level = profile.current_difficulty
    counts = Counter(infer_loop_family(entry.question, entry.difficulty)
                     for entry in get_history(profile) if entry.difficulty == level)
    return min(FAMILIES[level], key=lambda family: counts[family])


# Correct and incorrect conceptual claims, and a distinct practical context.
RULES = {
    'for_iteration': (
        'A for loop over a list assigns each element to the loop variable.',
        'The loop variable receives the position of each element instead of its value.',
        'Only the last element is visited.',
        'A sensor records readings in a list. Explain which readings are collected and why their actual values, not their positions, are stored.'),
    'for_indentation': (
        'The indented body repeats; the unindented addition runs once after the loop.',
        'The unindented addition runs once for every element.',
        'The unindented addition never runs.',
        'An order contains several item prices and one fixed service fee. Interpret the total and explain where the fee belongs so it is charged once.'),
    'for_accumulator': (
        'Initializing total before the loop allows the running sum to accumulate.',
        'Resetting total inside every iteration preserves the entire sum.',
        'The final total always equals the last element.',
        'A shop adds sales from several days. Explain the final total and why resetting the running sum on each day would lose information.'),
    'while_infinite': (
        'Updating i moves it toward the stopping boundary so the condition eventually becomes false.',
        'The loop would still terminate if the update of i were removed.',
        'A while loop automatically increments its condition variable.',
        'A counter advances in fixed steps until a limit. Explain the recorded values and why removing the update would prevent termination.'),
    'while_condition': (
        'The condition is checked before each iteration; a strict less-than excludes the boundary.',
        'The loop body also runs when i equals the stopping boundary.',
        'The condition is checked only after the body runs.',
        'A monitoring process samples values strictly below a limit. Explain which values are sampled and why the boundary is not sampled.'),
    'while_initialization': (
        'The first iteration uses the initialized value of i.',
        'The loop always starts with i equal to zero regardless of its initialization.',
        'Python automatically replaces the initial value with one.',
        'A process resumes counting from a saved position. Explain the recorded values and how the initial value determines where it resumes.'),
    'break_scope': (
        'break exits the current loop; statements after the loop still execute.',
        'break stops the entire program, including statements after the loop.',
        'break skips only the current iteration and the loop resumes.',
        'A search stops at a marker, then records a final status. Explain what is recorded and why the final status is still added.'),
}


def details(focus, example):
    if focus != 'break_continue_confusion':
        return RULES[focus]
    if '\n        continue\n' in example.code:
        return ('continue skips the remaining statements of the current iteration and proceeds to the next.',
                'continue exits the entire loop immediately.',
                'continue has no effect on the remaining statements of the current iteration.',
                'A filter skips an unwanted record. Explain which records remain and why processing continues after the unwanted record.')
    return ('break exits the loop immediately, so no later iteration runs.',
            'break only skips the current iteration and processing resumes.',
            'break has no effect on the remaining iterations.',
            'A search stops when a marker is found. Explain which records remain and why later records are not processed.')


def build_diverse_loop_exercise(*, objective, difficulty, focus, family, example, n, attempts, claim_true):
    correct, wrong1, wrong2, scenario = details(focus, example)
    common = dict(objective_id=objective, difficulty=difficulty)
    answer = str(example.output)
    explanation = f'Output: {answer}\n\n{example.reason}'
    if family in ('concept_check', 'error_identification'):
        if family == 'concept_check':
            question = PREFIXES[family]
            distractors = [wrong1, wrong2]
        else:
            question = f'{PREFIXES[family]} "{wrong1}" Which option corrects the claim?'
            distractors = [wrong2, 'The student’s claim is correct.']
        options = [correct, *distractors]
        rotation = attempts % 3
        # Attribute only distractors that actually assert the targeted error.
        mapping = {distractors[0]: focus} if family == 'concept_check' else {distractors[1]: focus}
        return Exercise(**common, exercise_type='mcq', question=question,
            code_snippet=example.code, options=options[rotation:] + options[:rotation],
            expected_answer=correct, explanation=f'{correct} {example.reason}', misconceptions=mapping)
    if family == 'focused_output':
        # Inspect a specific state rather than repeat the full-output question.
        prefix = example.code.rsplit('\n', 1)[0]
        reason = example.reason
        if focus == 'for_indentation':
            code = prefix.rsplit('\n', 1)[0] + '\nprint(total)'
            output = example.output - 3
            hint = 'The fee addition has been removed. Give the total before the fee.'
            reason = 'Only the indented item additions run in this version. No fee is added.'
        elif focus == 'for_accumulator':
            code = prefix + '\nprint(total - value)'
            output = example.output - (n + 7)
            hint = 'The last value is subtracted from the final total. Give the sum before the final iteration.'
        elif focus == 'while_infinite':
            code = prefix + '\nprint(i)'
            output = n + 6
            hint = 'Give the value of i immediately after the loop finishes.'
        elif focus == 'while_condition':
            code = prefix + f'\nprint(i < {n + 6})'
            output = False
            hint = 'Give the printed Python boolean (True or False) when the condition is checked again after the loop.'
        elif focus in ('for_iteration', 'while_initialization'):
            code = prefix + '\nprint(result[0])'
            output = example.output[0]
            hint = 'Give the first recorded value. Index [0] selects the first element.'
        elif focus == 'break_scope':
            code = prefix + '\nprint(result[-1])'
            output = example.output[-1]
            hint = 'Give the last recorded value. Index [-1] selects the last element.'
        else:
            code = prefix + '\nprint(len(result))'
            output = len(example.output)
            hint = 'Give the number of recorded elements. len() counts the elements in a list.'
        return Exercise(**common, exercise_type='code_output', question=f'{PREFIXES[family]} {hint}',
            code_snippet=code, expected_answer=str(output), explanation=f'Output: {output}. {reason}')
    if family == 'claim_check':
        prefix, final = example.code.rsplit('\n', 1)
        variable = final[len('print('):-1]
        actual = example.output
        wrong_prediction = example.wrong[0][0]
        if focus == 'while_infinite':
            variable, actual, wrong_prediction = 'i', n + 6, n + 4
        elif focus == 'break_scope':
            # Test whether the statement after the loop executed, not a string
            # such as 'No output' compared to a list.
            variable, actual, wrong_prediction = 'result[-1]', example.output[-1], example.output[0]
        prediction = actual if claim_true else wrong_prediction
        code = prefix + f'\nprint({variable} == {prediction!r})'
        output = str(actual == prediction)
        return Exercise(**common, exercise_type='code_output',
            question=f'{PREFIXES[family]} Give the printed Python boolean (True or False). The operator == tests equality.',
            code_snippet=code, expected_answer=output,
            explanation=f'Output: {output}. The actual value being compared is {actual}. {example.reason}',
            misconceptions={'True': focus} if not claim_true and focus not in ('while_infinite', 'break_scope') else {})
    if family == 'debug_reasoning':
        question = f'{PREFIXES[family]} "{wrong1}" State the actual output and correct the claim using the program.'
        reference = f'{explanation}\n\n{correct}'
    elif family == 'practical_application':
        question = f'{PREFIXES[family]} {scenario} Use the program below and give the output.'
        reference = f'{explanation}\n\n{correct}'
    else:
        raise ValueError(f'Unsupported loop exercise family: {family}')
    return Exercise(**common, exercise_type='open_question', question=question,
        code_snippet=example.code, expected_answer=reference, explanation=reference)
