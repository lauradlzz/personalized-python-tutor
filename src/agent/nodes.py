"""LangGraph nodes and inspectable execution trace."""
import time
from datetime import datetime, timezone

from src.agent.state import AgentState
from src.skills.diagnostic import run_diagnostic
from src.skills.adaptation import adapt_learning
from src.skills.misconceptions import get_assessed_focus
from src.generators.history import record_delivery, get_history
from src.guardrails.recovery import (
    safe_generate_explanation, safe_generate_exercise, safe_assess_answer,
)


def add_trace(state: AgentState, node: str, start_time: float,
              details: dict | None = None) -> list[dict]:
    event = {"node": node, "duration": round(time.perf_counter() - start_time, 4),
             "timestamp": datetime.now(timezone.utc).isoformat(), "details": details or {}}
    return [*state.get("trace", []), event]


def diagnose_node(state: AgentState) -> dict:
    start = time.perf_counter()
    profile = state["profile"].model_copy(deep=True)
    profile, results = run_diagnostic(profile, state["diagnostic_answers"])
    status = "completed" if profile.current_objective is None else "ready_to_learn"
    return {"profile": profile, "diagnostic_results": results, "status": status,
            "trace": add_trace(state, "diagnose", start, {
                "level": profile.level, "objective": profile.current_objective,
                "questions": len(results)})}


def explain_node(state: AgentState) -> dict:
    start = time.perf_counter()
    explanation, validation = safe_generate_explanation(state["profile"])
    if validation["fallback_used"]:
        print("Guardrail: using curated fallback explanation.")
        for issue in validation.get("issues", []):
            print(f" - {issue}")
    return {"explanation": explanation, "trace": add_trace(state, "explain", start, {
        "objective": explanation.objective_id, "sources": explanation.sources,
        "chunks": explanation.retrieved_chunks, "model": explanation.model_name,
        "generation_time": explanation.generation_time, "guardrail": validation})}


def practise_node(state: AgentState) -> dict:
    start = time.perf_counter()
    profile = state["profile"].model_copy(deep=True)
    previous_exercise = state.get("exercise")
    previous_question, previous_code = None, ""
    if previous_exercise is not None and previous_exercise.objective_id == profile.current_objective:
        previous_question = previous_exercise.question
        previous_code = previous_exercise.code_snippet or ""
    explanation = state.get("explanation")
    lesson_text = ""
    if explanation is not None and explanation.objective_id == profile.current_objective:
        lesson_text = explanation.explanation
    exercise, recovery = safe_generate_exercise(profile, previous_question=previous_question,
                                                 lesson_text=lesson_text, previous_code=previous_code)
    if recovery["fallback_used"]:
        print("Guardrail: using fallback exercise.")
        if recovery.get("reason"):
            print(f" - {recovery['reason']}")
        print(f" - Source: {recovery.get('source')}")
        profile.current_difficulty = exercise.difficulty
        profile.updated_at = datetime.now(timezone.utc)
    record_delivery(profile, exercise, recovery.get("focus"))
    profile.updated_at = datetime.now(timezone.utc)
    return {"profile": profile, "exercise": exercise, "student_answer": None,
            "assessment": None, "status": "awaiting_answer",
            "trace": add_trace(state, "practise", start, {
                "exercise_id": exercise.exercise_id, "objective": exercise.objective_id,
                "difficulty": exercise.difficulty, "type": exercise.exercise_type,
                "recovery": recovery, "history_size": len(get_history(profile))})}


def assess_node(state: AgentState) -> dict:
    start = time.perf_counter()
    exercise, student_answer = state.get("exercise"), state.get("student_answer")
    if exercise is None:
        raise ValueError("No active exercise.")
    if student_answer is None:
        raise ValueError("No student answer provided.")
    assessment = safe_assess_answer(state["profile"], exercise, student_answer)
    return {"assessment": assessment, "status": "assessed",
            "trace": add_trace(state, "assess", start, {
                "exercise_id": assessment.exercise_id, "objective": assessment.objective_id,
                "score": assessment.score, "method": assessment.evaluation_method,
                "misconceptions": assessment.misconceptions})}


def adapt_node(state: AgentState) -> dict:
    start = time.perf_counter()
    assessment = state.get("assessment")
    if assessment is None:
        raise ValueError("No assessment available.")
    # Use the plan attached to this exact exercise, not the most recent focus blindly.
    focus = get_assessed_focus(state.get("trace", []), assessment)
    previous_record = state["profile"].mastery.get(assessment.objective_id)
    before = dict(previous_record.planning_misconceptions) if previous_record else {}
    profile, decision = adapt_learning(state["profile"], assessment, targeted_focus=focus)
    record = profile.mastery[assessment.objective_id]
    after = dict(record.planning_misconceptions)
    status = "completed" if decision.next_action == "completed" else "ready_to_learn"
    return {"profile": profile, "adaptation": decision, "status": status,
            "trace": add_trace(state, "adapt", start, {
                "objective": decision.objective_id, "previous_mastery": decision.previous_mastery,
                "updated_mastery": decision.updated_mastery,
                "previous_difficulty": decision.previous_difficulty,
                "updated_difficulty": decision.updated_difficulty,
                "next_action": decision.next_action, "next_objective": decision.next_objective,
                "targeted_misconceptions": decision.targeted_misconceptions,
                "reason": decision.reason, "assessed_focus": focus,
                "active_misconceptions": after,
                "resolved_misconceptions": sorted(set(before) - set(after)),
                "focus_recovery_streaks": dict(record.focus_recovery_streaks)})}
