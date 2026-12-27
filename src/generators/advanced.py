"""Deterministic advanced exercises. All source is authored templates, never user/LLM code."""
from collections import Counter
from src.models.exercise import Exercise
from src.generators.history import get_history, seen_programs, seen_ranges, normalize_code
from src.guardrails.exercise_quality import exercise_quality_issue, extract_range_signatures
from src.generators.loops import make_example, LOOP_FOCUSES
from src.generators.functions import make_function_example, FUNCTION_FOCUSES

FAMILIES = ('multi_step_trace', 'compare_executions', 'final_state')
PREFIX = {'multi_step_trace': 'Advanced trace:', 'compare_executions': 'Compare executions:', 'final_state': 'Final state:'}

def _reference(focus, n, mode):
    """Return trusted code, exact output, explanatory rule, known wrong outputs."""
    if focus.startswith('range_'):
        if focus == 'range_start':
            expr = f'range({n})'; vals = list(range(n)); wrong = list(range(1,n))
            rule = 'With one argument, range starts at zero and excludes stop.'
        elif focus == 'range_upper_bound':
            expr = f'range({n}, {n+8}, 2)'; vals = list(range(n,n+8,2)); wrong = vals+[n+8]
            rule = 'The stop value is excluded, even when it is reached by the step.'
        else:
            expr = f'range({n+9}, {n}, -3)'; vals = list(range(n+9,n,-3)); wrong = list(range(n+9,n,-1))
            rule = 'A negative step decreases the values by its absolute magnitude.'
        if mode == 0:
            return f'values = list({expr})\nprint(values[0])\nprint(len(values))', f'{vals[0]}\n{len(vals)}', rule+' Index 0 is first; len counts the values.', [f'{wrong[0]}\n{len(wrong)}']
        if mode == 1:
            return f'values = list({expr})\nprint(values[0])\nprint(values[-1])', f'{vals[0]}\n{vals[-1]}', rule+' Index 0 is first; -1 is last.', [f'{wrong[0]}\n{wrong[-1]}']
        return f'values = list({expr})\nprint(values[1] - values[0])\nprint(values[-1])', f'{vals[1]-vals[0]}\n{vals[-1]}', rule+' Subtract the first value from the second and then read the last value.', [f'{wrong[1]-wrong[0]}\n{wrong[-1]}']
    if focus in ('argument_count','local_access'):
        # Valid and invalid examples alternate; exception names are exact answers.
        if focus == 'argument_count':
            code = f'def add(a, b):\n    return a + b\na = {n}\nb = {n+2}\n'
            if mode == 0: return code+'print(add(a, b))', str(2*n+2), 'The two arguments supply the two parameters in order.', ['TypeError']
            if mode == 1: return code+'print(add(a, b, 1))', 'TypeError', 'Three arguments are supplied to a two-parameter function.', [str(2*n+3)]
            return code+'print(add(a))', 'TypeError', 'The second required argument is missing.', [str(n)]
        code=f'def setup():\n    local_value = {n}\n    return local_value\nresult = setup()\n'
        if mode == 0: return code+'print(result + 2)', str(n+2), 'The returned value is accessible through result, not through the local name.', ['NameError',str(n)]
        if mode == 1: return code+'print(local_value)', 'NameError', 'local_value is not defined in the outer scope.', [str(n)]
        return f'local_value = {n+4}\n'+code+'print(result)\nprint(local_value)', f'{n}\n{n+4}', 'The returned local value and the outer variable are separate.', [f'{n}\n{n}']
    # Authored programs compute their exact answers using the existing trusted
    # builders. Extend them with a second execution or an additional observation.
    is_loop = any(focus in fs for fs in LOOP_FOCUSES.values())
    maker = make_example if is_loop else make_function_example
    a = maker(focus, n, 3)
    b = maker(focus, n+1, 3)
    # All exception-producing focuses were handled above.
    assert not getattr(a,'exception',False) and not getattr(b,'exception',False)
    out = str(a.output); other = str(b.output)
    if mode == 0:
        # Two complete executions; no input from a previous block is needed.
        return a.code+'\n\n'+b.code, out+'\n'+other, a.reason+' '+b.reason+' Read the output of each execution in order.', [out+'\n'+str(w) for w,_ in b.wrong]
    if mode == 1:
        return b.code+'\n\n'+a.code, other+'\n'+out, b.reason+' '+a.reason+' Read the output of each execution in order.', [other+'\n'+str(w) for w,_ in a.wrong]
    # A second, targeted observation of state makes the task different from
    # the usual single-output prediction. Existing templates use fixed names.
    if is_loop:
        if focus in ('for_indentation','for_accumulator'):
            extra, value = 'print(total - value)', a.output-(n+7)
        elif focus.startswith('while_'):
            extra, value = 'print(i)', n+6
        elif focus == 'for_iteration':
            extra, value = 'print(result[0] + result[-1])', a.output[0]+a.output[-1]
        else:
            extra, value = 'print(len(result))', len(a.output)
        return a.code+'\n'+extra, out+'\n'+str(value), a.reason+' Then inspect the final state.', []
    from src.generators.function_families import state_task
    task = state_task(focus,a,n)
    # StateTask is a separately authored program with a known expression.
    # Add a second print of a comparison rather than repeating the first.
    code=task.code()+'\nprint(('+task.expression+') == '+repr(task.mistaken)+')'
    answer=task.output(task.actual)+'\n'+str(task.actual==task.mistaken)
    return code, answer, task.reason+' The final comparison tests equality.', []


def build_advanced_exercise(profile, plan, lesson_text='', previous_question='', previous_code=''):
    history = get_history(profile)
    counts = Counter(f for e in history if e.difficulty == 3 for f,p in PREFIX.items() if e.question.startswith(p))
    families = sorted(FAMILIES,key=lambda f:counts[f])
    forbidden = seen_programs(profile)
    ranges = seen_ranges(profile)
    # Finite, bounded values; try all families if one is exhausted.
    for family in families:
        mode = FAMILIES.index(family)
        for offset in range(80):
            n = 22+(plan.variant+len(history)+offset)%80
            code, answer, rule, wrong = _reference(plan.focus,n,mode)
            if normalize_code(code) in forbidden or normalize_code(code)==normalize_code(previous_code): continue
            if profile.current_objective=='LOOPS_01' and extract_range_signatures(code)&ranges: continue
            question = PREFIX[family]+' Write the exact output, one printed line per line.'
            if profile.current_objective == 'LOOPS_01':
                question += ' Index 0 is first, index 1 is second, index -1 is last, and len() counts elements.'
            if plan.focus in ('argument_count','local_access'):
                question += ' If an exception occurs, give only its class (for example NameError).'
            exercise=Exercise(objective_id=profile.current_objective,difficulty=3,exercise_type='code_output',question=question,code_snippet=code,expected_answer=answer,explanation=rule,misconceptions={w:plan.focus for w in wrong if w!=answer})
            if exercise_quality_issue(exercise,lesson_text,previous_question,previous_code) is None:
                return exercise, family
    raise RuntimeError('No fresh advanced exercise could be generated.')
