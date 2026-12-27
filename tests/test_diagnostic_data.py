from src.tools.data_loader import (
    load_diagnostic_questions,
    load_learning_objectives,
    get_diagnostic_questions_by_objective
)


questions = load_diagnostic_questions()

print("--- Diagnostic questions ---")
print(f"Total questions: {len(questions)}")

for question in questions:
    print(
        f"{question.exercise_id} | "
        f"{question.objective_id} | "
        f"Difficulty: {question.difficulty}"
    )


print("\n--- Questions per objective ---")

for objective in load_learning_objectives():

    objective_questions = get_diagnostic_questions_by_objective(
        objective.id
    )

    print(
        f"{objective.id}: "
        f"{len(objective_questions)} questions"
    )


print("\n--- Example question ---")

print(questions[0].model_dump_json(indent=4))


# Basic tests
assert len(questions) == 2*len(load_learning_objectives())

for objective in load_learning_objectives():
    assert len(
        get_diagnostic_questions_by_objective(objective.id)
    ) == 2

print("\nAll diagnostic data tests passed!")