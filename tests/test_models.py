from src.models.learner import LearnerProfile, MasteryRecord
from src.models.objective import LearningObjective


# Create a learning objective
objective = LearningObjective(
    id="LOOPS_01",
    chapter="loops",
    title="Understand range()",
    description="Understand start, stop and step.",
    common_mistakes={
        "range_upper_bound": "Including the upper bound"
    }
)

# Create a learner profile
student = LearnerProfile(
    name="Student A"
)

# Add mastery information
student.mastery[objective.id] = MasteryRecord(
    score=0.3,
    attempts=5,
    correct_answers=2,
    misconceptions={
        "range_upper_bound": 3
    }
)

student.current_objective = objective.id

# Display results
print("--- Learning objective ---")
print(objective.model_dump_json(indent=4))

print("\n--- Learner profile ---")
print(student.model_dump_json(indent=4))