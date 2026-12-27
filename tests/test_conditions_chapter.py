"""Chapter 3 regression tests. No real LLM calls or user-data writes."""
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from src.generators.conditions import CONDITION_FOCUSES, FAMILIES, reference
from src.generators.registry import generate_registered_exercise
from src.generators.history import record_delivery
from src.models.learner import LearnerProfile, MasteryRecord
from src.skills.lesson_catalog import LESSONS
from src.tools.data_loader import load_learning_objectives,load_diagnostic_questions
from src.tools.answer_validator import assess_deterministic_answer
from src.skills.diagnostic import run_diagnostic
from src.skills.adaptation import select_next_objective


def execute(code):
    out=StringIO()
    with redirect_stdout(out):
        exec(compile(code,'<trusted conditional test>','exec'),{})
    return out.getvalue().rstrip('\n')


def main():
    objectives=load_learning_objectives(); questions=load_diagnostic_questions(); new=[o for o in objectives if o.id in CONDITION_FOCUSES]; qs=[q for q in questions if q.objective_id in CONDITION_FOCUSES]
    assert len(new)==4 and len(qs)==8
    assert len(objectives)==12 and len(questions)==24
    for obj in new:
        assert set(obj.common_mistakes)==set(CONDITION_FOCUSES[obj.id])==set(LESSONS[obj.id].focuses)
        for card in LESSONS[obj.id].focuses.values():
            assert execute(card.code)==card.output
    for q in qs:
        if q.code_snippet: assert execute(q.code_snippet)==q.expected_answer
        assert assess_deterministic_answer(q,q.expected_answer).is_correct
    print('CHAPTER DATA, LESSON EXAMPLES AND DIAGNOSTIC: 4 OBJECTIVES / 8 QUESTIONS PASS')
    count=0
    for focuses in CONDITION_FOCUSES.values():
        for focus in focuses:
            for level,families in FAMILIES.items():
                for family in families:
                    for v in range(90):
                        question,code,answer,options,_,mistakes=reference(focus,10+v,level,family,v)
                        actual=execute(code)
                        if family not in ('concept_check','error_identification'): assert actual==answer,(focus,level,family,v,actual,answer)
                        if level==1: assert len(set(options))==3 and answer in options and answer not in mistakes
                        else: assert not options
                        count+=1
    print(f'TRUSTED CONDITIONAL TEMPLATE CASES: {count}/{count} PASS')
    count=0
    with patch('src.generators.planner.generate_structured_response') as llm:
        for objective,focuses in CONDITION_FOCUSES.items():
            for focus in focuses:
                for level,families in FAMILIES.items():
                    p=LearnerProfile(name='Chapter test',current_objective=objective,current_difficulty=level,diagnostic_completed=True)
                    p.mastery[objective]=MasteryRecord(score=.4,misconceptions={focus:2})
                    seen=[]
                    prev=None
                    for _ in range(6):
                        e,m=generate_registered_exercise(p,previous_question=prev.question if prev else '',previous_code=prev.code_snippet if prev else '')
                        assert e.exercise_type==('mcq' if level==1 else 'code_output')
                        assert m['focus']==focus and m['exercise_family'] in families
                        assert assess_deterministic_answer(e,e.expected_answer).score==1.0
                        seen.append(m['exercise_family']); record_delivery(p,e,focus); prev=e; count+=1
                    assert all(seen.count(f)==2 for f in families)
        llm.assert_not_called()
    print(f'ADAPTIVE ROUTING AND FAMILY ROTATION: {count}/{count} PASS')
    all_answers={q.exercise_id:q.expected_answer for q in questions}
    p,_=run_diagnostic(LearnerProfile(name='New learner'),all_answers)
    assert p.current_objective is None
    wrong=all_answers.copy(); q=qs[0]; wrong[q.exercise_id]=next(x for x in q.options if x!=q.expected_answer)
    p,_=run_diagnostic(LearnerProfile(name='New learner 2'),wrong)
    assert p.current_objective=='COND_01'
    old=LearnerProfile(name='Old learner',diagnostic_completed=True)
    old.mastery={o.id:MasteryRecord(score=1,diagnostic_score=1,progression_version=2,diagnostic_attempts=2,diagnostic_correct_answers=2) for o in objectives if o.id not in CONDITION_FOCUSES}
    assert select_next_objective(old)=='COND_01'
    print('DIAGNOSTIC EXEMPTION AND LEGACY CURRICULUM ORDER: PASS')
    from src.services.session_service import SessionService
    from src.memory.repository import SessionRepository
    with TemporaryDirectory() as tmp:
        repo=SessionRepository(Path(tmp)/'migration.db'); service=SessionService(repo)
        original=old.model_copy(deep=True)
        repo.save_session(dict(profile=old,status='completed',trace=[]))
        state=service.get_session(old.student_id)
        assert state['status']=='ready_to_learn' and state['profile'].current_objective=='COND_01'
        assert state['profile'].mastery==original.mastery and state['profile'].diagnostic_completed
        assert service.get_session(old.student_id)==state
    print('COMPLETED SESSION MIGRATION AND SQLITE: PASS')
    from src.models.exercise import Exercise
    with TemporaryDirectory() as tmp:
        repo=SessionRepository(Path(tmp)/'replacement.db'); service=SessionService(repo)
        profile=LearnerProfile(name='Legacy open',current_objective='LOOPS_03',current_difficulty=3,diagnostic_completed=True)
        profile.mastery['LOOPS_03']=MasteryRecord(score=.8,attempts=8,correct_answers=6,misconceptions={'while_infinite':2})
        legacy=Exercise(objective_id='LOOPS_03',difficulty=3,exercise_type='open_question',question='Explain why the loop stops.',expected_answer='The condition becomes false.',explanation='The condition becomes false.')
        repo.save_session(dict(profile=profile,status='awaiting_answer',exercise=legacy,trace=[]))
        before=profile.mastery['LOOPS_03'].model_copy(deep=True)
        with patch('src.generators.planner.generate_structured_response') as planner, patch('src.guardrails.recovery.assess_practice_answer') as grader:
            state=service.replace_open_exercise(profile.student_id,legacy.exercise_id)
            planner.assert_not_called(); grader.assert_not_called()
        after=state['profile'].mastery['LOOPS_03']
        assert before.model_dump(exclude={'exercise_history'})==after.model_dump(exclude={'exercise_history'})
        assert state['exercise'].exercise_type=='code_output' and state['exercise'].difficulty==3
        assert state['exercise'].exercise_id!=legacy.exercise_id and state['assessment'] is None
        assert service.get_session(profile.student_id)['exercise']==state['exercise']
    print('LEGACY OPEN QUESTION REPLACEMENT AND SQLITE: PASS')

if __name__=='__main__': main()
