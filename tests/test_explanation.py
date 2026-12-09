from src.models.learner import (
    LearnerProfile,
    MasteryRecord
)

from src.skills.explanation import generate_explanation


# Create a learner profile

student = LearnerProfile(
    name="Student A",
    level="beginner",
    current_objective="LOOPS_01",
    current_difficulty=1,
    diagnostic_completed=True
)


# Simulate a known difficulty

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
print("Mastery: 30%")
print("Misconception: range_upper_bound")


print("\n--- Generating personalized explanation ---\n")

result = generate_explanation(student)

print(result.explanation)


print("\n--- Trace information ---")

print(f"Model: {result.model_name}")
print(f"Objective: {result.objective_id}")
print(f"Sources: {result.sources}")
print(f"Retrieved chunks: {result.retrieved_chunks}")

print(
    f"Targeted misconceptions: "
    f"{result.targeted_misconceptions}"
)


print("\n--- Performance ---")

print(f"Retrieval time: {result.retrieval_time:.2f} s")
print(f"Generation time: {result.generation_time:.2f} s")

total_time = (
    result.retrieval_time + result.generation_time
)

print(f"Combined time: {total_time:.2f} s")


# Basic validation tests

assert result.objective_id == "LOOPS_01"

assert result.learner_level == "beginner"

assert result.difficulty == 1

assert "range_upper_bound" in result.targeted_misconceptions

assert "LOOPS_01.md" in result.sources

assert len(result.retrieved_chunks) > 0

assert len(result.explanation.strip()) > 0

print("\nAll explanation tests passed!")