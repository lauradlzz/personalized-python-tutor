"""Local UI routing checks, without a Streamlit server or an LLM."""
from types import SimpleNamespace
from src.ui.navigation import route_for


def account(onboarded, student_id="a"):
    return SimpleNamespace(onboarding_completed=onboarded, student_id=student_id)


def state(diagnostic_completed, status, student_id="a"):
    return {"profile": SimpleNamespace(diagnostic_completed=diagnostic_completed, student_id=student_id), "status": status}


def main():
    assert route_for(None, state(True, "ready_to_learn")) == "authentication"
    print("TEST 1 - ANONYMOUS USER: PASS")
    assert route_for(account(False), state(False, "awaiting_diagnostic")) == "onboarding"
    print("TEST 2 - FIRST LOGIN: PASS")
    assert route_for(account(True), state(False, "awaiting_diagnostic")) == "diagnostic"
    print("TEST 3 - ONBOARDING COMPLETED: PASS")
    assert route_for(account(True), state(True, "ready_to_learn")) == "learning"
    print("TEST 4 - DIAGNOSTIC COMPLETED: PASS")
    for status in ("awaiting_answer", "ready_to_learn", "completed"):
        assert route_for(account(True), state(True, status)) == "learning"
    print("TEST 5 - RESUME SAVED LEARNING STATUS: PASS")
    for bad_state in (None, state(True, "ready_to_learn", "b")):
        try:
            route_for(account(True), bad_state)
        except ValueError:
            pass
        else:
            raise AssertionError("Invalid learner state must not be displayed.")
    print("TEST 6 - MISSING OR MISMATCHED LEARNER: PASS")
    print("\nPassed: 6/6 test groups")


if __name__ == "__main__":
    main()
