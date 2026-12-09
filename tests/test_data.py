from src.tools.data_loader import (
    load_learning_objectives,
    get_objective_by_id,
    get_objectives_by_chapter
)


objectives = load_learning_objectives()

print("--- All objectives ---")
print(f"Total objectives: {len(objectives)}")

for objective in objectives:
    print(f"{objective.id}: {objective.title}")


print("\n--- Specific objective ---")

objective = get_objective_by_id("FUNC_03")

print(objective.model_dump_json(indent=4))


print("\n--- Loops chapter ---")

loops = get_objectives_by_chapter("loops")

for objective in loops:
    print(f"{objective.id}: {objective.title}")