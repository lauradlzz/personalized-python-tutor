from src.models.exercise import Exercise
from src.models.assessment import AssessmentResult
import re


def normalize_answer(
    answer: str,
    exercise_type: str
) -> str:
    """Normalize equivalent answers before comparison."""

    normalized = answer.strip()

    if exercise_type == "true_false":
        return normalized.casefold()

    if exercise_type in ("code_output", "mcq"):

        # Normalize whitespace in integer lists only
        if re.fullmatch(
            r"\[\s*(?:-?\d+(?:\s*,\s*-?\d+)*)?\s*\]",
            normalized
        ):
            return re.sub(r"\s+", "", normalized)

    return normalized


def assess_deterministic_answer(
    exercise: Exercise,
    student_answer: str
) -> AssessmentResult:
    """Assess an answer without calling the LLM."""

    # 1. Validate the exercise type

    if exercise.exercise_type == "open_question":
        raise ValueError(
            "Open questions require LLM-based assessment."
        )

    # 2. Normalize both answers

    normalized_answer = normalize_answer(
        student_answer,
        exercise.exercise_type
    )

    normalized_expected_answer = normalize_answer(
        exercise.expected_answer,
        exercise.exercise_type
    )

    if not normalized_answer:
        raise ValueError(
            "The student answer cannot be empty."
        )

    # 3. Validate MCQ options

    if exercise.exercise_type == "mcq":

        normalized_options = [
            normalize_answer(
                option,
                exercise.exercise_type
            )
            for option in exercise.options
        ]

        if len(set(normalized_options)) != len(normalized_options):
            raise ValueError(
                "Duplicate options after normalization."
            )

        if normalized_answer not in normalized_options:
            raise ValueError(
                "The answer must be one of the proposed options."
            )

    # 4. Compare the normalized answers

    is_correct = (
        normalized_answer == normalized_expected_answer
    )

    score = 1.0 if is_correct else 0.0

    # 5. Identify misconceptions

    misconceptions = []

    if not is_correct:

        for wrong_answer, mistake_id in (
            exercise.misconceptions.items()
        ):

            normalized_wrong_answer = normalize_answer(
                wrong_answer,
                exercise.exercise_type
            )

            if normalized_answer == normalized_wrong_answer:

                misconceptions.append(mistake_id)

        misconceptions = list(
            dict.fromkeys(misconceptions)
        )

    # 6. Generate feedback

    if is_correct:

        feedback = (
            f"Correct! {exercise.explanation}"
        )

    else:

        feedback = (
            f"Incorrect. {exercise.explanation}"
        )

    # 7. Return the assessment

    return AssessmentResult(
        exercise_id=exercise.exercise_id,
        objective_id=exercise.objective_id,
        student_answer=student_answer.strip(),
        score=score,
        feedback=feedback,
        misconceptions=misconceptions,
        evaluation_method="deterministic"
    )