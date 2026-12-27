# Personalized Python Tutor

An adaptive AI learning agent that helps beginners learn Python at their own pace. The tutor identifies what a learner already knows, prepares targeted lessons and exercises, and adjusts the learning path according to the learner's answers.

This is an academic Generative AI project developed with local models and open-source tools.

## Features

- Account creation, login and persistent learner profiles.
- An initial diagnostic of 24 multiple-choice questions.
- Three chapters and 12 learning objectives: loops, functions and conditions.
- Personalized lessons based on a curated Python knowledge base.
- Three difficulty levels, diverse exercises and deterministic feedback.
- Adaptive progression, misconception tracking and targeted remediation.
- A progress dashboard and an inspectable execution trace in **Agent insights**.

## How it works

The learner first completes the diagnostic. Objectives with two correct diagnostic answers are acquired automatically. The tutor then prioritizes the least-mastered eligible objective, taking prerequisites into account.

Each remaining objective has three practice levels. Three consecutive fully correct answers validate a level; the final level additionally requires a mastery score of at least 80%. Repeated misconceptions or mastery below 40% can trigger remediation.

The LangGraph workflow uses five reusable skills: **diagnose → explain → practise → assess → adapt**. It pauses between user interactions and preserves the lesson during practice until the learner needs remediation or a new objective.

The LLM handles constrained lesson and exercise planning. Curated teaching materials and trusted Python templates construct the final content. Grading, mastery updates and progression decisions are deterministic. Invalid plans or unavailable models are handled through fallback mechanisms. Free-text explanations are not graded in the final learning path.

## Technology stack

| Technology | Purpose |
| --- | --- |
| Python | Learning logic and application components |
| Streamlit | Web interface |
| Ollama / Qwen3:1.7B | Local lesson and exercise planning |
| LangGraph | Stateful workflow and conditional routing |
| ChromaDB / nomic-embed-text | Retrieval of educational materials |
| Pydantic | Structured interfaces and data validation |
| SQLite | Local accounts, progress and execution traces |

## Installation

The project was developed on Windows using Python 3.13 and Ollama. A machine with approximately 16 GB of RAM was used for the reported experiments. A local Ollama installation is required; no paid API or API key is needed for the default configuration.

