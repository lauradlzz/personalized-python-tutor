"""Track unresolved misconceptions without erasing historical evidence."""

from src.models.learner import MasteryRecord
from src.models.assessment import AssessmentResult

RECOVERY_CORRECT_REQUIRED = 2


def update_misconceptions(
    record: MasteryRecord,
    assessment: AssessmentResult,
    allowed: set[str],
    targeted_focus: str | None = None,
) -> list[str]:
    """Update a copied learner record using assessed, focus-specific evidence."""
    if record.active_misconceptions is None:
        record.active_misconceptions = {
            key: count for key, count in record.misconceptions.items()
            if key in allowed and count > 0
        }
    active = record.active_misconceptions
    streaks = record.focus_recovery_streaks
    detected = [] if assessment.score == 1.0 else list(dict.fromkeys(
        key for key in assessment.misconceptions if key in allowed
    ))
    for key in detected:
        record.misconceptions[key] = record.misconceptions.get(key, 0) + 1
        active[key] = active.get(key, 0) + 1
        streaks.pop(key, None)

    if targeted_focus in allowed and targeted_focus in active:
        if assessment.score == 1.0:
            streaks[targeted_focus] = streaks.get(targeted_focus, 0) + 1
            if streaks[targeted_focus] >= RECOVERY_CORRECT_REQUIRED:
                del active[targeted_focus]
                streaks.pop(targeted_focus, None)
        else:
            streaks.pop(targeted_focus, None)
    return detected


def get_assessed_focus(trace: list[dict], assessment: AssessmentResult) -> str | None:
    """Recover the pedagogical focus of exactly the exercise being assessed."""
    for event in reversed(trace):
        if event.get("node") != "practise":
            continue
        details = event.get("details", {})
        if details.get("exercise_id") != assessment.exercise_id:
            continue
        if details.get("objective") != assessment.objective_id:
            return None
        focus = details.get("recovery", {}).get("focus")
        return focus if isinstance(focus, str) else None
    return None
