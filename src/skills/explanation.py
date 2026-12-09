"""Hybrid personalized lesson: RAG-informed plan, controlled teaching content."""
import time
from typing import Literal

from pydantic import BaseModel, create_model
from config.settings import LLM_MODEL
from src.models.learner import LearnerProfile
from src.models.explanation import ExplanationResult
from src.tools.data_loader import get_objective_by_id
from src.rag.retrieval import retrieve_documents, format_context
from src.llm.ollama_client import generate_structured_response
from src.prompts.lesson_planning_prompt import LESSON_PLANNING_PROMPT
from src.skills.lesson_catalog import LESSONS


class LessonPresentation(BaseModel):
    approach: Literal["rule_first", "example_first", "mistake_first"]


class LessonPlan(LessonPresentation):
    focus: str


def create_lesson_plan_schema(priorities: list[str]) -> type[BaseModel]:
    """Only ask for decisions that have not already been made by the policy."""
    if not priorities:
        raise ValueError("No allowed lesson focus.")
    if len(priorities) == 1:
        return LessonPresentation
    return create_model(
        "ConstrainedLessonPlan",
        __base__=LessonPlan,
        focus=(Literal[tuple(priorities)], ...),
    )


def select_lesson_plan(prompt: str, priorities: list[str]) -> LessonPlan:
    schema = create_lesson_plan_schema(priorities)
    response = generate_structured_response(prompt, schema)
    # The policy has already determined the focus when it is unique.
    if len(priorities) == 1:
        return LessonPlan(focus=priorities[0], approach=response.approach)
    if response.focus not in priorities:
        raise ValueError("The lesson plan does not target an allowed focus.")
    return LessonPlan(focus=response.focus, approach=response.approach)


def lesson_priorities(profile: LearnerProfile, objective_id: str) -> tuple[list[str], list[str]]:
    lesson = LESSONS[objective_id]
    record = profile.mastery.get(objective_id)
    counts = record.planning_misconceptions if record else {}
    active = sorted((key for key in lesson.focuses if counts.get(key, 0) > 0),
                    key=lambda key: -counts[key])
    priorities = ([key for key in active if counts[key] == counts[active[0]]]
                  if active else list(lesson.focuses))
    return priorities, active


def render_lesson(profile: LearnerProfile, objective_id: str, plan: LessonPlan) -> str:
    lesson = LESSONS[objective_id]
    priorities, active = lesson_priorities(profile, objective_id)
    if plan.focus not in priorities:
        raise ValueError("The lesson plan does not target an allowed focus.")
    if plan.approach == "mistake_first" and not active:
        # Do not present an unobserved misconception as a learner's mistake.
        approach = "rule_first"
    else:
        approach = plan.approach
    card = lesson.focuses[plan.focus]
    definition = f"### Key concept\n\n{lesson.definition}"
    heading = "Focus on your current difficulty" if plan.focus in active else "Focus point"
    focus = f"### {heading}\n\n{card.tip}"
    example = (f"### Worked example\n\n```python\n{card.code}\n```\n\n"
               f"Output:\n\n```text\n{card.output}\n```\n\n{card.walkthrough}")
    sections = {"rule_first": [definition, focus, example],
                "example_first": [example, definition, focus],
                "mistake_first": [focus, definition, example]}[approach]
    remaining_active = [key for key in active if key != plan.focus]
    other = [key for key in lesson.focuses if key != plan.focus and key not in active]
    if remaining_active:
        sections.append("### Other difficulties to review\n\n" + "\n".join(
            f"- {lesson.focuses[key].tip}" for key in remaining_active))
    if other:
        sections.append("### Other important points\n\n" + "\n".join(
            f"- {lesson.focuses[key].tip}" for key in other))
    sections.append(f"### Remember\n\n{lesson.takeaway}")
    return f"## {get_objective_by_id(objective_id).title}\n\n" + "\n\n".join(sections)


def generate_explanation(profile: LearnerProfile, objective_id: str | None = None) -> ExplanationResult:
    objective_id = objective_id or profile.current_objective
    if objective_id is None:
        raise ValueError("No learning objective selected.")
    objective = get_objective_by_id(objective_id)
    if objective_id not in LESSONS:
        raise ValueError(f"No controlled lesson available for {objective_id}.")
    lesson = LESSONS[objective_id]
    if set(lesson.focuses) != set(objective.common_mistakes):
        raise ValueError(f"Lesson catalog and objectives disagree for {objective_id}.")
    priorities, active = lesson_priorities(profile, objective_id)
    record = profile.mastery.get(objective_id)
    score = record.score if record else None
    query = (f"{objective.title}. {objective.description}. Learner level: {profile.level}. "
             + " ".join(objective.common_mistakes[key] for key in active))
    start = time.perf_counter()
    documents = retrieve_documents(query, objective_id=objective_id)
    retrieval_time = time.perf_counter() - start
    if not documents:
        raise ValueError("No teaching resources retrieved.")
    prompt = LESSON_PLANNING_PROMPT.format(
        title=objective.title, level=profile.level,
        mastery=f"{score:.0%}" if score is not None else "Unknown",
        active=", ".join(active) or "None identified",
        focuses="\n".join(f"- {key}: {objective.common_mistakes[key]}" for key in priorities),
        decision=(
            "The focus is already fixed. Choose only the approach field."
            if len(priorities) == 1 else
            "Choose one allowed focus and one approach."
        ),
        context=format_context(documents))
    start = time.perf_counter()
    plan = select_lesson_plan(prompt, priorities)
    text = render_lesson(profile, objective_id, plan)
    generation_time = time.perf_counter() - start
    sources = list(dict.fromkeys(str(doc.metadata["source"]) for doc in documents))
    sources.append("lesson_catalog.py")
    return ExplanationResult(
        objective_id=objective_id, learner_level=profile.level,
        difficulty=profile.current_difficulty, explanation=text,
        targeted_misconceptions=active, sources=list(dict.fromkeys(sources)),
        retrieved_chunks=[str(doc.metadata["chunk_id"]) for doc in documents],
        model_name=LLM_MODEL, retrieval_time=retrieval_time, generation_time=generation_time,
    )
