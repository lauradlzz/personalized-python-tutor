import time

from src.models.learner import (
    LearnerProfile,
    MasteryRecord
)

from src.skills.exercise import generate_exercise


student = LearnerProfile(
    name="Student A",
    level="beginner",
    current_objective="LOOPS_01",
    current_difficulty=1,
    diagnostic_completed=True
)


student.mastery["LOOPS_01"] = MasteryRecord(
    score=0.3,
    attempts=5,
    correct_answers=2,
    misconceptions={
        "range_upper_bound": 3
    }
)


print("--- Learner profile ---")

print(f"Name: {student.name}")
print(f"Level: {student.level}")
print(f"Objective: {student.current_objective}")
print(f"Difficulty: {student.current_difficulty}")
print("Misconception: range_upper_bound")


print("\n--- Generating personalized exercise ---")

start = time.perf_counter()

exercise = generate_exercise(student)

elapsed = time.perf_counter() - start


print("\n--- Generated exercise ---")

print(exercise.model_dump_json(indent=4))


print("\n--- Student view ---")

print(exercise.question)

if exercise.code_snippet:
    print(exercise.code_snippet)

for index, option in enumerate(
    exercise.options,
    start=1
):
    print(f"{index}. {option}")


print("\n--- Teacher view ---")

print(f"Expected answer: {exercise.expected_answer}")
print(f"Explanation: {exercise.explanation}")
print(f"Misconceptions: {exercise.misconceptions}")


print("\n--- Performance ---")

print(f"Execution time: {elapsed:.2f} seconds")


# Basic validation tests

assert exercise.objective_id == "LOOPS_01"

assert exercise.difficulty == 1

assert exercise.exercise_type == "mcq"

assert len(exercise.options) == 3

assert exercise.expected_answer in exercise.options

assert len(exercise.explanation) > 0

print("\nAll exercise generation tests passed!")