Install Python and [Ollama](https://ollama.com/) before running the following commands. Run all commands from the repository root.

### 1. Create a Python environment

Windows (PowerShell):

```powershell
git clone https://github.com/lauradlzz/personalized-python-tutor.git
cd personalized-python-tutor
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

On macOS or Linux, use `python3 -m venv .venv` and `source .venv/bin/activate` instead. The reported tests were performed on Windows and in a separate local test environment; macOS/Linux compatibility has not been fully validated.

### 2. Configure and download the local models

The defaults are defined in `config/settings.py`. Optionally copy `.env.example` to `.env` and adjust the model configuration.

```powershell
Copy-Item .env.example .env
ollama pull qwen3:1.7b
ollama pull nomic-embed-text
ollama list
```

Ensure Ollama is running at `http://localhost:11434`. If it is not already running, start it with `ollama serve` in a separate terminal. Do not start a second server if the Ollama desktop application is already running.

The optional model `qwen3.5:4b` was used in historical open-ended answer experiments and is not required for the final closed-answer learning path.

### 3. Build the educational vector database

```powershell
python -m src.rag.ingestion
```

This ingests the 12 Markdown documents in `data/learning_materials/` and creates the local Chroma database. The reported configuration produced 28 chunks. Run ingestion again if the educational materials change.

### 4. Launch the application

```powershell
python -m streamlit run app.py --server.address 127.0.0.1
```

Open [http://localhost:8501](http://localhost:8501), create an account and complete the diagnostic. The SQLite databases are created automatically when needed.

## Project structure

```text
personalized-python-tutor/
├── app.py                  # Streamlit application
├── config/                 # Model and learning configuration
├── data/                   # Curriculum, diagnostic and Markdown learning materials
├── src/
│   ├── agent/              # LangGraph workflow and state
│   ├── skills/             # Reusable teaching skills and adaptation policy
│   ├── generators/         # Trusted exercise templates and planning
│   ├── guardrails/         # Validation and recovery
│   ├── llm/                # Ollama client
│   ├── rag/                # Ingestion and retrieval
│   ├── models/             # Pydantic schemas
│   ├── memory/             # SQLite persistence
│   ├── services/           # Authentication and session management
│   ├── prompts/            # LLM instructions
│   ├── tools/              # Data loading and answer validation
│   └── ui/                 # Presentation, navigation and assets
├── tests/                  # Unit, integration and experimental tests
├── evaluation/             # Evaluation scripts and annotated scenarios
├── evaluation_results/     # Selected synthetic evaluation evidence
├── requirements.txt
├── .env.example
└── README.md
```

## Testing

The following regression tests cover core production features:

```powershell
python -m tests.test_diagnostic_data
python -m tests.test_adaptation
python -m tests.test_closed_advanced
python -m tests.test_conditions_chapter
python -m tests.test_exercise_history
python -m tests.test_auth_service
python -m tests.test_hybrid_integration
python -m tests.test_ui_presentation
```

Some integration tests deliberately simulate unavailable model services and may print fallback messages. Check the final test assertions. Historical open-answer research tests are preserved for reproducibility but are not the current production grading policy.

## Evaluation

Evaluation is performed with scripts and a frozen, annotated synthetic dataset. See [evaluation/README.md](evaluation/README.md) for the full protocol, metrics and limitations.

### Offline comparison

```powershell
python -m evaluation.evaluate_adaptation --split development
python -m evaluation.evaluate_adaptation
```

No Ollama server or prebuilt Chroma database is needed for this comparison. Both policies use the same deterministic grader. On the 45 test checkpoints, the reported results were:

| Metric | Adaptive tutor | Fixed-sequence baseline |
| --- | ---: | ---: |
| Decision agreement | 45/45 (100%) | 23/45 (51.1%) |
| Initial objective selection | 16/16 | 11/16 |
| Practice transition | 29/29 | 12/29 |
| Remediation when required | 13/13 | 0/13 |
| Premature progression (lower is better) | 0/19 | 15/19 |

### Live integration evaluation

With Ollama running, models downloaded and ingestion completed:

```powershell
python -m evaluation.evaluate_live
```

For a quick smoke test, add `--limit 2`. For the complete evaluation, use the default 12 scenarios.

In the reported full run on Qwen3:1.7B, 12/12 scenarios completed successfully, with correct lesson focus, verified examples and exercise outputs, correct grading and adaptation. No fallback was required during normal operation. Mean preparation time was 7.18 s; mean assessment and adaptation time was 2.9 ms. A separate injected failure verified recovery. These timings depend on local hardware.

### Historical open-answer experiments

Earlier versions attempted to assess explanations in natural language using a scoring rubric, deterministic checks and model-based verification. Performance varied on new examples and an additional audit increased latency. The final version therefore uses closed tasks, including exact Python output prediction, instead of open-ended explanations. The research scripts are retained to document this engineering decision.

## Data protection and local files

The application is intended for local use. Passwords are salted and hashed using PBKDF2; session tokens are hashed and expire. Learner profiles are isolated by account. Local account and learner databases, environment files, model caches and the generated vector store must not be committed to Git. Only synthetic evaluation artifacts reviewed for personal data should be shared.

A fresh clone starts without any learner accounts or progress. The application creates its own databases; the vector store is rebuilt by ingestion. This is an academic prototype, not a hardened public authentication service.

## Limitations and future work

The current curriculum covers three Python chapters and the initial diagnostic has only two questions per objective. The progression rules have not been validated in an educational study. The evaluation uses synthetic learner checkpoints and limited user testing, so it demonstrates technical decision agreement rather than improved learning or long-term retention.

Future work includes more Python topics, adaptive diagnostics, safe execution of student-written code, reliable open-answer assessment, spaced revision, a speaking avatar and a controlled study with learners.

## References

- [Python documentation](https://docs.python.org/3/tutorial/controlflow.html)
- [Ollama](https://docs.ollama.com/quickstart)
- [Qwen3:1.7B](https://ollama.com/library/qwen3:1.7b) and [nomic-embed-text](https://ollama.com/library/nomic-embed-text)
- [LangGraph](https://docs.langchain.com/oss/python/langgraph/overview)
- [ChromaDB](https://docs.trychroma.com/docs/overview/introduction)
- [Pydantic](https://docs.pydantic.dev/docs/validation/latest/get-started/)
- [SQLite](https://www.sqlite.org/docs.html)
- [Streamlit](https://docs.streamlit.io/)
