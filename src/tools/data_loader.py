import json
from pathlib import Path
from src.models.exercise import Exercise
from src.models.objective import LearningObjective


# Absolute path to the project root
PROJECT_ROOT = Path(__file__).resolve().parents[2]

DATA_DIR = PROJECT_ROOT / "data"


def load_learning_objectives() -> list[LearningObjective]:
    """Load and validate all learning objectives."""

    file_path = DATA_DIR / "learning_objectives.json"

    with open(file_path, "r", encoding="utf-8") as file:
        data = json.load(file)

    extra = DATA_DIR / "conditions_objectives.json"
    if extra.exists():
        data += json.loads(extra.read_text(encoding="utf-8"))

    objectives = [
        LearningObjective.model_validate(item)
        for item in data
    ]

    objective_ids = [obj.id for obj in objectives]

    if len(objective_ids) != len(set(objective_ids)):
        raise ValueError("Duplicate learning objective IDs.")

    for objective in objectives:
        for prerequisite in objective.prerequisites:
            if prerequisite not in objective_ids:
                raise ValueError(
                    f"Unknown prerequisite: {prerequisite}"
                )

            if prerequisite == objective.id:
                raise ValueError(
                    f"An objective cannot depend on itself: {objective.id}"
                )

    return objectives


def get_objective_by_id(
    objective_id: str
) -> LearningObjective:
    """Retrieve a learning objective by its ID."""

    objectives = load_learning_objectives()

    for objective in objectives:
        if objective.id == objective_id:
            return objective

    raise ValueError(
        f"Unknown learning objective: {objective_id}"
    )


def get_objectives_by_chapter(
    chapter: str
) -> list[LearningObjective]:
    """Retrieve all objectives belonging to a chapter."""

    objectives = load_learning_objectives()

    return [
        objective
        for objective in objectives
        if objective.chapter == chapter
    ]
    
def load_diagnostic_questions() -> list[Exercise]:
    """Load and validate diagnostic questions."""

    file_path = DATA_DIR / "diagnostic_questions.json"

    with open(file_path, "r", encoding="utf-8") as file:
        data = json.load(file)

    extra = DATA_DIR / "conditions_diagnostic.json"
    if extra.exists():
        data += json.loads(extra.read_text(encoding="utf-8"))

    questions = [
        Exercise.model_validate(item)
        for item in data
    ]

    objectives = {
        objective.id: objective
        for objective in load_learning_objectives()
    }

    question_ids = [
        question.exercise_id
        for question in questions
    ]

    if len(question_ids) != len(set(question_ids)):
        raise ValueError("Duplicate diagnostic question IDs.")

    for question in questions:

        if question.objective_id not in objectives:
            raise ValueError(
                f"Unknown objective: {question.objective_id}"
            )

        objective = objectives[question.objective_id]

        for wrong_answer, mistake_id in question.misconceptions.items():

            if wrong_answer not in question.options:
                raise ValueError(
                    f"Invalid misconception answer: {wrong_answer}"
                )

            if wrong_answer == question.expected_answer:
                raise ValueError(
                    "A correct answer cannot be a misconception."
                )

            if mistake_id not in objective.common_mistakes:
                raise ValueError(
                    f"Unknown misconception: {mistake_id}"
                )

    return questions


def get_diagnostic_questions_by_objective(
    objective_id: str
) -> list[Exercise]:
    """Retrieve diagnostic questions for a learning objective."""

    get_objective_by_id(objective_id)

    questions = load_diagnostic_questions()

    return [
        question
        for question in questions
        if question.objective_id == objective_id
    ]