from src.llm.ollama_client import generate_response
import time

prompt = """
You are a Python tutor teaching a beginner.

Explain the difference between a for loop and
a while loop using a simple example.

Keep your explanation short and clear.
"""

start = time.perf_counter()

response = generate_response(prompt)

elapsed = time.perf_counter() - start

print(response)
print(f"\nResponse time: {elapsed:.2f} seconds")