"""Production-path regression tests, no Ollama or real learner data required.
Optional --live runs a seven-case smoke test with the configured assessment model.
"""
import argparse
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from types import SimpleNamespace
from contextlib import ExitStack

from src.models.learner import LearnerProfile, MasteryRecord, PracticeLevelRecord
from src.models.objective import LearningObjective
from src.models.assessment import AssessmentResult
from src.models.exercise import Exercise
from src.skills import adaptation, rubric_assessment as rubric
from src.skills.reasoning_verifier import AuditVerdict
from src.llm import ollama_client as client
from src.generators.confirmation import generate_confirmation
from src.generators.history import record_delivery
from src.generators.loops import LOOP_FOCUSES
from src.generators.functions import FUNCTION_FOCUSES
from src.skills.range_generator import RANGE_FOCUS_IDS
from src.tools.answer_validator import assess_deterministic_answer
from src.agent import nodes
from src.memory.repository import SessionRepository
from tests.test_rubric_assessment import make_case, CASES

FOCUSES = {'LOOPS_01': RANGE_FOCUS_IDS, **LOOP_FOCUSES, **FUNCTION_FOCUSES}
OBJECTIVES = {key: LearningObjective(id=key, chapter=key.split('_')[0], title=key,
    description='Test objective', common_mistakes={focus: focus for focus in values})
    for key, values in FOCUSES.items()}


def profile(objective='LOOPS_03'):
    return LearnerProfile(name='Test only', current_objective=objective, current_difficulty=3,
        diagnostic_completed=True, mastery={objective: MasteryRecord(score=.8, attempts=8,
            correct_answers=7, consecutive_correct=2, progression_version=2, diagnostic_score=.5,
            practice_by_level={1: PracticeLevelRecord(validated=True), 2: PracticeLevelRecord(validated=True),
                3: PracticeLevelRecord(attempts=2, correct_answers=2, consecutive_correct=2)},
            active_misconceptions={})})


def select(reasoning='correct', precision='accurate'):
    return rubric.ReasoningSelection(reasoning=reasoning, precision=precision,
        reasoning_id=1 if reasoning != 'incorrect' else 0,
        precision_id=1 if precision == 'minor_error' else 0)


