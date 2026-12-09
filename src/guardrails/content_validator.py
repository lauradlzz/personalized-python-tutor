import re

from src.models.explanation import ExplanationResult


MAX_RANGE_LENGTH = 100


# Detect literal range() examples with an explicit result

RANGE_EXAMPLE_PATTERN = re.compile(
    r"(?<![\w.])"
    r"(?:list\s*\(\s*)?"
    r"range\s*\("
    r"\s*(?P<args>[+-]?\d{1,6}"
    r"(?:\s*,\s*[+-]?\d{1,6}){0,2})"
    r"\s*\)\s*\)?"
    r"[ \t`*_]*"
    r"(?:"
    r"#[ \t]*(?:output[ \t]*:[ \t]*)?"
    r"|(?:generates|produces|returns|gives|yields|is)"
    r"[ \t]+"
    r"|(?:->|=>|=|→)[ \t]*"
    r")"
    r"[ \t`*_]*"
    r"\[(?P<values>[^\]\r\n]{0,1000})\]",
    re.IGNORECASE
)


def parse_integer_list(text: str) -> list[int]:
    """Parse a bounded list of integers without executing code."""

    text = text.strip()

    if not text:
        return []

    parts = text.split(",")

    values = []

    for part in parts:

        part = part.strip()

        if not re.fullmatch(r"[+-]?\d{1,6}", part):
            raise ValueError("Invalid integer list.")

        values.append(int(part))

    return values


def validate_range_examples(
    explanation: str
) -> tuple[bool, list[str], int]:
    """Check explicit range() examples in an explanation."""

    issues = []

    checked_examples = 0

    matches = RANGE_EXAMPLE_PATTERN.finditer(explanation)

    for match in matches:

        checked_examples += 1

        args = parse_integer_list(
            match.group("args")
        )

        try:

            claimed_output = parse_integer_list(
                match.group("values")
            )

            expected_range = range(*args)

            if len(expected_range) > MAX_RANGE_LENGTH:

                issues.append(
                    f"Range example exceeds validation limit: "
                    f"range({match.group('args')})"
                )

                continue

            expected_output = list(expected_range)

            if claimed_output != expected_output:

                issues.append(
                    f"Incorrect range example: "
                    f"range({match.group('args')}) "
                    f"should generate {expected_output}, "
                    f"not {claimed_output}."
                )

        except ValueError as error:

            issues.append(
                f"Invalid range example: {error}"
            )

    if checked_examples == 0:

        issues.append(
            "No supported range example could be verified."
        )

    return (
        len(issues) == 0,
        issues,
        checked_examples
    )
    
RANGE_FALLBACK_EXPLANATION = """
## Understanding range()

The range() function generates a sequence of integers.

It has three parameters:

- **start**: the first value, included.
- **stop**: the stopping boundary, excluded.
- **step**: the difference between consecutive values.

By default, start is 0 and step is 1.

### Example

```python
list(range(4))  # Output: [0, 1, 2, 3]
```

Notice that 4 is not included.

### Example with a step

```python
list(range(2, 10, 3))  # Output: [2, 5, 8]
```

The sequence starts at 2, increases by 3,
and stops before reaching 10.

Remember: the stop value is always excluded.
""".strip()


def guard_explanation(
    result: ExplanationResult
) -> tuple[ExplanationResult, dict]:
    """Validate supported explanations and apply a fallback."""

    # Current deterministic coverage: range()

    if result.objective_id != "LOOPS_01":

        return result, {
            "status": "not_covered",
            "checked_examples": 0,
            "issues": [],
            "fallback_used": False
        }

    is_valid, issues, checked_examples = (
        validate_range_examples(
            result.explanation
        )
    )

    if is_valid:

        return result, {
            "status": "verified_examples",
            "checked_examples": checked_examples,
            "issues": [],
            "fallback_used": False
        }

    # Replace the unreliable explanation
    # with curated pedagogical content

    fallback_result = result.model_copy(
        update={
            "explanation": RANGE_FALLBACK_EXPLANATION,
            "model_name": "curated_fallback"
        }
    )

    return fallback_result, {
        "status": "fallback",
        "checked_examples": checked_examples,
        "issues": issues,
        "fallback_used": True,
        "attempted_model": result.model_name
    }