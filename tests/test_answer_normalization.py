from src.models.exercise import Exercise
from src.models.learner import LearnerProfile
from src.skills.assessment import assess_answer


student = LearnerProfile(
    name="Student A"
)


exercise = Exercise(
    objective_id="LOOPS_01",
    difficulty=1,
    exercise_type="mcq",
    question="What values does range(5) generate?",
    options=[
        " [0, 1, 2, 3, 4]",
        " [0, 1, 2, 3, 4, 5]",
        " [1, 2, 3, 4, 5]"
    ],
    expected_answer=" [0, 1, 2, 3, 4]",
    explanation="The stop value of range() is excluded.",
    misconceptions={
        " [0, 1, 2, 3, 4, 5]": "range_upper_bound",
        " [1, 2, 3, 4, 5]": "range_start"
    }
)


scenarios = [
    (
        "Correct answer without extra spaces",
        "[0, 1, 2, 3, 4]",
        1.0,
        []
    ),
    (
        "Correct answer with extra spaces",
        "   [0, 1, 2, 3, 4]   ",
        1.0,
        []
    ),
    (
        "Incorrect answer with misconception",
        "[0, 1, 2, 3, 4, 5]",
        0.0,
        ["range_upper_bound"]
    ),
    (
        "Incorrect answer with extra spaces",
        "   [1, 2, 3, 4, 5]   ",
        0.0,
        ["range_start"]
    )
]


for name, answer, expected_score, expected_mistakes in scenarios:

    print("\n" + "=" * 50)
    print(f"TEST: {name}")
    print("=" * 50)

    result = assess_answer(
        student,
        exercise,
        answer
    )

    print(f"Score: {result.score}")
    print(f"Misconceptions: {result.misconceptions}")

    assert result.score == expected_score

    assert result.misconceptions == expected_mistakes

    print("Status: PASS")


print("\nAll normalization tests passed!")