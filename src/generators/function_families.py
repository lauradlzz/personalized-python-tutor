"""Controlled reasoning families for the four Functions objectives.

Question prefixes identify the family in existing persisted histories.
All reference results come from trusted templates, never learner code.
"""
from collections import Counter
from dataclasses import dataclass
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


def infer_function_family(question, difficulty):
    for family, prefix in PREFIXES.items():
        if question.startswith(prefix):
            return family
    return 'code_reasoning' if difficulty == 3 else 'output_prediction'


def choose_function_family(profile):
    level = profile.current_difficulty
    counts = Counter(infer_function_family(e.question, e.difficulty)
                     for e in get_history(profile) if e.difficulty == level)
    return min(FAMILIES[level], key=lambda f: counts[f])


RULES = {
    'function_call': (
        'The function body executes once per explicit call.',
        'Defining the function executes its body once automatically.',
        'Explicit calls never execute the function body.'),
    'function_parentheses': (
        'A bare function name refers to the function object; parentheses call it.',
        'Writing a bare function name calls the function.',
        'Assigning a function to another name executes its body immediately.'),
    'function_indentation': (
        'Indented statements form the function body; the unindented append runs before the call.',
        'The unindented append runs as part of every function call.',
        'The unindented append never executes.'),
    'parameter_argument': (
        'value is a parameter; the evaluated expression supplied in the call is an argument.',
        'value is the argument and the expression in the call is the parameter.',
        'The argument expression is ignored when the function is called.'),
    'argument_order': (
        'Positional arguments bind to parameters in their written order.',
        'The first argument binds to the second parameter.',
        'The second positional argument is not bound to any parameter.'),
    'argument_count': (
        'This function requires exactly two arguments; an incorrect count raises TypeError.',
        'Python automatically supplies or discards arguments to match the required count.',
        'Every function accepts any number of positional arguments.'),
    'print_return_confusion': (
        'Printing displays a value; returning supplies a value to the caller.',
        'A printed value automatically becomes the return value of the function.',
        'A return value is always displayed without any print call.'),
    'return_execution': (
        'An executed return ends the current function call immediately.',
        'The function continues executing statements after return.',
        'Only the last return in the function is used, regardless of earlier returns.'),
    'implicit_none': (
        'Without an explicit return value the function returns None.',
        'The last assigned local variable is automatically returned.',
        'A function without return always returns zero.'),
    'local_global': (
        'An ordinary local assignment does not change the separate global variable of the same name.',
        'Assigning a local variable automatically overwrites the global variable of the same name.',
        'A local assignment is ignored if a global variable has the same name.'),
    'local_access': (
        'A function-local name is not exported by a call; a global name with the same spelling is a separate variable.',
        'Calling a function makes its local names available globally.',
        'Returning a value automatically exports the name used inside the function.'),
}


def details(focus, example):
    if focus != 'global_modification':
        return RULES[focus]
    if '\n    global x\n' in example.code:
        return ('The global declaration makes the assignment modify the global x.',
                'Even with global x, the assignment changes only a local variable.',
                'The global declaration prevents any assignment to x.')
    return ('Without global, assignment inside the function creates a local x.',
            'Assignment inside the function automatically changes the global x.',
            'A function cannot assign a name already present in global scope.')


@dataclass(frozen=True)
class StateTask:
    prefix: str
    expression: str
    actual: object
    mistaken: object
    prompt: str
    reason: str
    scenario: str
    earlier_lines: str = ''

    def code(self, prediction=None, *, check=False):
        expression = f'({self.expression}) == {prediction!r}' if check else self.expression
        return self.prefix + '\nprint(' + expression + ')'

    def output(self, value):
        return self.earlier_lines + str(value)


