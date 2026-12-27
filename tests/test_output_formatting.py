"""Regression cases for unambiguous multiline code-output shorthand.

Run from the project root: python -m tests.test_output_formatting
No LLM, RAG, database, or Streamlit required.
"""
from contextlib import redirect_stdout
from io import StringIO

from src.models.exercise import Exercise
from src.tools.answer_validator import assess_deterministic_answer


def output_exercise(code, expected, *, level=2, misconceptions=None):
    # Execute only the fixed, authored programs in this test file.
    out = StringIO()
    with redirect_stdout(out):
        exec(compile(code, "<trusted fixture>", "exec"), {})
    assert out.getvalue().rstrip("\n") == expected
    return Exercise(
        objective_id="FUNC_03", difficulty=level,
        exercise_type="code_output", question="Give the output in order.",
        code_snippet=code, expected_answer=expected,
        explanation=f"Output:\n{expected}\n\nRead the print statements in order.",
        misconceptions=misconceptions or {},
    )


def grades(exercise, good, bad):
    for answer in good:
        result = assess_deterministic_answer(exercise, answer)
        assert result.score == 1.0, (exercise.expected_answer, repr(answer), result)
        assert not result.misconceptions
    for answer in bad:
        result = assess_deterministic_answer(exercise, answer)
        assert result.score == 0.0, (exercise.expected_answer, repr(answer), result)
    return len(good) + len(bad)


def main():
    count = 0
    # Reproduction from the manual Level 2 validation.
    exercise = output_exercise(
        "def show():\n    print(27)\n    return 29\nresult = show()\nprint(result)",
        "27\n29", misconceptions={"27\n27": "print_return_confusion"},
    )
    count += grades(exercise,
                    ["27\n29", "27 29", "27\t29", " 27  29 ",
                     "27\r\n29", "27\n 29", "27  \n\t29"],
                    ["29 27", "29\n27", "27", "29", "27 27",
                     "2729", "27 29 30", "27, 29", "[27, 29]",
                     "27.0 29", "027 29", "27 29 because return", "27-29"])
    result = assess_deterministic_answer(exercise, "27 29")
    assert result.evaluation_method == "deterministic"
    assert result.student_answer == "27 29"
    assert "separate lines" in result.feedback
    assert "```text\n27\n29\n```" in result.feedback
    print("TEST 1 - REPORTED LEVEL 2 EXAMPLE AND CLEAR FEEDBACK: PASS")

    # Three or more lines, repeated values, signed integers, booleans and None.
    cases = [
        ("print(-3)\nprint(-3)\nprint(0)", "-3\n-3\n0",
         ["-3 -3 0", "-3\n-3 0", "-3  -3\t0"],
         ["-3 0 -3", "-3 0", "3 3 0"]),
        ("print(8)\nprint(None)", "8\nNone",
         ["8 None", "8\nNone"], ["8 none", "None 8", "8 0"]),
        ("print(True)\nprint(False)\nprint(12)", "True\nFalse\n12",
         ["True False 12", "True\nFalse 12"], ["False True 12", "true false 12", "1 0 12"]),
    ]
    for code, expected, good, bad in cases:
        count += grades(output_exercise(code, expected, level=3), good, bad)
    print("TEST 2 - SCALAR SEQUENCES AND LEVEL 3: PASS")

    # A list is one printed line, not a series of independent scalar outputs.
    for code, expected, good, bad in [
        ("print([1, 2])\nprint(3)", "[1, 2]\n3",
         ["[1,2]\n3", "[ 1 , 2 ] 3", "[1, 2] 3"],
         ["1 2 3", "[1,2,3]", "3 [1,2]", "[2,1] 3", "[1,2]3"]),
        ("print([])\nprint([-2, 0])", "[]\n[-2, 0]",
         ["[ ] [-2, 0]", "[]\n[-2,0]", "[]\t[-2,0]"],
         ["[-2,0]", "[][-2,0]", "[] [-2 0]", "[] [-2,0,1]"]),
    ]:
        count += grades(output_exercise(code, expected, level=3), good, bad)
    print("TEST 3 - LIST STRUCTURE AND OUTPUT BOUNDARIES: PASS")

    # Do not silently flatten arbitrary strings or change genuine single-line
    # outputs. Existing list whitespace and exact text behavior stays intact.
    for code, expected, good, bad in [
        ("print(27, 29)", "27 29", ["27 29"], ["27\n29", "27, 29", "[27,29]"]),
        ("print([27, 29])", "[27, 29]", ["[27, 29]", "[27,29]"], ["27 29", "27\n29"]),
        ("print('hello world')\nprint('again')", "hello world\nagain",
         ["hello world\nagain"], ["hello world again", "helloworld\nagain"]),
        ("print(27)\nprint(29, 30)", "27\n29 30",
         ["27\n29 30"], ["27 29 30", "27\n29\n30"]),
    ]:
        count += grades(output_exercise(code, expected), good, bad)
    print("TEST 4 - SINGLE-LINE AND ARBITRARY TEXT REMAIN STRICT: PASS")

    for answer in ["27 27", "27\n27", "27\t27"]:
        result = assess_deterministic_answer(exercise, answer)
        assert result.score == 0.0
        assert result.misconceptions == ["print_return_confusion"]
    assert assess_deterministic_answer(exercise, "29 27").misconceptions == []
    print("TEST 5 - MISCONCEPTIONS AND UNCHANGED NUMERIC SCORES: PASS")

    mcq = Exercise(objective_id="FUNC_03", difficulty=1, exercise_type="mcq",
                   question="Choose the output.", explanation="Two lines.",
                   options=["27\n29", "27 29", "29\n27"],
                   expected_answer="27\n29")
    count += grades(mcq, ["27\n29", "27\r\n29"], ["27 29", "29\n27"])
    tf = Exercise(objective_id="FUNC_03", difficulty=1, exercise_type="true_false",
                  question="Is the statement correct?", expected_answer="True",
                  explanation="Yes.")
    count += grades(tf, ["True", "true", " TRUE "], ["False", "1"])
    print("TEST 6 - MCQ AND TRUE/FALSE REGRESSION: PASS")
    print(f"Passed: 6/6 test groups; {count} scored answer cases.")


if __name__ == "__main__":
    main()
