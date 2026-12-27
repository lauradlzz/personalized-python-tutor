"""Trusted templates for for, while, break and continue exercises.

The LLM never supplies executable code or reference answers here.
"""
from dataclasses import dataclass
from typing import Any

from src.models.exercise import Exercise
from src.models.learner import LearnerProfile
from src.guardrails.exercise_quality import exercise_quality_issue
from src.generators.planner import ExercisePlan, generate_plan
from src.generators.history import seen_programs, normalize_code, get_history
from src.generators.loop_families import (choose_loop_family, infer_loop_family, build_diverse_loop_exercise)


LOOP_FOCUSES = {
    "LOOPS_02": ("for_iteration", "for_indentation", "for_accumulator"),
    "LOOPS_03": ("while_infinite", "while_condition", "while_initialization"),
    "LOOPS_04": ("break_continue_confusion", "break_scope"),
}


@dataclass(frozen=True)
class Example:
    code: str
    output: Any
    wrong: tuple[tuple[Any, str | None], tuple[Any, str | None]]
    reason: str
    open_question: str


def make_example(focus: str, n: int, difficulty: int) -> Example:
    """Build a complete program and calculate its reference output."""
    numbers = [n, n + 2, n + 5]
    if difficulty >= 2:
        numbers.append(n + 7)

    if focus == "for_iteration":
        code = (f"result = []\nfor value in {numbers}:\n"
                "    result.append(value)\nprint(result)")
        return Example(code, numbers,
            ((list(range(len(numbers))), focus), ([numbers[-1]], None)),
            "A for loop over a list visits its values, not its indices.",
            "Give the output and explain what value receives on each iteration.")

    if focus == "for_indentation":
        bonus = 3
        total = sum(numbers)
        code = (f"total = 0\nfor value in {numbers}:\n"
                f"    total += value\ntotal += {bonus}\nprint(total)")
        return Example(code, total + bonus,
            ((total + bonus * len(numbers), focus), (total, None)),
            f"The indented addition runs {len(numbers)} times. The addition of "
            f"{bonus} outside the loop runs only once.",
            "Give the output and explain how indentation controls the number of additions.")

    if focus == "for_accumulator":
        code = (f"total = 0\nfor value in {numbers}:\n"
                "    total += value\nprint(total)")
        return Example(code, sum(numbers),
            ((numbers[-1], focus), (sum(numbers) + numbers[0], None)),
            "Initializing total before the loop preserves the running sum. "
            "Resetting it inside the loop would leave only the final value.",
            "Give the output and explain why total is initialized before the loop.")

    if focus in LOOP_FOCUSES["LOOPS_03"]:
        start = n
        step = 1 if difficulty == 1 else 2
        stop = start + step * 3
        values = list(range(start, stop, step))
        code = (f"result = []\ni = {start}\nwhile i < {stop}:\n"
                f"    result.append(i)\n    i += {step}\nprint(result)")
        if focus == "while_infinite":
            wrong = (("The loop never stops", focus), (values + [stop], None))
            reason = (f"i increases by {step} each iteration. When i reaches "
                      f"{stop}, the condition becomes false and the loop stops.")
            question = "Give the output and explain why the update of i prevents an infinite loop here."
        elif focus == "while_condition":
            wrong = ((values + [stop], focus), (values[:-1], focus))
            reason = f"The condition i < {stop} is checked before each iteration, so {stop} is excluded."
            question = "Give the output and explain when the while condition becomes false."
        else:
            wrong = ((list(range(0, stop, step)), focus),
                     (list(range(1, stop, step)), focus))
            reason = f"i is initialized to {start}, so the first iteration uses {start}, not zero or one."
            question = "Give the output and explain how the initialization of i affects the sequence."
        return Example(code, values, wrong, reason, question)

    if focus == "break_continue_confusion":
        marker = numbers[1]
        # Alternate break and continue rather than testing only one instruction.
        keyword = "continue" if n % 2 == 0 else "break"
        skipped = [value for value in numbers if value != marker]
        stopped = numbers[:1]
        result = skipped if keyword == "continue" else stopped
        other = stopped if keyword == "continue" else skipped
        code = (f"result = []\nfor value in {numbers}:\n"
                f"    if value == {marker}:\n        {keyword}\n"
                "    result.append(value)\nprint(result)")
        reason = (f"At {marker}, continue skips only that iteration. The other values are appended."
                  if keyword == "continue" else
                  f"At {marker}, break exits the loop immediately. No later value is appended.")
        return Example(code, result, ((other, focus), (numbers, None)), reason,
            f"Give the output and explain what {keyword} does, compared with "
            f"{'break' if keyword == 'continue' else 'continue'}.")

    if focus == "break_scope":
        marker = numbers[1]
        after = n + 10
        code = (f"result = []\nfor value in {numbers}:\n"
                f"    if value == {marker}:\n        break\n"
                f"    result.append(value)\nresult.append({after})\nprint(result)")
        return Example(code, [numbers[0], after],
            (("No output", focus), (numbers + [after], None)),
            f"break exits the loop, not the program. The append of {after} and print still run.",
            "Give the output and explain why the statements after the loop still execute.")

    raise ValueError(f"Unsupported loop focus: {focus}")


