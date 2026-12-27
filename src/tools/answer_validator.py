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
        # Preserve line order and list structure; ignore spaces only inside
        # integer-list literals. Do not equate distinct strings or numbers.
        def normalize_line(line):
            value = line.strip()
            if re.fullmatch(r"\[\s*(?:-?\d+(?:\s*,\s*-?\d+)*)?\s*\]", value):
                return re.sub(r"\s+", "", value)
            if re.fullmatch(r"-?\d+|True|False|None|[A-Za-z]+Error", value):
                return value
            return line
        return "\n".join(normalize_line(line) for line in normalized.splitlines())

    return normalized


# Multiple printed lines may be entered on one line when each line is an
# unambiguous scalar or a complete integer-list literal. Never flatten arbitrary
# strings, treat a list as several printed values, or guess missing delimiters.
_SCALAR_OUTPUT = re.compile(r"-?[0-9]+|True|False|None")
_INTEGER_LIST_OUTPUT = re.compile(r"\[(?:-?[0-9]+(?:,-?[0-9]+)*)?\]")


def _line_pattern(line: str) -> str | None:
    if _SCALAR_OUTPUT.fullmatch(line):
        return re.escape(line)
    if _INTEGER_LIST_OUTPUT.fullmatch(line):
        # The reference was normalized already; allow horizontal spaces inside
        # brackets, but do not change the order or number of elements.
        values = line[1:-1]
        if not values:
            return r"\[[ \t]*\]"
        return (r"\[[ \t]*"
                + r"[ \t]*,[ \t]*".join(re.escape(value) for value in values.split(","))
                + r"[ \t]*\]")
    return None


def _matches_known_answer(answer: str, expected: str, exercise_type: str) -> bool:
    """Compare normalized answers, with a restricted code-output shorthand."""
    if answer == expected:
        return True
    if exercise_type != "code_output":
        return False

    lines = expected.split("\n")
    if len(lines) < 2:
        # Keep a genuinely single-line output distinct from multiline output.
        return False
    patterns = [_line_pattern(line) for line in lines]
    if any(pattern is None for pattern in patterns):
        return False
    return re.fullmatch(r"[ \t\r\n]+".join(patterns), answer) is not None


def _format_explanation(exercise: Exercise) -> str:
    """Keep multiline trusted output visible as code rather than soft breaks."""
    explanation = exercise.explanation
    if exercise.exercise_type != "code_output":
        return explanation
    output = exercise.expected_answer
    prefix = f"Output:\n{output}"
    if "\n" in output and "```" not in output and (
        explanation == prefix or explanation.startswith(prefix + "\n\n")
    ):
        suffix = explanation[len(prefix):]
        return f"Output:\n\n```text\n{output}\n```{suffix}"
    return explanation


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

    is_correct = _matches_known_answer(
        normalized_answer, normalized_expected_answer, exercise.exercise_type
    )
    accepted_shorthand = is_correct and normalized_answer != normalized_expected_answer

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

            if _matches_known_answer(
                normalized_answer, normalized_wrong_answer, exercise.exercise_type
            ):

                misconceptions.append(mistake_id)

        misconceptions = list(
            dict.fromkeys(misconceptions)
        )

    # 6. Generate feedback

    explanation = _format_explanation(exercise)
    if accepted_shorthand:
        feedback = (
            "Correct! The values are in the right order. "
            "Python displays them on separate lines.\n\n" + explanation
        )
    elif is_correct:
        feedback = f"Correct! {explanation}"
    else:
        feedback = f"Incorrect. {explanation}"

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