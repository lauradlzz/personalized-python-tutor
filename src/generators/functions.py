"""Trusted templates for the four Functions learning objectives.

The planner selects a focus; Python constructs the code and reference answer.
No LLM-generated or learner-provided code is executed.
"""
from dataclasses import dataclass

from src.models.exercise import Exercise
from src.models.learner import LearnerProfile
from src.guardrails.exercise_quality import exercise_quality_issue
from src.generators.planner import ExercisePlan, generate_plan
from src.generators.history import seen_programs, normalize_code, get_history
from src.generators.function_families import (choose_function_family, infer_function_family,
    build_diverse_function_exercise)


FUNCTION_FOCUSES = {
    "FUNC_01": ("function_call", "function_parentheses", "function_indentation"),
    "FUNC_02": ("parameter_argument", "argument_order", "argument_count"),
    "FUNC_03": ("print_return_confusion", "return_execution", "implicit_none"),
    "FUNC_04": ("local_global", "local_access", "global_modification"),
}


@dataclass(frozen=True)
class FunctionExample:
    code: str
    output: str
    wrong: tuple[tuple[str, str | None], tuple[str, str | None]]
    reason: str
    open_question: str
    exception: bool = False


def make_function_example(focus: str, n: int, difficulty: int) -> FunctionExample:
    """Produce a fixed program and a reference result from trusted parameters."""
    calls = 1 if difficulty == 1 else 2
    if focus == "function_call":
        code = (f"items = []\ndef add_item():\n    items.append({n})\n"
                + "add_item()\n" * calls + "print(items)")
        return FunctionExample(code, str([n] * calls),
            (("[]", focus), (str([n] * (calls + 1)), focus)),
            f"Defining a function does not execute its body. The {calls} explicit call(s) append {n} once per call.",
            "Give the output and explain when the function body executes.")

    if focus == "function_parentheses":
        code = (f"items = []\ndef add_item():\n    items.append({n})\n"
                "action = add_item\n" + ("action()\n" if difficulty >= 2 else "")
                + "action\nprint(items)")
        values = [n] if difficulty >= 2 else []
        return FunctionExample(code, str(values),
            ((str(values + [n]), focus), (str(values + [n, n]), focus)),
            "A bare function name refers to the function object; parentheses call it. Assigning a function to another name does not execute it.",
            "Give the output and explain the difference between action and action().")

    if focus == "function_indentation":
        code = (f"items = []\ndef add_item():\n    items.append({n})\n"
                f"items.append({n + 1})\n" + "add_item()\n" * calls + "print(items)")
        values = [n + 1] + [n] * calls
        return FunctionExample(code, str(values),
            ((str([n, n + 1] * calls), focus), (str([n] * calls), None)),
            "The indented append belongs to the function and runs when called. The unindented append runs before any call.",
            "Give the output and explain which append belongs to the function body.")

    if focus == "parameter_argument":
        argument = n + (2 if difficulty == 1 else 4)
        code = ("def double(value):\n    return value * 2\n"
                f"number = {n}\nprint(double(number + {argument - n}))")
        return FunctionExample(code, str(argument * 2),
            ((str(n * 2), focus), (str(argument), None)),
            f"value is the parameter in the definition. The expression number + {argument - n} evaluates to {argument}, the argument passed to it. The function doubles that argument.",
            "Give the output, identify the parameter and argument, and explain how the value is passed.")

    if focus == "argument_order":
        other = n + (3 if difficulty == 1 else 5)
        code = ("def subtract(first, second):\n    return first - second\n"
                f"print(subtract({n}, {other}))")
        return FunctionExample(code, str(n - other),
            ((str(other - n), focus), (str(n + other), None)),
            f"Positional arguments bind in order: first = {n}, second = {other}. Subtracting the second from the first gives {n - other}.",
            "Give the output and explain how positional arguments bind to the parameters.")

    if focus == "argument_count":
        args = str(n) if n % 2 == 0 else f"{n}, {n + 1}, {n + 2}"
        code = ("def add(first, second):\n    return first + second\n"
                f"print(add({args}))")
        count = 1 if n % 2 == 0 else 3
        return FunctionExample(code, "TypeError",
            ((str(2 * n + 1), focus), ("None", None)),
            f"add requires exactly two positional arguments, but this call supplies {count}. Python raises TypeError before entering the function body.",
            "Identify the exception class and explain why the supplied arguments do not match the parameters.", True)

    if focus == "print_return_confusion":
        # Two distinct print operations. The returned value is not the first printed value.
        code = (f"def show():\n    print({n})\n"
                + (f"    return {n + 2}\n" if difficulty >= 2 else "")
                + "result = show()\nprint(result)")
        returned = str(n + 2) if difficulty >= 2 else "None"
        output = f"{n}\n{returned}"
        return FunctionExample(code, output,
            ((f"{n}\n{n}", focus), (returned, focus)),
            f"The first print displays {n}. The call {'returns ' + returned if difficulty >= 2 else 'implicitly returns None'}, so the second print displays {returned} on a separate line.",
            "Give both output lines in order and explain the difference between printing and returning.")

    if focus == "return_execution":
        code = (f"def choose():\n    return {n}\n    print({n + 1})\n"
                f"    return {n + 2}\nprint(choose())")
        return FunctionExample(code, str(n),
            ((f"{n + 1}\n{n + 2}", focus), (str(n + 2), focus)),
            "The first return immediately ends the function. Neither the later print nor the later return executes.",
            "Give the output and explain why the statements after the first return do not execute.")

    if focus == "implicit_none":
        code = (f"def calculate():\n    value = {n}\n"
                + ("    value += 2\n" if difficulty >= 2 else "")
                + "result = calculate()\nprint(result)")
        value = n + (2 if difficulty >= 2 else 0)
        return FunctionExample(code, "None",
            ((str(value), focus), ("0", focus)),
            "Assigning a local variable does not return it. A function that reaches its end without an explicit return returns None.",
            "Give the output and explain why assigning value does not return it to the caller.")

    if focus == "local_global":
        local = n + (4 if difficulty == 1 else 7)
        code = (f"x = {n}\ndef read_local():\n    x = {local}\n    return x\n"
                "print([read_local(), x])")
        return FunctionExample(code, str([local, n]),
            ((str([local, local]), focus), (str([n, n]), focus)),
            f"The function has a separate local x equal to {local}. Outside it, the global x remains {n}.",
            "Give the output and identify which x is local and which is global.")

    if focus == "local_access":
        code = (f"def setup():\n    local_value = {n}\n"
                + ("    return local_value\n" if difficulty >= 2 else "")
                + "setup()\nprint(local_value)")
        return FunctionExample(code, "NameError",
            ((str(n), focus), ("None", None)),
            "local_value exists only in the function's local scope. Calling the function does not create that name in the global scope, even if it returns a value.",
            "Identify the exception class and explain why local_value cannot be accessed outside setup().", True)

    if focus == "global_modification":
        # Alternate a local assignment and an explicit global assignment.
        use_global = n % 2 == 0
        new_value = n + (5 if difficulty == 1 else 8)
        code = (f"x = {n}\ndef update():\n"
                + ("    global x\n" if use_global else "")
                + f"    x = {new_value}\nupdate()\nprint(x)")
        answer = new_value if use_global else n
        wrong = n if use_global else new_value
        reason = ("The global declaration makes the assignment modify the global x."
                  if use_global else "Without global, assignment inside the function creates a local x, leaving the global x unchanged.")
        return FunctionExample(code, str(answer), ((str(wrong), focus), ("None", None)),
            reason, "Give the output and explain whether the function changes the global x and why.")

    raise ValueError(f"Unsupported function focus: {focus}")


