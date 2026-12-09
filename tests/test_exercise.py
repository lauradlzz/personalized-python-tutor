from src.models.exercise import Exercise
from src.models.assessment import AssessmentResult


# Create an exercise
exercise = Exercise(
    objective_id="LOOPS_01",
    difficulty=1,
    exercise_type="mcq",
    question="What values does range(3) generate?",
    options=[
        "1, 2, 3",
        "0, 1, 2",
        "0, 1, 2, 3"
    ],
    expected_answer="0, 1, 2",
    explanation=(
        "range(3) starts at 0 and excludes "
        "the upper bound."
    ),
    misconceptions={
        "1, 2, 3": "range_start",
        "0, 1, 2, 3": "range_upper_bound"
    }
)

# Simulate an incorrect student answer
assessment = AssessmentResult(
    exercise_id=exercise.exercise_id,
    objective_id=exercise.objective_id,
    student_answer="0, 1, 2, 3",
    score=0.0,
    feedback=(
        "Remember that the upper bound "
        "of range() is excluded."
    ),
    misconceptions=["range_upper_bound"],
    evaluation_method="deterministic"
)

print("--- Exercise ---")
print(exercise.model_dump_json(indent=4))

print("\n--- Assessment ---")
print(assessment.model_dump_json(indent=4))

print("\nCorrect answer:", assessment.is_correct)