def state_task(focus, example, n):
    prefix = example.code.rsplit('\n', 1)[0]
    if focus == 'function_call':
        return StateTask(prefix, 'len(items)', 2, 3,
            'How many items have been added? len() counts list elements.',
            'Two explicit calls add two items; defining the function adds none.',
            'A logging function adds one entry per call. Determine how many entries are stored and explain why.')
    if focus == 'function_parentheses':
        return StateTask(prefix, 'len(items)', 1, 2,
            'How many items have been added? len() counts list elements.',
            'Only action() calls the function; action alone does not.',
            'A button callback is stored under a second name. Count its recorded actions and distinguish storing it from invoking it.')
    if focus == 'function_indentation':
        return StateTask(prefix, 'items[0]', n+1, n,
            'Give the first stored item. Index [0] selects the first element.',
            f'The unindented append of {n+1} runs before the calls; the function appends {n} later.',
            'A log records an initial marker and then events through a function. Identify the first marker and explain why it precedes the events.')
    if focus == 'parameter_argument':
        return StateTask(f'def capture(value):\n    return value\nnumber = {n}',
            'capture(number + 4)', n+4, n,
            'Give the value bound to the parameter value.',
            f'value is the parameter; the argument expression number + 4 is evaluated before the call and equals {n+4}.',
            'A data-processing function receives an adjusted reading. Determine the received value and identify the parameter and argument expression.')
    if focus == 'argument_order':
        return StateTask('def select_second(first, second):\n    return second',
            f'select_second({n}, {n+5})', n+5, n,
            'Give the value received by the second parameter.',
            f'The second positional argument is {n+5}, so that is the value returned.',
            'A helper selects the second of two readings. Identify the selected reading and explain positional binding.')
    if focus == 'argument_count':
        # Inspect the values prepared for a call without running an invalid call.
        values = [n] if n % 2 == 0 else [n, n+1, n+2]
        return StateTask(f'def add(first, second):\n    return first + second\narguments = {values!r}',
            'len(arguments)', len(values), 2,
            'Count the prepared arguments. len() counts list elements. The function itself is not called here.',
            f'There are {len(values)} prepared arguments, but add needs exactly two. Passing all of them would raise TypeError.',
            'A caller has prepared a list of values for a two-parameter function. Count the values and explain whether the caller must add or remove an argument before calling it.')
    if focus == 'print_return_confusion':
        return StateTask(prefix, 'result + 1', n+3, n+1,
            'Give both printed lines in order. The returned value is used in the final expression.',
            f'The function prints {n} but returns {n+2}. Adding one to the returned value gives {n+3}.',
            'A calculation displays an intermediate value but returns a different result. Give both displayed lines and identify which value is reused by the caller.',
            earlier_lines=f'{n}\n')
    if focus == 'return_execution':
        return StateTask(prefix + '\nresult = choose()', 'result + 1', n+1, n+3,
            'Give the printed result after adding one to the returned value.',
            f'The first return produces {n}; later statements never execute. Only the outer print runs.',
            'A function chooses a value and the caller adds one. Explain the output and why later statements in the function have no effect.')
    if focus == 'implicit_none':
        return StateTask(prefix, 'result is None', True, False,
            'Give the printed Python boolean. is None checks whether a value is None.',
            'The function reaches its end without return; the result is None, so the test is True.',
            'A caller checks whether a helper returned a value. Explain the printed boolean and how returning a non-None value would change the result.')
    if focus == 'local_global':
        return StateTask(prefix, 'read_local()', n+7, n,
            'Give the value returned by the function, not the global value.',
            f'The local x is {n+7}, while the global x remains {n}.',
            'A helper uses a temporary reading with the same name as a global setting. Determine the returned reading and explain why the global setting is unchanged.')
    if focus == 'local_access':
        return StateTask(f'local_value = {n+1}\ndef setup():\n    local_value = {n}\n    return local_value\nsaved = setup()',
            'local_value', n+1, n,
            'Give the value of the global local_value after the call.',
            f'The function returns {n} into saved, but its local name does not replace the global local_value, which remains {n+1}.',
            'A caller stores a returned reading while a separate global setting has the same name as the local variable. Explain the displayed setting and how the returned value can be accessed through saved.')
    if focus == 'global_modification':
        code = prefix.replace('\nupdate()', '\n    return x\ninside = update()')
        actual = n+8 if '\n    global x\n' in example.code else n
        mistaken = n if actual != n else n+8
        return StateTask(code, 'x', actual, mistaken,
            'Give the global x after the function returns.',
            f'The function returns {n+8} into inside. {example.reason} The global x is {actual}.',
            'A settings helper updates and returns a value. Determine the global setting after the call and explain whether the assignment actually changes it.')
    raise ValueError(f'Unsupported function focus: {focus}')


def build_diverse_function_exercise(*, objective, difficulty, focus, family, example, n, attempts, claim_true):
    common = dict(objective_id=objective, difficulty=difficulty)
    correct, wrong1, wrong2 = details(focus, example)
    label = 'Exception' if example.exception else 'Output'
    original_reference = f'{label}:\n{example.output}\n\n{example.reason}'
    if family in ('concept_check', 'error_identification'):
        if family == 'concept_check':
            question = PREFIXES[family]
            distractors = [wrong1, wrong2]
            mapping = {wrong1: focus, wrong2: focus}
        else:
            question = f'{PREFIXES[family]} "{wrong1}" Which option corrects the claim?'
            distractors = [wrong2, 'The student’s claim is correct.']
            mapping = {wrong2: focus, distractors[1]: focus}
        options = [correct, *distractors]
        rotation = attempts % 3
        return Exercise(**common, exercise_type='mcq', question=question,
            code_snippet=example.code, options=options[rotation:] + options[:rotation],
            expected_answer=correct, explanation=f'{correct} {example.reason}', misconceptions=mapping)
    if family == 'debug_reasoning':
        task = 'Identify the exception class' if example.exception else 'Give the actual output'
        reference = f'{original_reference}\n\n{correct}'
        return Exercise(**common, exercise_type='open_question',
            question=f'{PREFIXES[family]} "{wrong1}" {task} and correct the claim using the program.',
            code_snippet=example.code, expected_answer=reference, explanation=reference)
    # The focused and practical variants use a different program, not just new values.
    task = state_task(focus, example, n)
    if family == 'focused_output':
        answer = task.output(task.actual)
        return Exercise(**common, exercise_type='code_output',
            question=f'{PREFIXES[family]} {task.prompt}', code_snippet=task.code(),
            expected_answer=answer, explanation=f'Output:\n{answer}\n\n{task.reason}',
            misconceptions={task.output(task.mistaken): focus})
    if family == 'claim_check':
        prediction = task.actual if claim_true else task.mistaken
        answer = task.output(task.actual == prediction)
        hint = ('Give both printed lines in order; the final line is True or False.'
                if task.earlier_lines else 'Give the printed Python boolean (True or False).')
        return Exercise(**common, exercise_type='code_output',
            question=f'{PREFIXES[family]} {hint} The operator == tests equality.',
            code_snippet=task.code(prediction, check=True), expected_answer=answer,
            explanation=f'Output:\n{answer}\n\nThe compared value is {task.actual}. {task.reason}',
            misconceptions={task.output(True): focus} if not claim_true else {})
    if family == 'practical_application':
        answer = task.output(task.actual)
        reference = f'Output:\n{answer}\n\n{task.reason}'
        return Exercise(**common, exercise_type='open_question',
            question=f'{PREFIXES[family]} {task.scenario} Use the program below.',
            code_snippet=task.code(), expected_answer=reference, explanation=reference)
    raise ValueError(f'Unsupported function exercise family: {family}')
