"""Hybrid range generator: plan the focus, then compute trusted exercises."""
from typing import Literal

import httpx
from ollama import ResponseError
from langchain_core.exceptions import OutputParserException
from pydantic import BaseModel, Field

from src.models.learner import LearnerProfile
from src.models.exercise import Exercise
from src.llm.ollama_client import generate_structured_response
from src.guardrails.exercise_quality import extract_range_signatures, exercise_quality_issue

from src.generators.history import priority_focuses, priority_reason, seen_ranges, get_history
from src.generators.range_families import (choose_range_family, build_diverse_range_exercise, infer_range_family)

RANGE_FOCUS_IDS = ("range_upper_bound", "range_start", "range_step")


class RangePlan(BaseModel):
    focus: Literal["range_upper_bound", "range_start", "range_step"]
    variant: int = Field(ge=0, le=20)


RANGE_PLANNING_PROMPT = """
You are a Python tutor.
Select the most relevant concept for the student's next range() exercise.
Student level: {level}
Current mastery: {mastery}
Difficulty: {difficulty}
Active misconceptions: {misconceptions}
Allowed concepts: {allowed_focuses}
Concept descriptions:
- range_upper_bound: Understanding that the stop value is excluded.
- range_start: Understanding that the default start is zero.
- range_step: Understanding the interval between values.
Select exactly one of the allowed concepts.
Choose a variant integer between 0 and 20.
Do not generate an exercise, calculate the answer or write Python code.
Return only the structured plan.
"""


def get_priority_focuses(profile: LearnerProfile) -> list[str]:
    return priority_focuses(profile, RANGE_FOCUS_IDS)


def build_default_plan(profile: LearnerProfile) -> RangePlan:
    record = profile.mastery.get("LOOPS_01")
    attempts = record.attempts if record else 0
    priorities = get_priority_focuses(profile)
    return RangePlan(focus=priorities[attempts % len(priorities)], variant=attempts % 21)


def generate_range_plan(profile: LearnerProfile) -> tuple[RangePlan, dict]:
    record = profile.mastery.get("LOOPS_01")
    mastery = f"{record.score:.0%}" if record and record.score is not None else "Unknown"
    misconceptions = record.planning_misconceptions if record else {}
    priorities = get_priority_focuses(profile)
    if len(priorities) == 1:
        return build_default_plan(profile), {
            "planner": "deterministic_policy", "fallback_used": False,
            "llm_called": False, "reason": priority_reason(profile, priorities[0]),
            "priority_focuses": priorities,
        }
    prompt = RANGE_PLANNING_PROMPT.format(level=profile.level, mastery=mastery,
        difficulty=profile.current_difficulty, misconceptions=misconceptions,
        allowed_focuses=", ".join(priorities))
    try:
        plan = generate_structured_response(prompt, RangePlan)
        if plan.focus not in priorities:
            raise ValueError("The selected concept is not a pedagogical priority.")
        return plan, {"planner": "llm", "fallback_used": False, "llm_called": True,
                      "priority_focuses": priorities}
    except (ConnectionError, TimeoutError, httpx.HTTPError, ResponseError,
            OutputParserException, ValueError, RuntimeError) as error:
        return build_default_plan(profile), {
            "planner": "deterministic_fallback", "fallback_used": True,
            "llm_called": True, "error_type": type(error).__name__,
            "reason": str(error), "priority_focuses": priorities,
        }


