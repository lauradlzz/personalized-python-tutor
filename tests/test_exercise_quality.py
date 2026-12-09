from unittest.mock import patch

from src.models.exercise import Exercise

from src.models.learner import (
    LearnerProfile,
    MasteryRecord
)

from src.tools.answer_validator import (
    assess_deterministic_answer
)

from src.guardrails.exercise_quality import (
    exercise_quality_issue,
    extract_range_signatures
)

from src.guardrails.recovery import (
    safe_generate_exercise
)


student = LearnerProfile(
    name="Test Student",
    level="beginner",
    current_objective="LOOPS_01",
    current_difficulty=1,
    diagnostic_completed=True
)

student.mastery["LOOPS_01"] = MasteryRecord(
    score=0.5,
    attempts=2,
    misconceptions={
        "range_upper_bound": 2
    }
)


LESSON = """
list(range(4))  # [0, 1, 2, 3]

list(range(2, 10, 3))  # [2, 5, 8]
"""


# ==========================================
# TEST 1 - ANSWER NORMALIZATION
# ==========================================

print("\nTEST 1 - ANSWER NORMALIZATION")

exercise = Exercise(
    objective_id="LOOPS_01",
    difficulty=2,
    exercise_type="code_output",
    question="What is the printed output?",
    code_snippet="print(list(range(4)))",
    expected_answer="[0, 1, 2, 3]",
    explanation="The stop value is excluded."
)

assert assess_deterministic_answer(
    exercise,
    "[0,1,2,3]"
).score == 1.0

assert assess_deterministic_answer(
    exercise,
    "[ 0, 1, 2, 3 ]"
).score == 1.0

assert assess_deterministic_answer(
    exercise,
    "[0,1,2]"
).score == 0.0

assert assess_deterministic_answer(
    exercise,
    "[3,2,1,0]"
).score == 0.0

print("Status: PASS")


# ==========================================
# TEST 2 - MISSING CODE
# ==========================================

print("\nTEST 2 - MISSING CODE")

incomplete_exercise = Exercise(
    objective_id="LOOPS_01",
    difficulty=1,
    exercise_type="mcq",
    question="What is the output of the following code?",
    options=[
        "[-1, 0, 1, 2]",
        "[0, 1, 2, 3]",
        "[1, 2, 3, 4]"
    ],
    expected_answer="[0, 1, 2, 3]",
    explanation="The stop value is excluded."
)

assert exercise_quality_issue(
    incomplete_exercise
) is not None

print("Status: PASS")


# ==========================================
# TEST 3 - DUPLICATE LESSON EXAMPLE
# ==========================================

print("\nTEST 3 - DUPLICATE LESSON EXAMPLE")

duplicate_exercise = Exercise(
    objective_id="LOOPS_01",
    difficulty=1,
    exercise_type="mcq",
    question="What values does range(0, 4, 1) generate?",
    options=[
        "[0, 1, 2, 3]",
        "[0, 1, 2, 3, 4]",
        "[1, 2, 3, 4]"
    ],
    expected_answer="[0, 1, 2, 3]",
    explanation="The stop value is excluded."
)

assert exercise_quality_issue(
    duplicate_exercise,
    lesson_text=LESSON
) is not None

print("Status: PASS")


# ==========================================
# TEST 4 - HYBRID GENERATION ROUTING
# ==========================================

print("\nTEST 4 - HYBRID GENERATION ROUTING")

with patch(
    "src.guardrails.recovery.generate_exercise"
) as legacy_generator:

    new_exercise, metadata = safe_generate_exercise(
        student,
        lesson_text=LESSON
    )

    legacy_generator.assert_not_called()

assert metadata["generation_method"] == "hybrid"

assert metadata["fallback_used"] is False

assert metadata["llm_called"] is False

assert metadata["answer_computed_by"] == "python"

assert exercise_quality_issue(
    new_exercise,
    lesson_text=LESSON
) is None

print(f"New question: {new_exercise.question}")

print(f"Expected answer: {new_exercise.expected_answer}")

print("Status: PASS")


# ==========================================
# TEST 5 - PREVIOUS EXERCISE REPETITION
# ==========================================

print("\nTEST 5 - PREVIOUS EXERCISE REPETITION")

next_exercise, metadata = safe_generate_exercise(
    student,
    previous_question=new_exercise.question,
    previous_code=new_exercise.code_snippet or "",
    lesson_text=LESSON
)

assert extract_range_signatures(
    next_exercise.question
).isdisjoint(
    extract_range_signatures(
        new_exercise.question
    )
)

print(f"Previous: {new_exercise.question}")

print(f"New: {next_exercise.question}")

print("Status: PASS")


# ==========================================
# TEST 6 - DIFFICULTY PRESERVATION
# ==========================================

print("\nTEST 6 - DIFFICULTY PRESERVATION")

student.current_difficulty = 2

medium_exercise, metadata = safe_generate_exercise(
    student,
    lesson_text=LESSON
)

assert medium_exercise.difficulty == 2

assert medium_exercise.exercise_type == "code_output"

assert medium_exercise.code_snippet

assert metadata["actual_difficulty"] == 2

assert metadata["fallback_used"] is False

print(medium_exercise.code_snippet)

print("Status: PASS")


print("\nAll 6 exercise quality tests passed!")