import re

from src.models.exercise import Exercise
from src.models.learner import LearnerProfile


RANGE_PATTERN = re.compile(
    r"\brange\s*\("
    r"\s*([+-]?\d{1,6}"
    r"(?:\s*,\s*[+-]?\d{1,6}){0,2})"
    r"\s*\)"
)


MISSING_CODE_PATTERN = re.compile(
    r"\b(?:following|this|given|above|below)\s+"
    r"(?:python\s+)?(?:code|snippet|program)\b"
    r"|\b(?:code|snippet|program)\s+(?:below|above)\b",
    re.IGNORECASE
)


def extract_range_signatures(
    text: str
) -> set[tuple[int, int, int]]:
    """Extract normalized range parameters."""

    signatures = set()

    for match in RANGE_PATTERN.finditer(text):

        args = [
            int(value.strip())
            for value in match.group(1).split(",")
        ]

        if len(args) == 1:

            signature = (0, args[0], 1)

        elif len(args) == 2:

            signature = (args[0], args[1], 1)

        else:

            signature = tuple(args)

        signatures.add(signature)

    return signatures


def exercise_quality_issue(
    exercise: Exercise,
    lesson_text: str = "",
    previous_question: str = "",
    previous_code: str = ""
) -> str | None:
    """Identify supported exercise quality problems."""

    question = exercise.question.strip()

    code = (exercise.code_snippet or "").strip()

    # 1. Reject missing code

    if MISSING_CODE_PATTERN.search(question) and not code:

        return "The question refers to missing code."

    # 2. Reject an immediately repeated exercise

    if (
        previous_question
        and question.casefold()
        == previous_question.strip().casefold()
        and code == previous_code.strip()
    ):

        return "The previous exercise was repeated."

    # 3. Reject exact code copied from the lesson

    if code and code in lesson_text:

        return "The exercise copies code from the lesson."

    # 4. Specific validation for range()

    if exercise.objective_id == "LOOPS_01":

        exercise_signatures = extract_range_signatures(
            question + "\n" + code
        )

        forbidden_signatures = extract_range_signatures(
            lesson_text
            + "\n"
            + previous_question
            + "\n"
            + previous_code
        )

        if not exercise_signatures:

            return "No explicit range example was provided."

        if exercise_signatures & forbidden_signatures:

            return (
                "The exercise reuses a range example "
                "from the lesson or previous exercise."
            )

    return None


def build_range_variant(
    profile: LearnerProfile,
    lesson_text: str = "",
    previous_question: str = "",
    previous_code: str = ""
) -> Exercise:
    """Generate a fresh and correct range exercise."""

    difficulty = profile.current_difficulty

    record = profile.mastery.get("LOOPS_01")

    attempts = record.attempts if record else 0

    forbidden = extract_range_signatures(
        lesson_text
        + "\n"
        + previous_question
        + "\n"
        + previous_code
    )

    # Find parameters that do not appear in the lesson

    for offset in range(100):

        start = 2 + attempts + offset

        if difficulty == 1:

            step = 1

            stop = start + 4

        elif difficulty == 2:

            step = 2

            stop = start + 6

        else:

            step = 3

            stop = start + 9

        signature = (start, stop, step)

        if signature not in forbidden:
            break

    else:

        raise ValueError(
            "Unable to generate a new range example."
        )

    if step == 1:

        expression = f"range({start}, {stop})"

    else:

        expression = (
            f"range({start}, {stop}, {step})"
        )

    correct_values = list(
        range(start, stop, step)
    )

    expected_answer = str(correct_values)

    explanation = (
        f"The sequence starts at {start}, "
        f"increases by {step}, "
        f"and excludes the stop value {stop}. "
        f"The result is {correct_values}."
    )

    # Difficulty 1 - Multiple-choice question

    if difficulty == 1:

        wrong_upper_bound = str(
            correct_values + [stop]
        )

        wrong_start = str(
            list(range(start + 1, stop))
        )

        options = [
            expected_answer,
            wrong_upper_bound,
            wrong_start
        ]

        # Rotate the correct answer position

        rotation = attempts % len(options)

        options = (
            options[rotation:]
            + options[:rotation]
        )

        return Exercise(
            objective_id="LOOPS_01",
            difficulty=1,
            exercise_type="mcq",
            question=(
                f"What values does {expression} generate?"
            ),
            options=options,
            expected_answer=expected_answer,
            explanation=explanation,
            misconceptions={
                wrong_upper_bound: "range_upper_bound"
            }
        )

    # Difficulty 2 - Predict code output

    if difficulty == 2:

        return Exercise(
            objective_id="LOOPS_01",
            difficulty=2,
            exercise_type="code_output",
            question=(
                "What is the output of the following code?"
            ),
            code_snippet=(
                f"print(list({expression}))"
            ),
            expected_answer=expected_answer,
            explanation=explanation
        )

    # Difficulty 3 - Open conceptual question

    return Exercise(
        objective_id="LOOPS_01",
        difficulty=3,
        exercise_type="open_question",
        question=(
            f"Explain which values {expression} generates "
            f"and why {stop} is excluded."
        ),
        expected_answer=explanation,
        explanation=explanation
    )