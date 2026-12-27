"""Validate advanced production routing, trusted code, history and formatting."""
from contextlib import redirect_stdout
from io import StringIO
from types import SimpleNamespace
from unittest.mock import patch
from src.models.learner import LearnerProfile, MasteryRecord
from src.generators.advanced import _reference, PREFIX, FAMILIES
from src.generators.loops import LOOP_FOCUSES
from src.generators.functions import FUNCTION_FOCUSES
from src.generators.history import record_delivery
from src.generators.registry import generate_registered_exercise
from src.skills.range_generator import RANGE_FOCUS_IDS
from src.tools.answer_validator import assess_deterministic_answer

FOCUSES = {'LOOPS_01': RANGE_FOCUS_IDS, **LOOP_FOCUSES, **FUNCTION_FOCUSES}

def actual_output(code):
    out = StringIO()
    try:
        with redirect_stdout(out):
            # Test only source authored in trusted templates, never learner/model code.
            exec(compile(code, '<trusted test template>', 'exec'), {})
    except (TypeError, NameError) as error:
        assert not out.getvalue()
        return type(error).__name__
    return out.getvalue().rstrip('\n')

def main():
    total=0
    for objective, focuses in FOCUSES.items():
        for focus in focuses:
            for n in range(22,102):
                for mode in range(3):
                    code, answer, _, _ = _reference(focus,n,mode)
                    assert actual_output(code)==answer,(focus,n,mode,code,answer,actual_output(code))
                    total+=1
    print(f'TRUSTED ADVANCED TEMPLATE OUTPUTS: {total}/{total} PASS')
    count=0
    for objective, focuses in FOCUSES.items():
        for focus in focuses:
            p=LearnerProfile(name='Test',current_objective=objective,current_difficulty=3,diagnostic_completed=True)
            p.mastery[objective]=MasteryRecord(score=.5,misconceptions={focus:3})
            previous=None
            families=[]
            for _ in range(6):
                e,m=generate_registered_exercise(p,previous_code=previous.code_snippet if previous else '',previous_question=previous.question if previous else '')
                assert e.exercise_type=='code_output' and e.difficulty==3
                assert m['focus']==focus and not m['llm_called']
                assert actual_output(e.code_snippet)==e.expected_answer
                assert assess_deterministic_answer(e,e.expected_answer).score==1
                assert assess_deterministic_answer(e,'definitely not the output').score==0
                families.append(m['exercise_family'])
                record_delivery(p,e,focus)
                previous=e
                count+=1
            assert all(families.count(f)==2 for f in FAMILIES),(focus,families)
    print(f'PRODUCTION ADVANCED ROUTING AND FAMILY ROTATION: {count}/{count} PASS')
    from src.models.exercise import Exercise
    e=Exercise(objective_id='LOOPS_01', difficulty=3,exercise_type='code_output',question='Output?',code_snippet='print([1, 2]); print(3)',expected_answer='[1, 2]\n3',explanation='Two lines.')
    assert assess_deterministic_answer(e,'[1,2]\r\n 3').score==1
    assert assess_deterministic_answer(e,'3\n[1,2]').score==0
    assert assess_deterministic_answer(e,'[1,2,3]').score==0
    print('MULTILINE OUTPUT NORMALIZATION: PASS')

if __name__=='__main__': main()
