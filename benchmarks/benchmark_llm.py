from langchain_ollama import ChatOllama
import time

models = [
    "qwen3:1.7b",
    "granite4.2:3b",
    "gemma4:e2b-it-qat",
    "qwen3.5:4b"
]

prompt = """
You are a Python tutor teaching a beginner.

Explain the difference between print() and return
using a simple Python example.

Keep your explanation short and clear.
"""

for model in models:

    print(f"\n{'=' * 50}")
    print(f"Testing model: {model}")
    print('=' * 50)

    try:
        options = {
            "model": model,
            "temperature": 0.2,
            "num_predict": 256,
            "keep_alive": "5m"
        }

        if model.startswith("qwen"):
            options["reasoning"] = False

        llm = ChatOllama(**options)

        # Warm-up: load the model into memory
        llm.invoke("Say hello.")

        # Measure response time
        start = time.perf_counter()
        response = llm.invoke(prompt)
        elapsed = time.perf_counter() - start

        metadata = response.response_metadata

        tokens = metadata.get("eval_count", 0)
        generation_time = metadata.get("eval_duration", 0) / 1e9

        speed = tokens / generation_time if generation_time > 0 else 0

        print(response.content)

        print("\n--- Performance ---")
        print(f"Response time: {elapsed:.2f} s")
        print(f"Generation time: {generation_time:.2f} s")
        print(f"Generated tokens: {tokens}")
        print(f"Speed: {speed:.2f} tokens/s")

    except Exception as e:
        print(f"Error: {e}")