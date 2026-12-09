"""Reusable pedagogical planner for supported learning objectives."""

import httpx
from ollama import ResponseError
from langchain_core.exceptions import OutputParserException
from pydantic import BaseModel, Field

from src.models.learner import LearnerProfile
from src.llm.ollama_client import generate_structured_response
from src.tools.data_loader import get_objective_by_id


class ExercisePlan(BaseModel):
    focus: str = Field(min_length=1)
    variant: int = Field(ge=0, le=20)


def generate_plan(profile: LearnerProfile) -> tuple[ExercisePlan, dict]:
    """Use a deterministic priority or ask the LLM to resolve a tie."""
    objective_id = profile.current_objective
    if objective_id is None:
        raise ValueError("No learning objective selected.")

    objective = get_objective_by_id(objective_id)
    focuses = list(objective.common_mistakes)
    if not focuses:
        raise ValueError(f"No pedagogical focus for {objective_id}.")

    record = profile.mastery.get(objective_id)
    mistakes = record.planning_misconceptions if record else {}
    attempts = record.attempts if record else 0
    highest = max(mistakes.get(focus, 0) for focus in focuses)
    priorities = [focus for focus in focuses if mistakes.get(focus, 0) == highest]
    default_plan = ExercisePlan(
        focus=priorities[attempts % len(priorities)], variant=attempts % 21
    )

    if len(priorities) == 1:
        return default_plan, {
            "planner": "deterministic_policy",
            "llm_called": False,
            "fallback_used": False,
            "priority_focuses": priorities,
            "reason": "A dominant misconception was identified.",
        }

    mastery = record.score if record else None
    descriptions = "\n".join(
        f"- {focus}: {objective.common_mistakes[focus]}" for focus in priorities
    )
    prompt = f"""You are a Python tutor. Choose the next pedagogical focus.
Objective: {objective.title}
Student level: {profile.level}
Mastery: {mastery if mastery is not None else 'unknown'}
Difficulty: {profile.current_difficulty}
Active misconception counts: {mistakes}
Allowed focuses:
{descriptions}
Return only a structured plan: one allowed focus and a variant integer from 0 to 20.
Do not generate code, questions, answers or explanations.
"""
    try:
        plan = generate_structured_response(prompt, ExercisePlan)
        if plan.focus not in priorities:
            raise ValueError("The chosen focus is not an allowed priority.")
        return plan, {
            "planner": "llm",
            "llm_called": True,
            "fallback_used": False,
            "priority_focuses": priorities,
        }
    except (ConnectionError, TimeoutError, httpx.HTTPError, ResponseError,
            OutputParserException, ValueError, RuntimeError) as error:
        return default_plan, {
            "planner": "deterministic_fallback",
            "llm_called": True,
            "fallback_used": True,
            "priority_focuses": priorities,
            "error_type": type(error).__name__,
            "reason": str(error),
        }
