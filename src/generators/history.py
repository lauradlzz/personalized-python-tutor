"""Persistent exercise exposure and balanced pedagogical priorities."""
from collections import Counter

from src.models.learner import LearnerProfile, MasteryRecord, ExerciseHistoryEntry
from src.models.exercise import Exercise
from src.guardrails.exercise_quality import extract_range_signatures


def get_history(profile: LearnerProfile):
    record = profile.mastery.get(profile.current_objective)
    return record.exercise_history if record else []


def priority_focuses(profile: LearnerProfile, focuses: tuple[str, ...] | list[str]) -> list[str]:
    """Prioritize active errors, then balance exposure within the current level."""
    record = profile.mastery.get(profile.current_objective)
    mistakes = record.planning_misconceptions if record else {}
    highest = max((mistakes.get(focus, 0) for focus in focuses), default=0)
    if highest > 0:
        return [focus for focus in focuses if mistakes.get(focus, 0) == highest]
    counts = Counter(entry.focus for entry in get_history(profile)
                     if entry.difficulty == profile.current_difficulty)
    minimum = min(counts[focus] for focus in focuses)
    return [focus for focus in focuses if counts[focus] == minimum]


def priority_reason(profile: LearnerProfile, focus: str) -> str:
    record = profile.mastery.get(profile.current_objective)
    if record and record.planning_misconceptions.get(focus, 0) > 0:
        return "A dominant misconception was identified."
    return "The least-practised focus was prioritized at this level."


def normalize_code(code: str) -> str:
    # Preserve indentation and the contents of string literals.
    return "\n".join(line.rstrip() for line in code.strip().splitlines())


def seen_programs(profile: LearnerProfile) -> set[str]:
    return {normalize_code(entry.code_snippet) for entry in get_history(profile)
            if entry.code_snippet.strip()}


def seen_ranges(profile: LearnerProfile) -> set[tuple[int, int, int]]:
    signatures = set()
    for entry in get_history(profile):
        signatures.update(extract_range_signatures(entry.question + "\n" + entry.code_snippet))
    return signatures


def record_delivery(profile: LearnerProfile, exercise: Exercise, focus: str | None) -> None:
    """Mutate the copied profile once per delivered exercise, not on grading."""
    if exercise.objective_id != profile.current_objective:
        raise ValueError("The exercise does not match the current objective.")
    record = profile.mastery.setdefault(exercise.objective_id, MasteryRecord())
    if any(entry.exercise_id == exercise.exercise_id for entry in record.exercise_history):
        return
    record.exercise_history.append(ExerciseHistoryEntry(
        exercise_id=exercise.exercise_id, difficulty=exercise.difficulty,
        focus=focus if isinstance(focus, str) else None, question=exercise.question,
        code_snippet=exercise.code_snippet or "",
    ))
