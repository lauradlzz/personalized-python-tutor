"""Deterministic adaptation: mastery plus independent practice-level gates."""

from datetime import datetime, timezone

from config.settings import (
    MASTERY_ALPHA,
    MASTERY_THRESHOLD,
    REMEDIATION_THRESHOLD,
    MISCONCEPTION_REMEDIATION_THRESHOLD,
    MIN_DIFFICULTY,
    MAX_DIFFICULTY,
)
from src.models.learner import LearnerProfile, MasteryRecord, PracticeLevelRecord
from src.models.assessment import AssessmentResult
from src.models.adaptation import AdaptationResult
from src.tools.data_loader import get_objective_by_id, load_learning_objectives
from src.skills.misconceptions import update_misconceptions


PRACTICE_CORRECT_REQUIRED = 3
LEVELS = tuple(range(MIN_DIFFICULTY, MAX_DIFFICULTY + 1))


def update_mastery(previous_score: float | None, assessment_score: float) -> float:
    if previous_score is None:
        return round(assessment_score, 4)
    return round((1 - MASTERY_ALPHA) * previous_score + MASTERY_ALPHA * assessment_score, 4)


def is_objective_mastered(profile: LearnerProfile, objective_id: str) -> bool:
    record = profile.mastery.get(objective_id)
    if record is None or record.score is None:
        return False
    if record.progression_version == 1:
        # Preserve the completion status of untouched pre-upgrade objectives.
        # Do not invent historical diagnostic scores or validated levels.
        return record.score >= MASTERY_THRESHOLD and record.consecutive_correct >= 2
    if record.diagnostic_score == 1.0:
        return True
    return record.score >= MASTERY_THRESHOLD and all(
        level in record.practice_by_level and record.practice_by_level[level].validated
        for level in LEVELS
    )


def prerequisites_mastered(profile: LearnerProfile, objective_id: str) -> bool:
    objective = get_objective_by_id(objective_id)
    return all(is_objective_mastered(profile, prerequisite) for prerequisite in objective.prerequisites)


def select_next_objective(profile: LearnerProfile) -> str | None:
    candidates = [objective for objective in load_learning_objectives()
                  if not is_objective_mastered(profile, objective.id)
                  and prerequisites_mastered(profile, objective.id)]
    if not candidates:
        return None

    def priority(objective):
        record = profile.mastery.get(objective.id)
        return record.score if record and record.score is not None else 0.0

    return min(candidates, key=priority).id


def next_unvalidated_level(record: MasteryRecord | None) -> int:
    if record is None:
        return MIN_DIFFICULTY
    for level in LEVELS:
        progress = record.practice_by_level.get(level)
        if progress is None or not progress.validated:
            return level
    return MAX_DIFFICULTY


