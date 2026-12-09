import time
import json

from src.agent.graph import (
    agent,
    create_initial_state
)

from src.tools.data_loader import (
    load_diagnostic_questions
)


start = time.perf_counter()


# ==========================================
# STEP 1 - Initialize the learner
# ==========================================

state = create_initial_state("Student A")

print("=" * 50)
print("STEP 1 - INITIALIZATION")
print("=" * 50)

print(f"Learner: {state['profile'].name}")
print(f"Status: {state['status']}")


# ==========================================
# STEP 2 - Run the diagnostic
# ==========================================

print("\n" + "=" * 50)
print("STEP 2 - DIAGNOSTIC")
print("=" * 50)

questions = load_diagnostic_questions()

# Start with correct answers

answers = {
    question.exercise_id: question.expected_answer
    for question in questions
}

# Simulate specific learner mistakes

answers["DIAG_01"] = "0, 1, 2, 3, 4"
answers["DIAG_03"] = "0, 1, 2"

answers["DIAG_04"] = (
    "Set total = 0 inside the loop before total += x"
)

answers["DIAG_08"] = "0, 1"

answers["DIAG_13"] = (
    "Display a value on the screen"
)

state["command"] = "diagnose"
state["diagnostic_answers"] = answers

state = agent.invoke(state)

profile = state["profile"]

print(f"Level: {profile.level}")
print(f"Current objective: {profile.current_objective}")
print(f"Difficulty: {profile.current_difficulty}")
print(f"Status: {state['status']}")

for objective_id, record in profile.mastery.items():

    print(f"{objective_id}: {record.score:.0%}")

assert profile.diagnostic_completed

assert state["status"] == "ready_to_learn"

assert profile.current_objective == "LOOPS_01"


# ==========================================
# STEP 3 - Prepare the learning activity
# ==========================================

print("\n" + "=" * 50)
print("STEP 3 - EXPLANATION AND EXERCISE")
print("=" * 50)

state["command"] = "prepare"

state = agent.invoke(state)

explanation = state["explanation"]
exercise = state["exercise"]

print("\n--- Personalized explanation ---")

print(explanation.explanation)

print("\n--- Generated exercise ---")

print(exercise.question)

if exercise.code_snippet:
    print(exercise.code_snippet)

for index, option in enumerate(
    exercise.options,
    start=1
):

    print(f"{index}. {option}")

print(f"\nStatus: {state['status']}")

assert exercise.objective_id == "LOOPS_01"

assert state["status"] == "awaiting_answer"

assert state["assessment"] is None


# ==========================================
# STEP 4 - Simulate a correct answer
# ==========================================

print("\n" + "=" * 50)
print("STEP 4 - STUDENT ANSWER")
print("=" * 50)

# Simulated learner response

student_answer = exercise.expected_answer

print(f"Student answer: {student_answer}")

state["command"] = "submit_answer"

state["student_answer"] = student_answer

state = agent.invoke(state)


# ==========================================
# STEP 5 - Assessment and adaptation
# ==========================================

print("\n" + "=" * 50)
print("STEP 5 - ASSESSMENT AND ADAPTATION")
print("=" * 50)

assessment = state["assessment"]

decision = state["adaptation"]

print(f"Score: {assessment.score}")

print(f"Feedback: {assessment.feedback}")

print(f"Method: {assessment.evaluation_method}")

print(f"\nPrevious mastery: {decision.previous_mastery:.0%}")

print(f"Updated mastery: {decision.updated_mastery:.0%}")

print(f"Next action: {decision.next_action}")

print(f"Next objective: {decision.next_objective}")

print(f"Reason: {decision.reason}")

print(f"Status: {state['status']}")

assert assessment.score == 1.0

assert abs(
    decision.updated_mastery - 0.65
) < 0.0001

assert decision.next_action == "practice"

assert state["status"] == "ready_to_learn"


# ==========================================
# STEP 6 - Execution trace
# ==========================================

print("\n" + "=" * 50)
print("STEP 6 - EXECUTION TRACE")
print("=" * 50)

for event in state["trace"]:

    print(json.dumps(event, indent=2))

expected_nodes = [
    "diagnose",
    "explain",
    "practise",
    "assess",
    "adapt"
]

actual_nodes = [
    event["node"]
    for event in state["trace"]
]

assert actual_nodes == expected_nodes


# ==========================================
# FINAL SUMMARY
# ==========================================

elapsed = time.perf_counter() - start

print("\n" + "=" * 50)
print("AGENT TEST SUMMARY")
print("=" * 50)

print(f"Executed nodes: {actual_nodes}")

print(f"Final objective: {state['profile'].current_objective}")

print(f"Total execution time: {elapsed:.2f} s")

print("\nAll agent tests passed!")