from src.models.learner import LearnerProfile
from src.skills.diagnostic import run_diagnostic
from src.tools.data_loader import load_diagnostic_questions


# Create a learner
student = LearnerProfile(
    name="Student A"
)

# Simulate diagnostic answers
answers = {
    "DIAG_01": "0, 1, 2, 3, 4",
    "DIAG_02": "2, 5, 8",
    "DIAG_03": "0, 1, 2",
    "DIAG_04": "Set total = 0 inside the loop before total += x",
    "DIAG_05": "When its condition becomes false",
    "DIAG_06": "It prints 0 forever",
    "DIAG_07": "Stops the nearest enclosing loop",
    "DIAG_08": "0, 1",
    "DIAG_09": "hello()",
    "DIAG_10": "Nothing is printed",
    "DIAG_11": "A parameter",
    "DIAG_12": "5",
    "DIAG_13": "Display a value on the screen",
    "DIAG_14": "None",
    "DIAG_15": "It raises a NameError",
    "DIAG_16": "5"
}

for q in load_diagnostic_questions():
    answers.setdefault(q.exercise_id, q.expected_answer)

# Run diagnostic
student, assessments = run_diagnostic(
    student,
    answers
)

print("--- Diagnostic results ---")

for assessment in assessments:

    status = (
        "Correct"
        if assessment.is_correct
        else "Incorrect"
    )

    print(
        f"{assessment.exercise_id}: "
        f"{status}"
    )


print("\n--- Mastery scores ---")

for objective_id, record in student.mastery.items():

    print(
        f"{objective_id}: "
        f"{record.score * 100:.0f}%"
    )


print("\n--- Identified misconceptions ---")

for objective_id, record in student.mastery.items():

    for mistake, count in record.misconceptions.items():

        print(
            f"{objective_id}: "
            f"{mistake} ({count})"
        )


print("\n--- Learner summary ---")

print(f"Name: {student.name}")
print(f"Level: {student.level}")
print(f"Current objective: {student.current_objective}")
print(f"Difficulty: {student.current_difficulty}")
print(f"Diagnostic completed: {student.diagnostic_completed}")


# Verify expected results
assert len(assessments) == len(load_diagnostic_questions())

assert student.level == "intermediate"

assert student.mastery["LOOPS_01"].score == 0.5

assert student.mastery["LOOPS_02"].score == 0.0

assert student.mastery["LOOPS_03"].score == 1.0

assert student.current_objective == "LOOPS_01"

assert student.diagnostic_completed is True

print("\nAll diagnostic tests passed!")