def build_loop_exercise(
    profile: LearnerProfile, plan: ExercisePlan, lesson_text: str = "",
    previous_question: str = "", previous_code: str = "",
    *, family_override: str | None = None,
) -> Exercise:
    """Build a fresh exercise without asking the LLM to compute its answer."""
    objective = profile.current_objective
    if objective not in LOOP_FOCUSES or plan.focus not in LOOP_FOCUSES[objective]:
        raise ValueError("Unsupported objective or pedagogical focus.")
    difficulty = profile.current_difficulty
    record = profile.mastery.get(objective)
    attempts = record.attempts if record else 0

    forbidden_programs = seen_programs(profile)
    family = family_override or choose_loop_family(profile)
    claim_true = sum(entry.difficulty == difficulty and
        infer_loop_family(entry.question, entry.difficulty) == "claim_check"
        for entry in get_history(profile)) % 2 == 0
    for offset in range(40):
        n = 3 + (plan.variant + attempts + offset) % 40
        example = make_example(plan.focus, n, difficulty)
        answer = str(example.output)
        explanation = f"Output: {answer}\n\n{example.reason}"
        wrong = [(str(value), misconception) for value, misconception in example.wrong]
        options = [answer, *[value for value, _ in wrong]]
        if len(set(options)) != 3:
            raise RuntimeError("Template has duplicate answer options.")
        misconceptions = {value: focus for value, focus in wrong if focus is not None}
        if difficulty == 1:
            rotation = attempts % 3
            options = options[rotation:] + options[:rotation]
            kind = "mcq"
            question = "What is the output of the following code?"
            expected = answer
        elif difficulty == 2:
            kind = "code_output"
            question = "What is the output of the following code?"
            expected = answer
            options = []
        else:
            kind = "open_question"
            question = example.open_question
            expected = explanation
            options = []
            misconceptions = {}

        exercise = Exercise(
            objective_id=objective, difficulty=difficulty, exercise_type=kind,
            question=question, code_snippet=example.code, options=options,
            expected_answer=expected, explanation=explanation,
            misconceptions=misconceptions,
        )
        if family not in ("output_prediction", "code_reasoning"):
            exercise = build_diverse_loop_exercise(objective=objective, difficulty=difficulty,
                focus=plan.focus, family=family, example=example, n=n, attempts=attempts,
                claim_true=claim_true)
        # Reject the actual displayed program, including transformed templates.
        code = exercise.code_snippet or ""
        if normalize_code(code) in forbidden_programs:
            continue
        if code.strip() == previous_code.strip():
            continue
        issue = exercise_quality_issue(exercise, lesson_text=lesson_text,
            previous_question=previous_question, previous_code=previous_code)
        if issue is None:
            return exercise
    raise RuntimeError("No fresh loop exercise could be generated.")


def generate_hybrid_loop_exercise(
    profile: LearnerProfile, lesson_text: str = "", previous_question: str = "",
    previous_code: str = "",
) -> tuple[Exercise, dict]:
    if profile.current_objective not in LOOP_FOCUSES:
        raise ValueError("This generator supports LOOPS_02, LOOPS_03 and LOOPS_04.")
    plan, metadata = generate_plan(profile)
    exercise = build_loop_exercise(profile, plan, lesson_text, previous_question, previous_code)
    return exercise, {
        **metadata,
        "generation_method": "hybrid",
        "focus": plan.focus,
        "variant": plan.variant,
        "exercise_family": infer_loop_family(exercise.question, exercise.difficulty),
        "answer_computed_by": "python",
        "quality_check": "passed",
    }
