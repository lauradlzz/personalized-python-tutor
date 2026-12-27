# config/settings.py

import os
from dotenv import load_dotenv
from pathlib import Path

load_dotenv()

# LLM configuration
LLM_MODEL = os.getenv("LLM_MODEL", "qwen3:1.7b")
# Production open-answer grading and independent verifier. Benchmarks still use LLM_MODEL.
LLM_ASSESSMENT_MODEL = os.getenv("LLM_ASSESSMENT_MODEL", "qwen3.5:4b")
LLM_BASE_URL = os.getenv(
    "LLM_BASE_URL", "http://localhost:11434"
)

LLM_TEMPERATURE = 0.2
LLM_MAX_TOKENS = 512
LLM_KEEP_ALIVE = "30m"
LLM_REASONING = False

# RAG configuration
EMBEDDING_MODEL = os.getenv(
    "EMBEDDING_MODEL", "nomic-embed-text"
)

CHUNK_SIZE = 800
CHUNK_OVERLAP = 100

RAG_TOP_K = 3

CHROMA_COLLECTION = "python_learning_materials"

# Adaptive learning configuration

MASTERY_ALPHA = 0.3

REMEDIATION_THRESHOLD = 0.4

MASTERY_THRESHOLD = 0.8

MIN_CONSECUTIVE_CORRECT = 2

MISCONCEPTION_REMEDIATION_THRESHOLD = 2

MIN_DIFFICULTY = 1

MAX_DIFFICULTY = 3

# Persistent memory configuration

MEMORY_DB_PATH = (
    Path(__file__).resolve().parents[1]
    / "data"
    / "tutor.db"
)

# Error handling configuration

LLM_TIMEOUT = 60.0

EMBEDDING_TIMEOUT = 30.0