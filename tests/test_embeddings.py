from langchain_ollama import OllamaEmbeddings
import time


embeddings = OllamaEmbeddings(
    model="nomic-embed-text"
)

text = "The range function excludes the stop value."

start = time.perf_counter()

vector = embeddings.embed_query(text)

elapsed = time.perf_counter() - start

print("--- Embedding test ---")

print(f"Text: {text}")
print(f"Vector dimension: {len(vector)}")
print(f"First 10 values: {vector[:10]}")
print(f"Execution time: {elapsed:.2f} seconds")

assert len(vector) > 0

print("\nEmbedding test passed!")