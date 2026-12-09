import time

from src.models.learner import (
    LearnerProfile,
    MasteryRecord
)

from src.rag.retrieval import (
    build_learning_query,
    retrieve_learning_context,
    format_context
)


student = LearnerProfile(
    name="Student A",
    level="beginner",
    current_objective="LOOPS_01",
    current_difficulty=1
)

student.mastery["LOOPS_01"] = MasteryRecord(
    score=0.3,
    attempts=5,
    correct_answers=2,
    misconceptions={
        "range_upper_bound": 3
    }
)


print("--- Learner information ---")
print(f"Name: {student.name}")
print(f"Level: {student.level}")
print(f"Objective: {student.current_objective}")


print("\n--- Generated retrieval query ---")

query = build_learning_query(
    student,
    "LOOPS_01"
)

print(query)


start = time.perf_counter()

documents = retrieve_learning_context(
    student,
    "LOOPS_01"
)

elapsed = time.perf_counter() - start


print("\n--- Retrieved documents ---")

for index, document in enumerate(documents, start=1):

    print(f"\nDocument {index}")
    print(f"Metadata: {document.metadata}")
    print(f"Content:\n{document.page_content}")


print("\n--- Formatted LLM context ---")

context = format_context(documents)

print(context)


print("\n--- Performance ---")

print(f"Documents retrieved: {len(documents)}")
print(f"Retrieval time: {elapsed:.2f} seconds")


# Basic validation tests

assert len(documents) > 0

assert all(
    doc.metadata["objective_id"] == "LOOPS_01"
    for doc in documents
)

assert len(context) > 0

print("\nAll retrieval tests passed!")