def adapt_learning(profile: LearnerProfile, assessment: AssessmentResult, *, targeted_focus: str | None = None, confirmation: bool = False) -> tuple[LearnerProfile, AdaptationResult]:
    objective_id = profile.current_objective
    if objective_id is None or assessment.objective_id != objective_id:
        raise ValueError("The assessment does not match the current learning objective.")
    objective = get_objective_by_id(objective_id)
    updated_profile = profile.model_copy(deep=True)
    previous_difficulty = profile.current_difficulty
    record = updated_profile.mastery.get(objective_id)
    if record is None:
        record = MasteryRecord(progression_version=2)
        updated_profile.mastery[objective_id] = record
    # Disputed model grades are feedback only. A supplementary closed question
    # can check the concept but cannot substitute for an advanced open answer.
    if assessment.needs_confirmation or confirmation:
        previous_mastery = record.score
        if assessment.needs_confirmation:
            updated_profile.pending_confirmation_focus = targeted_focus if targeted_focus in objective.common_mistakes else None
            reason = ("Assessment uncertain; mastery and practice streak preserved. "
                      "A concept check will follow." if updated_profile.pending_confirmation_focus else
                      "Assessment uncertain; mastery and practice streak preserved. Try a fresh exercise.")
        else:
            if assessment.evaluation_method != "deterministic" or assessment.needs_confirmation:
                raise ValueError("A confirmation requires a deterministic assessment.")
            updated_profile.pending_confirmation_focus = None
            if assessment.is_correct:
                reason = "Concept check passed. Your practice streak is preserved; continue at this level."
            else:
                record.consecutive_correct = 0
                progress = record.practice_by_level.get(previous_difficulty)
                if progress is not None:
                    progress.consecutive_correct = 0
                update_misconceptions(record, assessment, set(objective.common_mistakes), targeted_focus)
                reason = "Concept check needs practice. The current streak was reset; mastery is unchanged."
        updated_profile.updated_at = datetime.now(timezone.utc)
        return updated_profile, AdaptationResult(objective_id=objective_id,
            previous_mastery=previous_mastery, updated_mastery=previous_mastery,
            previous_difficulty=previous_difficulty, updated_difficulty=previous_difficulty,
            next_action="practice", next_objective=objective_id,
            targeted_misconceptions=[], reason=reason)

    # Legacy scores and totals remain unchanged, but never count as new practice.
    record.progression_version = 2
    previous_mastery = record.score
    record.score = update_mastery(previous_mastery, assessment.score)
    correct = assessment.is_correct
    preserve_streak = assessment.minor_error_only and assessment.verification_status == "agreed" and assessment.score == .9 and not assessment.misconceptions

    # Existing cumulative counters are maintained for generators and dashboards.
    record.attempts += 1
    if correct:
        record.correct_answers += 1
        record.consecutive_correct += 1
    elif not preserve_streak:
        record.consecutive_correct = 0

    progress = record.practice_by_level.setdefault(previous_difficulty, PracticeLevelRecord())
    progress.attempts += 1
    if correct:
        progress.correct_answers += 1
        progress.consecutive_correct += 1
    elif not preserve_streak:
        progress.consecutive_correct = 0

    current_mistakes = [] if preserve_streak else update_misconceptions(
        record, assessment, set(objective.common_mistakes), targeted_focus
    )
    repeated = [mistake for mistake in current_mistakes
                if record.planning_misconceptions.get(mistake, 0) >= MISCONCEPTION_REMEDIATION_THRESHOLD]

    # A level is validated only after 3 full-credit consecutive practice answers.
    # At the final level, also require the mastery threshold.
    if correct and progress.consecutive_correct >= PRACTICE_CORRECT_REQUIRED:
        if previous_difficulty < MAX_DIFFICULTY or record.score >= MASTERY_THRESHOLD:
            progress.validated = True

    next_objective = objective_id
    next_difficulty = next_unvalidated_level(record)
    targeted = current_mistakes

    if is_objective_mastered(updated_profile, objective_id):
        next_objective = select_next_objective(updated_profile)
        if next_objective is None:
            if not all(is_objective_mastered(updated_profile, item.id)
                       for item in load_learning_objectives()):
                raise RuntimeError("No eligible learning objective remains, but the curriculum is incomplete.")
            action = "completed"
            next_difficulty = MIN_DIFFICULTY
            reason = "All learning objectives are mastered."
        else:
            action = "next_objective"
            next_difficulty = next_unvalidated_level(updated_profile.mastery.get(next_objective))
            reason = "Objective mastered. Continue with the next eligible objective."
    elif repeated or record.score < REMEDIATION_THRESHOLD:
        action = "remediation"
        targeted = repeated or current_mistakes
        reason = "Repeated misconception requires review." if repeated else "Mastery is below the remediation threshold."
    else:
        action = "practice"
        if next_difficulty > previous_difficulty:
            reason = f"Level {previous_difficulty} validated after {PRACTICE_CORRECT_REQUIRED} consecutive correct practice answers."
        elif next_difficulty < previous_difficulty:
            reason = "An earlier level has no recorded validation; continue at the first unvalidated level."
        elif preserve_streak:
            reason = "Minor precision error: practice streak preserved, without adding a full-credit success."
        elif not correct:
            reason = "The current practice streak has been reset. Continue at this level."
        elif previous_difficulty == MAX_DIFFICULTY and progress.consecutive_correct >= PRACTICE_CORRECT_REQUIRED:
            reason = "Practice streak achieved; continue until mastery reaches the required threshold."
        else:
            reason = f"Practice streak: {progress.consecutive_correct}/{PRACTICE_CORRECT_REQUIRED}. Continue at this level."

    updated_profile.pending_confirmation_focus = None
    updated_profile.current_objective = next_objective
    updated_profile.current_difficulty = next_difficulty
    updated_profile.updated_at = datetime.now(timezone.utc)
    decision = AdaptationResult(
        objective_id=objective_id,
        previous_mastery=previous_mastery,
        updated_mastery=record.score,
        previous_difficulty=previous_difficulty,
        updated_difficulty=next_difficulty,
        next_action=action,
        next_objective=next_objective,
        targeted_misconceptions=targeted,
        reason=reason,
    )
    return updated_profile, decision
