import time

from copy import deepcopy
from datetime import datetime, timezone

from src.agent.graph import (
    agent,
    create_initial_state
)

from src.agent.state import AgentState

from src.memory.repository import SessionRepository

from src.guardrails.recovery import (
    AssessmentUnavailableError
)

from src.skills.adaptation import is_objective_mastered
from src.tools.data_loader import load_learning_objectives


class SessionService:
    """Manage persistent interactions with the learning agent."""

    def __init__(
        self,
        repository: SessionRepository | None = None
    ):

        self.repository = (
            repository
            if repository is not None
            else SessionRepository()
        )

    # ==========================================
    # SESSION MANAGEMENT
    # ==========================================

    def create_session(
        self,
        name: str
    ) -> AgentState:
        """Create and persist a new learner session."""

        name = name.strip()

        if not name:
            raise ValueError("The learner name cannot be empty.")

        state = create_initial_state(name)

        self.repository.save_session(state)

        return state

    def get_session(
        self,
        student_id: str
    ) -> AgentState:
        """Load an existing learning session."""

        state = self.repository.load_session(student_id)

        if state is None:
            raise ValueError("Learning session not found.")

        return state

    def list_sessions(self) -> list[dict]:
        """List existing learning sessions."""

        return self.repository.list_sessions()

    def delete_session(
        self,
        student_id: str
    ) -> bool:
        """Delete a learning session."""

        return self.repository.delete_session(student_id)

    # ==========================================
    # WORKFLOW EXECUTION
    # ==========================================

    def _execute(
        self,
        state: AgentState,
        command: str,
        **updates
    ) -> AgentState:
        """Execute a workflow command and persist its result."""

        working_state = deepcopy(state)

        working_state["command"] = command

        working_state.update(updates)

        start = time.perf_counter()

        try:

            updated_state = agent.invoke(working_state)

        except AssessmentUnavailableError as error:

            # Preserve the last valid learning state

            failure_state = deepcopy(state)

            event = {
                "node": "assess_failed",
                "duration": round(
                    time.perf_counter() - start,
                    4
                ),
                "timestamp": datetime.now(
                    timezone.utc
                ).isoformat(),
                "details": {
                    "command": command,
                    "error_type": type(error).__name__,
                    "mastery_updated": False,
                    "retry_allowed": True
                }
            }

            failure_state["trace"] = [
                *failure_state.get("trace", []),
                event
            ]

            # Persist the failure trace without
            # modifying the learner's mastery

            self.repository.save_session(failure_state)

            raise

        # Save only after successful workflow execution

        self.repository.save_session(updated_state)

        return updated_state

    # ==========================================
    # LEARNING ACTIONS
    # ==========================================

    def complete_diagnostic(
        self,
        student_id: str,
        answers: dict[str, str]
    ) -> AgentState:
        """Complete and save the initial diagnostic."""

        state = self.get_session(student_id)

        if state["status"] != "awaiting_diagnostic":

            raise ValueError(
                "The diagnostic cannot be completed again."
            )

        return self._execute(
            state,
            "diagnose",
            diagnostic_answers=answers
        )

    def prepare_activity(
        self,
        student_id: str
    ) -> AgentState:
        """Prepare and persist the next learning activity."""

        state = self.get_session(student_id)

        if state["status"] != "ready_to_learn":

            raise ValueError(
                "The learner is not ready for a new activity."
            )

        return self._execute(
            state,
            "prepare"
        )

    def submit_answer(
        self,
        student_id: str,
        exercise_id: str,
        answer: str
    ) -> AgentState:
        """Assess an answer and persist the adapted profile."""

        state = self.get_session(student_id)

        if state["status"] != "awaiting_answer":

            raise ValueError(
                "There is no exercise awaiting an answer."
            )

        exercise = state.get("exercise")

        if exercise is None:

            raise ValueError("No active exercise found.")

        if exercise.exercise_id != exercise_id:

            raise ValueError(
                "This answer belongs to an outdated exercise."
            )

        if not answer.strip():

            raise ValueError(
                "The student answer cannot be empty."
            )

        return self._execute(
            state,
            "submit_answer",
            student_answer=answer
        )

    # ==========================================
    # PROGRESS AND OBSERVABILITY
    # ==========================================

    def get_trace(
        self,
        student_id: str
    ) -> list[dict]:
        """Retrieve the execution trace."""

        state = self.get_session(student_id)

        return state.get("trace", [])

    def get_session_summary(
        self,
        student_id: str
    ) -> dict:
        """Build a summary of the learner's progress."""

        state = self.get_session(student_id)

        profile = state["profile"]

        objectives = load_learning_objectives()

        mastery_scores = {}

        mastered_objectives = []

        for objective in objectives:

            record = profile.mastery.get(objective.id)

            mastery_scores[objective.id] = (
                record.score
                if record is not None
                else None
            )

            if is_objective_mastered(
                profile,
                objective.id
            ):

                mastered_objectives.append(objective.id)

        assessed_exercises = [
            event
            for event in state.get("trace", [])
            if event["node"] == "assess"
        ]

        correct_exercises = sum(
            event["details"].get("score") == 1.0
            for event in assessed_exercises
        )

        evaluated_scores = [
            score
            for score in mastery_scores.values()
            if score is not None
        ]

        average_mastery = (
            sum(evaluated_scores) / len(evaluated_scores)
            if evaluated_scores
            else None
        )

        return {
            "student_id": str(profile.student_id),
            "student_name": profile.name,
            "level": profile.level,
            "status": state["status"],
            "diagnostic_completed": (
                profile.diagnostic_completed
            ),
            "current_objective": (
                profile.current_objective
            ),
            "current_difficulty": (
                profile.current_difficulty
            ),
            "mastery_scores": mastery_scores,
            "average_mastery": average_mastery,
            "mastered_objectives": mastered_objectives,
            "total_objectives": len(objectives),
            "exercises_completed": len(assessed_exercises),
            "correct_exercises": correct_exercises
        }