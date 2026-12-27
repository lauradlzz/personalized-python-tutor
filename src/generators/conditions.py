"""Trusted deterministic conditionals exercises, with adaptive focus selection."""
from collections import Counter
from src.models.exercise import Exercise
from src.generators.planner import generate_plan, ExercisePlan
from src.generators.history import get_history, seen_programs, normalize_code
from src.guardrails.exercise_quality import exercise_quality_issue

CONDITION_FOCUSES = {
    'COND_01': ('comparison_equality','comparison_boundary'),
    'COND_02': ('if_indentation','if_else_exclusive'),
    'COND_03': ('elif_order','elif_fallback'),
    'COND_04': ('boolean_and_or','boolean_not'),
}
RULES = {
    'comparison_equality': ('== tests equality; != tests inequality.', '== assigns a new value.', '!= means equal.'),
    'comparison_boundary': ('<= includes the boundary; < excludes it.', '< includes equality.', '<= excludes equality.'),
    'if_indentation': ('Only the indented body is conditional; the dedented statement always runs.', 'All later statements are conditional.', 'The indented body always runs.'),
    'if_else_exclusive': ('Exactly one of if and else runs.', 'Both branches always run.', 'else runs only when if is true.'),
    'elif_order': ('Only the first true branch of an if/elif/else chain runs.', 'Every true branch runs.', 'The last true branch always wins.'),
    'elif_fallback': ('else runs when all preceding conditions in the chain are false.', 'else runs when any condition is true.', 'The first branch runs when all conditions are false.'),
    'boolean_and_or': ('and needs both operands true; or needs at least one true.', 'and needs only one true operand.', 'or needs both operands true.'),
    'boolean_not': ('not reverses the truth value of its operand.', 'not leaves the truth value unchanged.', 'not always evaluates to True.'),
}
FAMILIES = {1: ('output_prediction','concept_check','error_identification'),2: ('output_prediction','focused_output','claim_check'),3: ('multi_step_trace','compare_executions','final_state')}
PREFIX = {f:f.replace('_',' ').capitalize()+':' for fs in FAMILIES.values() for f in fs}