def main():
    # Verify the client selects the explicit assessment model, without altering planning.
    with patch.object(client, 'generate_structured_response') as invoke:
        client.generate_assessment_structured_response('test', AuditVerdict)
        assert invoke.call_args.kwargs['model'] == client.LLM_ASSESSMENT_MODEL
    with patch.object(client, 'ChatOllama', side_effect=lambda **kw: SimpleNamespace(**kw)) as factory:
        client.get_llm.cache_clear()
        assert client.get_llm().model == client.LLM_MODEL
        assert client.get_llm('test-grader').model == 'test-grader'
        assert client.get_llm('test-grader') is client.get_llm('test-grader')
        assert factory.call_count == 2
        client.get_llm.cache_clear()
    print('TEST 1 - MODEL ROUTING AND CACHE: PASS')
    p = profile(); ex = make_case(); answer = CASES[1][1]
    with ExitStack() as stack:
        stack.enter_context(patch.object(rubric, 'get_objective_by_id', side_effect=OBJECTIVES.__getitem__))
        stack.enter_context(patch.object(adaptation, 'get_objective_by_id', side_effect=OBJECTIVES.__getitem__))
        stack.enter_context(patch.object(adaptation, 'load_learning_objectives', return_value=list(OBJECTIVES.values())))
        with patch.object(client, 'generate_assessment_structured_response', side_effect=[select(), AuditVerdict(verdict='supported')]) as llm:
            good = rubric.assess_practice_answer(p, ex, answer)
            assert good.score == 1 and good.verification_status == 'agreed' and good.is_correct
            assert good.assessment_model == client.LLM_ASSESSMENT_MODEL
            assert llm.call_count == 2 and llm.call_args_list[1].args[1] is AuditVerdict
        with patch.object(client, 'generate_assessment_structured_response', side_effect=[select(), AuditVerdict(verdict='contradicted')]):
            disputed = rubric.assess_practice_answer(p, ex, CASES[5][1])
            assert disputed.score == .4 and disputed.baseline_score == 1 and disputed.needs_confirmation
            assert not disputed.is_correct and not disputed.misconceptions
        for second in [AuditVerdict(verdict='uncertain'), ConnectionError('test offline')]:
            with patch.object(client, 'generate_assessment_structured_response', side_effect=[select(), second]):
                result = rubric.assess_practice_answer(p, ex, answer)
                assert result.verification_status == 'uncertain' and not result.is_correct
        with patch.object(client, 'generate_assessment_structured_response', side_effect=[select('incorrect')]) as llm:
            low = rubric.assess_practice_answer(p, ex, CASES[5][1]); assert low.score == .4 and llm.call_count == 1
        with patch.object(client, 'generate_assessment_structured_response') as llm:
            assert rubric.assess_practice_answer(p, ex, '[27,29,31]').score == .4
            llm.assert_not_called()
        print('TEST 2 - AUDIT AGREEMENT, DISAGREEMENT, FAILURE AND SELECTIVE CALLS: PASS')
        with patch.object(client, 'generate_assessment_structured_response', side_effect=[select(precision='minor_error'), AuditVerdict(verdict='supported_with_minor_error')]):
            minor = rubric.assess_practice_answer(p, ex, CASES[3][1])
            assert minor.score == .9 and minor.minor_error_only
        updated, _ = adaptation.adapt_learning(p, minor, targeted_focus='while_infinite')
        r = updated.mastery['LOOPS_03']; assert r.score == .83 and r.practice_by_level[3].consecutive_correct == 2
        assert r.practice_by_level[3].attempts == 3 and not r.practice_by_level[3].validated
        assert p.mastery['LOOPS_03'].score == .8
        updated, _ = adaptation.adapt_learning(p, low, targeted_focus='while_infinite')
        assert updated.mastery['LOOPS_03'].practice_by_level[3].consecutive_correct == 0
        updated, _ = adaptation.adapt_learning(p, good, targeted_focus='while_infinite')
        assert updated.mastery['LOOPS_03'].practice_by_level[3].validated
        print('TEST 3 - MINOR ERRORS PRESERVE STREAK; FULL CREDIT STILL REQUIRED: PASS')
        pending, decision = adaptation.adapt_learning(p, disputed, targeted_focus='while_infinite')
        assert pending.pending_confirmation_focus == 'while_infinite' and pending.mastery == p.mastery
        assert decision.next_action == 'practice' and pending.current_difficulty == 3
        restored = LearnerProfile.model_validate_json(pending.model_dump_json())
        assert restored.pending_confirmation_focus == 'while_infinite'
        # Every focus must have a fresh deterministic closed check, with no advanced credit.
        cases = 0
        for objective, focuses in FOCUSES.items():
            for focus in focuses:
                sample = profile(objective); sample.pending_confirmation_focus = focus
                first, meta = generate_confirmation(sample)
                assert first.confirmation and first.difficulty == 3 and first.exercise_type == 'mcq'
                assert meta['focus'] == focus and not meta['llm_called']
                record_delivery(sample, first, focus)
                second, _ = generate_confirmation(sample, previous_question=first.question, previous_code=first.code_snippet or '')
                assert (first.question, first.code_snippet) != (second.question, second.code_snippet)
                assert assess_deterministic_answer(first, first.expected_answer).is_correct
                cases += 1
        print(f'TEST 4 - FRESH DETERMINISTIC CONFIRMATION: {cases}/{cases} FOCUSES PASS')
        # Production node path and actual SQLite persistence, no LangGraph server/model.
        state = dict(profile=p, status='awaiting_answer', exercise=ex, student_answer=CASES[5][1],
                     trace=[{'node':'practise','details':{'exercise_id':ex.exercise_id,
                         'objective':ex.objective_id,'recovery':{'focus':'while_infinite'}}}])
        with patch.object(client, 'generate_assessment_structured_response', side_effect=[select(), AuditVerdict(verdict='contradicted')]) as llm:
            state.update(nodes.assess_node(state))
            assert llm.call_count == 2 and state['trace'][-1]['details']['provisional']
        state.update(nodes.adapt_node(state))
        assert state['profile'].pending_confirmation_focus == 'while_infinite'
        assert state['profile'].mastery == p.mastery
        with TemporaryDirectory() as tmp:
            repo = SessionRepository(Path(tmp)/'test.db'); repo.save_session(state)
            state = repo.load_session(pending.student_id)
            assert state['assessment'].needs_confirmation and state['profile'].pending_confirmation_focus == 'while_infinite'
            state.update(nodes.practise_node(state)); repo.save_session(state)
            state = repo.load_session(pending.student_id)
            check = state['exercise']; assert check.confirmation and check.exercise_type == 'mcq'
            before = state['profile'].mastery['LOOPS_03'].model_copy(deep=True)
            state['student_answer'] = check.expected_answer
            with patch.object(client, 'generate_assessment_structured_response') as llm:
                state.update(nodes.assess_node(state)); llm.assert_not_called()
            state.update(nodes.adapt_node(state)); repo.save_session(state)
            state = repo.load_session(pending.student_id)
            assert state['profile'].pending_confirmation_focus is None
            assert state['profile'].mastery['LOOPS_03'] == before
            assert state['status'] == 'ready_to_learn'
            assert state['trace'][-2]['details']['confirmation']
            wrong = next(x for x in check.options if x != check.expected_answer)
            result = assess_deterministic_answer(check, wrong)
            after, _ = adaptation.adapt_learning(pending, result, targeted_focus='while_infinite', confirmation=True)
            assert after.mastery['LOOPS_03'].score == .8 and after.mastery['LOOPS_03'].practice_by_level[3].consecutive_correct == 0
        print('TEST 5 - PRODUCTION NODES, SQLITE PERSISTENCE AND NO FALSE LEVEL CREDIT: PASS')
    print('All audited progression tests passed!')


def live():
    from config.settings import LLM_MODEL, LLM_ASSESSMENT_MODEL
    print(f'LIVE SMOKE | planning={LLM_MODEL} | assessment={LLM_ASSESSMENT_MODEL}')
    for name, answer, _, _, _, expected in CASES:
        result = rubric.assess_practice_answer(profile(), make_case(), answer)
        print(f'{name}: expected={expected:.0%}; score={result.score:.0%}; status={result.verification_status}; verifier={result.verifier_verdict}; model={result.assessment_model}', flush=True)
        print(result.feedback, flush=True)
    print('Development smoke test only; not an independent benchmark.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(); parser.add_argument('--live', action='store_true'); args = parser.parse_args()
    main()
    if args.live: live()
