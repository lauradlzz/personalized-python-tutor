import time

from config.settings import LLM_MODEL

from src.models.learner import LearnerProfile
from src.models.explanation import ExplanationResult

from src.tools.data_loader import get_objective_by_id

from src.rag.retrieval import (
    retrieve_learning_context,
    format_context
)

from src.llm.ollama_client import generate_response

from src.prompts.explanation_prompt import EXPLANATION_PROMPT


def generate_explanation(
    profile: LearnerProfile,
    objective_id: str | None = None
) -> ExplanationResult:
    """Generate a personalized RAG-based explanation."""

    # 1. Identify the learning objective

    objective_id = objective_id or profile.current_objective

    if objective_id is None:
        raise ValueError("No learning objective selected.")

    objective = get_objective_by_id(objective_id)

    # 2. Retrieve mastery information

    record = profile.mastery.get(objective_id)

    mastery_score = "Not evaluated"

    if record and record.score is not None:
        mastery_score = f"{record.score * 100:.0f}%"

    # 3. Identify learner misconceptions

    misconception_ids = []
    misconception_descriptions = []

    if record:

        sorted_mistakes = sorted(
            record.misconceptions.items(),
            key=lambda item: item[1],
            reverse=True
        )

        for mistake_id, count in sorted_mistakes:

            if mistake_id not in objective.common_mistakes:
                continue

            misconception_ids.append(mistake_id)

            description = objective.common_mistakes[mistake_id]

            misconception_descriptions.append(
                f"- {description} (observed {count} times)"
            )

    misconceptions_text = (
        "\n".join(misconception_descriptions)
        if misconception_descriptions
        else "No specific misconception identified."
    )

    # 4. Retrieve relevant learning materials

    retrieval_start = time.perf_counter()

    documents = retrieve_learning_context(
        profile,
        objective_id
    )

    retrieval_time = (
        time.perf_counter() - retrieval_start
    )

    if not documents:
        raise ValueError(
            f"No learning materials found for {objective_id}."
        )

    context = format_context(documents)

    # 5. Build the personalized prompt

    prompt = EXPLANATION_PROMPT.format(
        learner_level=profile.level,
        difficulty=profile.current_difficulty,
        mastery_score=mastery_score,
        objective_title=objective.title,
        objective_description=objective.description,
        misconceptions=misconceptions_text,
        context=context
    )

    # 6. Generate the explanation

    generation_start = time.perf_counter()

    explanation = generate_response(prompt)

    generation_time = (
        time.perf_counter() - generation_start
    )

    if not isinstance(explanation, str) or not explanation.strip():
        raise ValueError("The LLM generated an empty or invalid explanation.")

    # 7. Extract sources from retrieved metadata

    sources = sorted({
        document.metadata["source"]
        for document in documents
    })

    retrieved_chunks = [
        document.metadata["chunk_id"]
        for document in documents
    ]

    # 8. Return a validated result

    return ExplanationResult(
        objective_id=objective_id,
        learner_level=profile.level,
        difficulty=profile.current_difficulty,
        explanation=explanation.strip(),
        targeted_misconceptions=misconception_ids,
        sources=sources,
        retrieved_chunks=retrieved_chunks,
        model_name=LLM_MODEL,
        retrieval_time=retrieval_time,
        generation_time=generation_time
    )