def base(focus,n,variant):
    """Return a complete assignment to result and its exact expected value."""
    a=n; b=n+(0 if variant%2==0 else 1); first=n+10; second=n+20; third=n+30
    if focus=='comparison_equality':
        op='==' if variant%3!=1 else '!='
        truth=(a==b) if op=='==' else (a!=b)
        code=f'a = {a}\nb = {b}\nif a {op} b:\n    result = {first}\nelse:\n    result = {second}'
        return code, first if truth else second, second if truth else first
    if focus=='comparison_boundary':
        op='<=' if variant%2==0 else '<'; threshold=a
        truth=a<=threshold if op=='<=' else a<threshold
        code=f'value = {a}\nif value {op} {threshold}:\n    result = {first}\nelse:\n    result = {second}'
        return code, first if truth else second, second if truth else first
    if focus=='if_indentation':
        threshold=n+(1 if variant%2==0 else 0); truth=a<threshold
        code=f'value = {a}\nresult = {a}\nif value < {threshold}:\n    result += 5\nresult += 2'
        return code, a+(5 if truth else 0)+2, a+(5 if truth else 0)
    if focus=='if_else_exclusive':
        truth=a==b
        code=f'result = {a}\nif {a} == {b}:\n    result += 4\nelse:\n    result *= 2'
        return code,a+4 if truth else a*2,(a+4)*2
    if focus=='elif_order':
        # Both conditions overlap for variants 0 and 1; order controls the answer.
        t1=n-1 if variant%2==0 else n-2; t2=n-2 if variant%2==0 else n-1
        code=f'value = {a}\nif value > {t1}:\n    result = {first}\nelif value > {t2}:\n    result = {second}\nelse:\n    result = {third}'
        return code, first, second
    if focus=='elif_fallback':
        # Rotate all three paths; only one comparison can succeed.
        x=n+variant%3
        code=f'value = {x}\nif value == {n}:\n    result = {first}\nelif value == {n+1}:\n    result = {second}\nelse:\n    result = {third}'
        values=[first,second,third]; return code,values[variant%3],values[(variant+1)%3]
    if focus=='boolean_and_or':
        left=bool(variant%4 & 1); right=bool(variant%4 & 2); op='and' if (variant//4)%2==0 else 'or'; truth=(left and right) if op=='and' else (left or right)
        code=f'a = {n}\nb = {n+1}\nif (a {"<" if left else ">"} b) {op} (b {">" if right else "<"} a):\n    result = {first}\nelse:\n    result = {second}'
        return code,first if truth else second,second if truth else first
    if focus=='boolean_not':
        truth=a!=b
        code=f'a = {a}\nb = {b}\nif not (a == b):\n    result = {first}\nelse:\n    result = {second}'
        return code,first if truth else second,second if truth else first
    raise ValueError(f'Unsupported conditional focus: {focus}')


def reference(focus,n,level,family,variant):
    code,value,wrong=base(focus,n,variant); correct,wrong_rule,other_rule=RULES[focus]
    question=PREFIX[family]+' What is the exact output?'; answer=str(value); explanation=correct+f' The result is {value}.'; options=[]; mistakes={str(wrong):focus} if wrong!=value else {}
    if family in ('concept_check','error_identification'):
        question=(PREFIX[family]+' Which statement is correct?' if family=='concept_check' else PREFIX[family]+f' A student claims "{wrong_rule}" Which statement corrects this?')
        answer=correct; options=[correct,wrong_rule,other_rule]; mistakes={wrong_rule:focus,other_rule:focus}; code+='\nprint(result)'
    elif level==1:
        code+='\nprint(result)'; distractors=[str(wrong),str(value+1)]
        if len(set([answer,*distractors]))<3: distractors=[str(value+1),str(value+2)]
        options=[answer,*distractors]; mistakes={key:v for key,v in mistakes.items() if key in options}
    elif family=='focused_output':
        code+='\nprint(result - 2)'; answer=str(value-2); mistakes={str(wrong-2):focus} if wrong!=value else {}; explanation+=f' Subtracting two gives {answer}.'
    elif family=='claim_check':
        prediction=value if variant%2==0 else wrong
        code+=f'\nprint(result == {prediction})'; answer=str(value==prediction); mistakes={}; explanation+=f' Comparing with {prediction} gives {answer}.'
    elif family=='multi_step_trace':
        code+=f'\nprint(result)\nif result > {n+15}:\n    result -= 3\nelse:\n    result += 3\nprint(result)'; final=value-3 if value>n+15 else value+3; answer=f'{value}\n{final}'; mistakes={}; explanation+=f' The second conditional changes it to {final}.'
    elif family=='compare_executions':
        other,second,_=base(focus,n+1,variant+1)
        code+='\nprint(result)\n\n'+other+'\nprint(result)'; answer=f'{value}\n{second}'; mistakes={}; explanation+=f' The second execution gives {second}.'
    elif family=='final_state':
        code+=f'\nif result >= {n+10}:\n    result += 2\nif result > {n+15}:\n    result += 5\nprint(result)'; final=value+(2 if value>=n+10 else 0); final+=5 if final>n+15 else 0; answer=str(final); mistakes={}; explanation+=f' The two independent if statements leave result at {final}.'
    else:
        code+='\nprint(result)'
    if '\n' in answer: question+=' Enter each printed line separately.'
    if options:
        shift=variant%3; options=options[shift:]+options[:shift]
    return question,code,answer,options,explanation,mistakes


def build_condition_exercise(profile, plan, lesson_text='', previous_question='', previous_code='', *, family_override=None):
    objective=profile.current_objective; level=profile.current_difficulty
    if objective not in CONDITION_FOCUSES or plan.focus not in CONDITION_FOCUSES[objective]: raise ValueError('Invalid conditional objective or focus.')
    history=get_history(profile); counts=Counter(f for e in history if e.difficulty==level for f in FAMILIES[level] if e.question.startswith(PREFIX[f])); families=[family_override] if family_override else sorted(FAMILIES[level],key=lambda f:counts[f]); forbidden=seen_programs(profile)
    for family in families:
        for offset in range(90):
            v=plan.variant+len(history)+offset; n=10+v%90
            question,code,answer,options,explanation,mistakes=reference(plan.focus,n,level,family,v)
            if normalize_code(code) in forbidden or normalize_code(code)==normalize_code(previous_code): continue
            e=Exercise(objective_id=objective,difficulty=level,exercise_type='mcq' if level==1 else 'code_output',question=question,code_snippet=code,expected_answer=answer,options=options,explanation=explanation,misconceptions=mistakes)
            if exercise_quality_issue(e,lesson_text,previous_question,previous_code) is None: return e,family
    raise RuntimeError('No fresh conditional exercise could be generated.')


def generate_hybrid_condition_exercise(profile, lesson_text='', previous_question='', previous_code=''):
    plan,meta=generate_plan(profile)
    e,family=build_condition_exercise(profile,plan,lesson_text,previous_question,previous_code)
    return e,{**meta,'generation_method':'hybrid','focus':plan.focus,'variant':plan.variant,'exercise_family':family,'answer_computed_by':'python','quality_check':'passed'}