def build_function_exercise(
    profile: LearnerProfile, plan: ExercisePlan, lesson_text: str = "",
    previous_question: str = "", previous_code: str = "",
    *, family_override: str | None = None,
) -> Exercise:
    """Build a complete exercise, avoiding exact lesson and previous code."""
    objective = profile.current_objective
    if objective not in FUNCTION_FOCUSES or plan.focus not in FUNCTION_FOCUSES[objective]:
        raise ValueError("Unsupported objective or pedagogical focus.")
    difficulty = profile.current_difficulty
    record = profile.mastery.get(objective)
    attempts = record.attempts if record else 0

    forbidden_programs = seen_programs(profile)
    family = family_override or choose_function_family(profile)
    claim_true = sum(entry.difficulty == difficulty and
        infer_function_family(entry.question, entry.difficulty) == "claim_check"
        for entry in get_history(profile)) % 2 == 0
    for offset in range(40):
        n = 3 + (plan.variant + attempts + offset) % 40
        example = make_function_example(plan.focus, n, difficulty)
        answer = example.output
        label = "Exception" if example.exception else "Output"
        explanation = f"{label}:\n{answer}\n\n{example.reason}"
        options = [answer, *[value for value, _ in example.wrong]]
        if len(set(options)) != 3:
            raise RuntimeError("Template has duplicate answer options.")
        misconceptions = {value: focus for value, focus in example.wrong if focus is not None}
        if difficulty in (1, 2):
            question = ("What happens when the following code runs? If an error occurs, identify the exception class."
                        if example.exception else "What is the output of the following code?")
            if "\n" in answer:
                question += " Give each output line in order."
            expected = answer
            if difficulty == 1:
                rotation = attempts % 3
                options = options[rotation:] + options[:rotation]
                kind = "mcq"
            else:
                options = []
                kind = "code_output"
        else:
            question = example.open_question
            expected = explanation
            kind = "open_question"
            options = []
            misconceptions = {}
        exercise = Exercise(objective_id=objective, difficulty=difficulty,
            exercise_type=kind, question=question, code_snippet=example.code,
            options=options, expected_answer=expected, explanation=explanation,
            misconceptions=misconceptions)
        if family not in ("output_prediction", "code_reasoning"):
            exercise = build_diverse_function_exercise(objective=objective, difficulty=difficulty,
                focus=plan.focus, family=family, example=example, n=n, attempts=attempts,
                claim_true=claim_true)
        code = exercise.code_snippet or ""
        if normalize_code(code) in forbidden_programs:
            continue
        if code.strip() == previous_code.strip():
            continue
        issue = exercise_quality_issue(exercise, lesson_text=lesson_text,
            previous_question=previous_question, previous_code=previous_code)
        if issue is None:
            return exercise
    raise RuntimeError("No fresh function exercise could be generated.")


def generate_hybrid_function_exercise(
    profile: LearnerProfile, lesson_text: str = "", previous_question: str = "",
    previous_code: str = "",
) -> tuple[Exercise, dict]:
    if profile.current_objective not in FUNCTION_FOCUSES:
        raise ValueError("This generator supports FUNC_01 through FUNC_04.")
    plan, metadata = generate_plan(profile)
    exercise = build_function_exercise(profile, plan, lesson_text, previous_question, previous_code)
    return exercise, {
        **metadata,
        "generation_method": "hybrid",
        "focus": plan.focus,
        "variant": plan.variant,
        "exercise_family": infer_function_family(exercise.question, exercise.difficulty),
        "answer_computed_by": "python",
        "quality_check": "passed",
    }
