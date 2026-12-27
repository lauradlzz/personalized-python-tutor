# Personalized Python Tutor — evaluation

## Reproduction

Run from the repository root with its Python virtual environment activated.
Follow the [main README](../README.md) for installation and model setup.
The evaluation scripts do not modify the application code or production learner databases.

    python -m evaluation.evaluate_adaptation --split development
    python -m evaluation.evaluate_adaptation

The offline policy experiment needs the existing project models (Pydantic
and python-dotenv), but no LLM, vector store, or database. It writes JSON
with raw decisions, profiles and feedback, plus CSV with flat metrics.
The included console logs and JSON/CSV are actual offline runs performed
against the source archive supplied on 27 December 2026.

For the additional live experiment, use the actual local Ollama model and
existing teaching-material vector database:

    python -m src.rag.ingestion
    python -m evaluation.evaluate_live

Only run ingestion if needed. Set LLM_MODEL to the same configured model
used for the final application (default qwen3:1.7b). The live script works
on synthetic in-memory states and checkpoints results after each case.
It does not read or modify learner accounts or the production SQLite files.
Use --limit 2 for a quick smoke test, then the default all 12 cases for
the report. Do not mix the smoke-test results with the full run.

## Offline methodology and scope

The frozen annotation dataset has 51 synthetic learner scenarios:
6 development cases (3 placement, 3 practice) and 45 test cases
(16 placement, 29 transitions). Practice code snippets do not overlap
between development and test sets. The placement scenarios use different
patterns of errors on the same production 24-question diagnostic.
The test cases cover all 12 objectives, prerequisite gating, diagnostic
exemption, progression, repeated errors, first errors, streak recovery,
the final mastery threshold, and completion.

Both systems receive the same diagnostic data, learner checkpoint and
deterministic grader. The baseline uses the declared curriculum order
with diagnostic exemptions and prerequisite checks, and advances after
three scheduled attempts at each level, without remediation. The adaptive
version uses the unchanged production diagnostic and adaptation policies.
The fixed baseline is therefore not penalized for having a different grader.

The unit of comparison is a one-step decision from a shared checkpoint.
Agreement requires the expected next action, objective and difficulty
to match. These checkpoints are controlled, synthetic inputs rather than
longitudinal observations. Some checkpoints are counterfactual for the
fixed schedule, so this is not a comparison of complete learner trajectories.
The cases deliberately stress adaptive rules and do not estimate the
prevalence of mistakes among real learners.

Reference outputs for the practice cases are independently checked by
running fixed authored Python programs with a timeout. Grade agreement
checks the annotated expected grade; misconception agreement checks the
annotated misconception IDs. Feedback-rule inclusion checks that the
authored rule is passed through to the learner; it does not independently
measure natural-language quality. The baseline shares these same results.

## Observed offline test results

| Metric | Adaptive | Fixed baseline |
|---|---:|---:|
| Decision agreement | 45/45 (100.00%) | 23/45 (51.11%) |
| Initial placement | 16/16 | 11/16 |
| Practice transition | 29/29 | 12/29 |
| Remediation when required | 13/13 | 0/13 |
| Premature advances (lower is better) | 0/19 | 15/19 |
| Shared deterministic grading | 29/29 | 29/29 |

Additional results: all 29 practice reference outputs verified, 29/29
misconception labels and feedback status checks agree, 29/29 streak checks
and 15/15 annotated active-misconception checks agree. Development cases
are reported separately and excluded from the test metrics.

The measured offline decision times are recorded in the JSON/CSV, but
cannot be interpreted as total system latency: the adaptive policy updates
a profile, whereas the fixed baseline simply moves its schedule. The offline experiment was run in a separate environment without local model services.
The offline regression console records eight locally executed test modules;
the UI/auth flow test mocks the renderer but uses real temporary SQLite.

## Live methodology

One synthetic intermediate checkpoint per objective, based on the test
placement cases. The actual LangGraph workflow diagnoses the profile,
requests a lesson through RAG and Ollama, generates an exercise with the
production registry, and assesses the independently computed output.
For each case, the JSON captures the full trace, actual output, model
and sources, focus alignment, worked-example check, planner/fallback
status, grade and next action, and duration. Fallbacks and errors count
separately rather than being presented as successful LLM calls.
A separate fault-injection case simulates unavailable RAG/planning and
checks the genuine recovery path. It is not a naturally observed outage.
No new model-generated code or student answer is executed: the tested
programs are from the fixed authored dataset or trusted code templates.

## Reported live results

The complete live run was subsequently executed on Windows on 27 December 2026
using Qwen3:1.7B and nomic-embed-text. The console reported:

- 12/12 completed scenarios with no errors and no normal-operation fallback.
- 12/12 successful live lessons, correct lesson focus and verified lesson examples.
- 12/12 correct exercise focus, verified outputs, correct grading and correct adaptation.
- 9/12 exercises required an LLM planner call; no exercise-planner fallback.
- 7.175 s mean preparation time (6.8215 s median).
- 0.0029 s mean assessment and adaptation time.
- The separate injected offline failure passed.

The raw report produced by that run is
`evaluation_results/adaptive_live_20261227T113943926254Z.json`.
Keep it with the synthetic evaluation evidence. Reported latencies are specific
to the tested local hardware and configuration.

## Limitations and reporting

The comparison demonstrates agreement with predefined pedagogical
decisions on synthetic cases. The annotations were prepared using AI
assistance and the project specification; they should be reviewed by the
team before claiming independent human labels. These results do not prove
improved learning, long-term retention, or generalization to real student
populations. A separate controlled learner study would be needed. Do not
invent live measurements or treat the earlier open-answer grader
experiments as current production results: open responses are not used in
the final exercise-generation route.

Source archive used for the original offline evaluation (not the final Git snapshot) SHA-256: 1f5758f26d112a2e96fa8bd3c137522602bcccd6adaa5c200334c2d8e4f931fa

Frozen dataset SHA-256: 678ffbd8ec93d7f6972e2af7ff195297e4b5d2ec67b1f4a2865556e2600dd33a
