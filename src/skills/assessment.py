from pydantic import ValidationError

from src.models.learner import LearnerProfile
from src.models.exercise import Exercise

from src.models.assessment import (
    AssessmentResult,
    create_assessment_schema
)

from src.tools.answer_validator import (
    assess_deterministic_answer
)

from src.tools.data_loader import get_objective_by_id

from src.llm.ollama_client import (
    generate_structured_response
)

from src.prompts.assessment_prompt import (
    ASSESSMENT_PROMPT
)


MAX_ASSESSMENT_ATTEMPTS = 2


def assess_answer(
    profile: LearnerProfile,
    exercise: Exercise,
    student_answer: str
) -> AssessmentResult:
    """Assess a learner's answer using the appropriate method."""

    student_answer = student_answer.strip()

    if not student_answer:
        raise ValueError("The student answer cannot be empty.")

    # 1. Deterministic assessment

    if exercise.exercise_type != "open_question":

        return assess_deterministic_answer(
            exercise,
            student_answer
        )

    # 2. LLM-based assessment for open questions

    objective = get_objective_by_id(
        exercise.objective_id
    )

    allowed_misconceptions = "\n".join(
        f"{key}: {value}"
        for key, value in objective.common_mistakes.items()
    )

    # 3. Build the assessment prompt

    prompt = ASSESSMENT_PROMPT.format(
        learner_level=profile.level,
        difficulty=exercise.difficulty,
        objective_title=objective.title,
        question=exercise.question,
        code_snippet=exercise.code_snippet or "No code snippet.",
        expected_answer=exercise.expected_answer,
        explanation=exercise.explanation,
        student_answer=student_answer,
        allowed_misconceptions=allowed_misconceptions
    )

    # 4. Generate and validate the assessment
    schema = create_assessment_schema(
        allowed_ids=list(objective.common_mistakes.keys())
    )

    last_error = None

    for attempt in range(MAX_ASSESSMENT_ATTEMPTS):

        try:

            content = generate_structured_response(
                prompt,
                schema
            )

            generated_data = content.model_dump(mode="json")

            # Keep only valid misconception IDs

            misconceptions = list(dict.fromkeys(
                mistake_id
                for mistake_id in generated_data["misconceptions"]
                if mistake_id in objective.common_mistakes
            ))

            if content.score == 1.0:
                misconceptions = []

            # 5. Return the validated assessment

            return AssessmentResult(
                exercise_id=exercise.exercise_id,
                objective_id=exercise.objective_id,
                student_answer=student_answer,
                score=content.score,
                feedback=content.feedback.strip(),
                misconceptions=misconceptions,
                evaluation_method="llm"
            )

        except (ValidationError, ValueError) as error:

            last_error = error

            print(
                f"Assessment attempt {attempt + 1} failed: "
                f"{error}"
            )

            prompt += (
                "\n\nThe previous assessment was invalid. "
                f"Validation error: {error}. "
                "Return a valid assessment."
            )

    raise RuntimeError(
        "Unable to assess the answer after "
        f"{MAX_ASSESSMENT_ATTEMPTS} attempts."
    ) from last_error