from langgraph.graph import StateGraph, START, END

from src.agent.state import AgentState

from src.agent.nodes import (
    diagnose_node,
    explain_node,
    practise_node,
    assess_node,
    adapt_node
)

from src.models.learner import LearnerProfile


def route_entry(state: AgentState) -> str:
    """Choose the entry node based on the command."""

    command = state["command"]

    profile = state["profile"]

    status = state.get(
        "status",
        "awaiting_diagnostic"
    )

    if command == "diagnose":

        if profile.diagnostic_completed:
            raise ValueError(
                "Diagnostic already completed."
            )

        return "diagnose"

    if command == "prepare":

        if not profile.diagnostic_completed:
            raise ValueError(
                "Complete the diagnostic first."
            )

        if status == "completed":
            return "end"

        if status != "ready_to_learn":
            raise ValueError(
                "The learner is not ready for a new exercise."
            )

        if profile.current_objective is None:
            return "end"

        decision = state.get("adaptation")

        # Initial learning activity
        if decision is None:
            return "explain"

        # Explain again after remediation
        # or when starting a new objective
        if decision.next_action in [
            "remediation",
            "next_objective"
        ]:
            return "explain"

        if decision.next_action == "practice":
            return "practise"

        if decision.next_action == "completed":
            return "end"

    if command == "submit_answer":

        if status != "awaiting_answer":
            raise ValueError(
                "No exercise awaiting an answer."
            )

        return "assess"

    raise ValueError(f"Unknown command: {command}")


def build_graph():
    """Build the personalized learning workflow."""

    workflow = StateGraph(AgentState)

    # Register nodes

    workflow.add_node(
        "diagnose",
        diagnose_node
    )

    workflow.add_node(
        "explain",
        explain_node
    )

    workflow.add_node(
        "practise",
        practise_node
    )

    workflow.add_node(
        "assess",
        assess_node
    )

    workflow.add_node(
        "adapt",
        adapt_node
    )

    # Conditional entry point

    workflow.add_conditional_edges(
        START,
        route_entry,
        {
            "diagnose": "diagnose",
            "explain": "explain",
            "practise": "practise",
            "assess": "assess",
            "end": END
        }
    )

    # Learning sequence

    workflow.add_edge(
        "explain",
        "practise"
    )

    # Assessment sequence

    workflow.add_edge(
        "assess",
        "adapt"
    )

    # Stop at the end of each interaction

    workflow.add_edge("diagnose", END)
    workflow.add_edge("practise", END)
    workflow.add_edge("adapt", END)

    return workflow.compile()


def create_initial_state(
    name: str
) -> AgentState:
    """Initialize a new learning session."""

    return {
        "profile": LearnerProfile(name=name),
        "status": "awaiting_diagnostic",
        "diagnostic_answers": {},
        "diagnostic_results": [],
        "explanation": None,
        "exercise": None,
        "student_answer": None,
        "assessment": None,
        "adaptation": None,
        "trace": []
    }


agent = build_graph()