def build_range_exercise(profile: LearnerProfile, plan: RangePlan,
                         lesson_text: str = "", previous_question: str = "",
                         previous_code: str = "", *, family_override: str | None = None) -> Exercise:
    difficulty = profile.current_difficulty
    record = profile.mastery.get("LOOPS_01")
    attempts = record.attempts if record else 0
    forbidden = extract_range_signatures(lesson_text + "\n" + previous_question + "\n" + previous_code)
    forbidden.update(seen_ranges(profile))
    for offset in range(100):
        variant = plan.variant + attempts + offset
        if plan.focus == "range_start":
            start, step, stop = 0, 1, 3 + variant % 18
            expression = f"range({stop})"
        elif plan.focus == "range_upper_bound":
            start = 2 + variant % 30
            step = 1 if difficulty == 1 else 2
            stop = start + step * 4
            expression = f"range({start}, {stop}, {step})"
        else:
            start = 2 + variant % 30
            step = -2 if difficulty == 3 else 2 if difficulty == 1 else 3
            stop = start + step * 4
            expression = f"range({start}, {stop}, {step})"
        if (start, stop, step) not in forbidden:
            break
    else:
        raise ValueError("Unable to generate new range parameters.")
    values = list(range(start, stop, step))
    expected_answer = str(values)
    explanation = (f"The sequence starts at {start}, uses a step of {step}, "
                   f"and excludes the stop value {stop}. The resulting values are {values}.")
    family = family_override or choose_range_family(profile)
    if family not in ("output_prediction", "code_reasoning"):
        return build_diverse_range_exercise(family=family, focus=plan.focus, difficulty=difficulty,
            attempts=attempts, expression=expression, start=start, stop=stop, step=step,
            values=values, explanation=explanation,
            claim_true=sum(entry.difficulty == difficulty and
                infer_range_family(entry.question, entry.difficulty) == "claim_check"
                for entry in get_history(profile)) % 2 == 0)
    wrong_upper_bound = str(values + [stop])
    wrong_start = str(list(range(start + step, stop, step)))
    alternative_step = 2 if step == 1 else -1 if step < 0 else 1
    wrong_step = str(list(range(start, stop, alternative_step)))
    second_wrong_answer = wrong_start if plan.focus == "range_start" else wrong_step
    second_misconception = "range_start" if plan.focus == "range_start" else "range_step"
    misconceptions = {wrong_upper_bound: "range_upper_bound", second_wrong_answer: second_misconception}
    if difficulty == 1:
        options = [expected_answer, wrong_upper_bound, second_wrong_answer]
        rotation = attempts % len(options)
        options = options[rotation:] + options[:rotation]
        return Exercise(objective_id="LOOPS_01", difficulty=1, exercise_type="mcq",
                        question=f"Which list of values does {expression} generate?",
                        options=options, expected_answer=expected_answer,
                        explanation=explanation, misconceptions=misconceptions)
    if difficulty == 2:
        return Exercise(objective_id="LOOPS_01", difficulty=2, exercise_type="code_output",
                        question="What is the output of the following code?",
                        code_snippet=f"print(list({expression}))", expected_answer=expected_answer,
                        explanation=explanation, misconceptions=misconceptions)
    if plan.focus == "range_start":
        question = f"Explain which values {expression} generates and why the sequence starts at zero."
        explanation += " When only one argument is provided, Python uses zero as the default start value."
    elif plan.focus == "range_upper_bound":
        question = f"Explain which values {expression} generates and why {stop} is excluded."
    else:
        question = f"Explain which values {expression} generates and how the step affects the sequence."
    return Exercise(objective_id="LOOPS_01", difficulty=3, exercise_type="open_question",
                    question=question, expected_answer=explanation, explanation=explanation)


def generate_hybrid_range_exercise(profile: LearnerProfile, lesson_text: str = "",
                                   previous_question: str = "", previous_code: str = "") -> tuple[Exercise, dict]:
    if profile.current_objective != "LOOPS_01":
        raise ValueError("This generator only supports LOOPS_01.")
    plan, metadata = generate_range_plan(profile)
    exercise = build_range_exercise(profile, plan, lesson_text=lesson_text,
                                    previous_question=previous_question, previous_code=previous_code)
    issue = exercise_quality_issue(exercise, lesson_text=lesson_text,
                                   previous_question=previous_question, previous_code=previous_code)
    if issue is not None:
        raise ValueError(issue)
    return exercise, {**metadata, "generation_method": "hybrid", "focus": plan.focus,
                      "variant": plan.variant, "exercise_family": infer_range_family(exercise.question, exercise.difficulty),
                      "answer_computed_by": "python", "quality_check": "passed"}
