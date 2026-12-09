from pydantic import ValidationError

from src.models.learner import LearnerProfile

from src.models.exercise import (
    Exercise,
    create_exercise_schema
)

from src.tools.data_loader import get_objective_by_id

from src.rag.retrieval import (
    retrieve_learning_context,
    format_context
)

from src.llm.ollama_client import (
    generate_structured_response
)

from src.prompts.exercise_prompt import EXERCISE_PROMPT


MAX_GENERATION_ATTEMPTS = 2


def select_exercise_type(difficulty: int) -> str:
    """Select an exercise type based on difficulty."""

    exercise_types = {
        1: "mcq",
        2: "code_output",
        3: "open_question"
    }

    return exercise_types[difficulty]


def get_type_requirements(exercise_type: str) -> str:
    """Return instructions for the selected exercise type."""

    requirements = {
        "mcq": (
            "Provide exactly three distinct options. "
            "Only one option must be correct. "
            "The expected_answer must exactly match "
            "one of the options. "
            "Map incorrect options to known misconception "
            "IDs when relevant."
        ),

        "true_false": (
            "Provide a clear statement. "
            "The expected_answer must be True or False."
        ),

        "code_output": (
            "Provide a short Python code snippet. "
            "Ask the learner to predict its output. "
            "The expected_answer must contain "
            "the exact printed output. "
            "Use an empty options list."
        ),

        "open_question": (
            "Ask a clear conceptual question. "
            "Provide a reference answer for assessment. "
            "Use an empty options list."
        )
    }

    return requirements[exercise_type]


def generate_exercise(
    profile: LearnerProfile,
    objective_id: str | None = None
) -> Exercise:
    """Generate a personalized Python exercise."""

    # 1. Identify the learning objective

    objective_id = objective_id or profile.current_objective

    if objective_id is None:
        raise ValueError("No learning objective selected.")

    objective = get_objective_by_id(objective_id)

    difficulty = profile.current_difficulty

    exercise_type = select_exercise_type(difficulty)

    # 2. Retrieve mastery information

    record = profile.mastery.get(objective_id)

    mastery_score = "Not evaluated"

    if record and record.score is not None:
        mastery_score = f"{record.score * 100:.0f}%"

    # 3. Identify learner misconceptions

    misconceptions = []

    if record:

        for mistake_id, count in sorted(
            record.misconceptions.items(),
            key=lambda item: item[1],
            reverse=True
        ):

            if mistake_id in objective.common_mistakes:

                description = objective.common_mistakes[
                    mistake_id
                ]

                misconceptions.append(
                    f"{description} (observed {count} times)"
                )

    misconceptions_text = (
        "\n".join(misconceptions)
        if misconceptions
        else "No specific misconception identified."
    )

    allowed_misconceptions = "\n".join(
        f"{key}: {value}"
        for key, value in objective.common_mistakes.items()
    )

    # 4. Retrieve relevant learning materials

    documents = retrieve_learning_context(
        profile,
        objective_id
    )

    if not documents:
        raise ValueError(
            f"No learning materials found for {objective_id}."
        )

    context = format_context(documents)

    # 5. Build the generation prompt

    prompt = EXERCISE_PROMPT.format(
        learner_level=profile.level,
        mastery_score=mastery_score,
        difficulty=difficulty,
        objective_id=objective.id,
        objective_title=objective.title,
        objective_description=objective.description,
        misconceptions=misconceptions_text,
        allowed_misconceptions=allowed_misconceptions,
        context=context,
        exercise_type=exercise_type,
        type_requirements=get_type_requirements(
            exercise_type
        )
    )

    # 6. Generate and validate the exercise
    schema = create_exercise_schema(
        allowed_ids=list(objective.common_mistakes.keys()),
        exercise_type=exercise_type
    )

    last_error = None

    for attempt in range(MAX_GENERATION_ATTEMPTS):

        try:

            content = generate_structured_response(
                prompt,
                schema
            )

            generated_data = content.model_dump(mode="json")

            mappings = generated_data.pop("misconceptions", [])

            misconceptions_dict = {}

            for mapping in mappings:

                wrong_answer = mapping["wrong_answer"]
                mistake_id = mapping["misconception_id"]

                # Reject mappings associated with the correct answer
                if wrong_answer == generated_data["expected_answer"]:
                    print(
                        "Guardrail: removed misconception "
                        "associated with the correct answer."
                    )
                    continue

                # Reject mappings associated with nonexistent options
                if wrong_answer not in generated_data["options"]:
                    print(
                        "Guardrail: removed misconception "
                        "associated with an invalid option."
                    )
                    continue

                # Reject unknown misconception IDs
                if mistake_id not in objective.common_mistakes:
                    print(
                        f"Guardrail: unknown misconception {mistake_id}."
                    )
                    continue

                # Reject duplicate mappings
                if wrong_answer in misconceptions_dict:
                    print("Guardrail: removed duplicate mapping.")
                    continue

                misconceptions_dict[wrong_answer] = mistake_id


            exercise = Exercise(
                objective_id=objective_id,
                difficulty=difficulty,
                exercise_type=exercise_type,
                misconceptions=misconceptions_dict,
                **generated_data
            )

            # Additional MCQ validation

            if exercise.exercise_type == "mcq":

                if len(exercise.options) != 3:
                    raise ValueError(
                        "Expected exactly three options."
                    )

            # Validate misconception mappings

            for wrong_answer, mistake_id in (
                exercise.misconceptions.items()
            ):

                if mistake_id not in objective.common_mistakes:
                    raise ValueError(
                        f"Unknown misconception: {mistake_id}"
                    )

                if wrong_answer == exercise.expected_answer:
                    raise ValueError(
                        "Correct answer cannot be a misconception."
                    )

                if exercise.exercise_type == "mcq":
                    if wrong_answer not in exercise.options:
                        raise ValueError(
                            "Misconception key is not a valid option."
                        )

            return exercise

        except (ValidationError, ValueError) as error:

            last_error = error

            print(
                f"Generation attempt {attempt + 1} failed: "
                f"{error}"
            )

            prompt += (
                "\n\nThe previous response was invalid. "
                f"Validation error: {error}. "
                "Generate a corrected exercise."
            )

    raise RuntimeError(
        "Unable to generate a valid exercise after "
        f"{MAX_GENERATION_ATTEMPTS} attempts."
    ) from last_error