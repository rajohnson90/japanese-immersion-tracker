# Japanese Immersion Tracker

An LLM-powered journal for logging Japanese immersion (reading, watching, playing). Describe what you consumed in plain language, and an agent turns it into structured log entries in a local database. A second feature, "Ask Llama", answers questions about the log by writing read-only SQL.

Final project for the LLM class (2026 fall cohort). Course homework lives in a separate repo (`llm-class-2026-fall-cohort`).

## What it does

- **Journal to records:** free-text entries become one record per episode or session (title, medium, minutes, date, time of day).
- **Ask Llama:** natural-language questions ("What series did I read the most from July to October?") are answered one of two ways: the model picks a fixed query tool, or the fine-tuned model writes read-only SQL that is run against a read-only connection.
- **Statistics and Immersion Log:** charts of immersion over time and a table of every logged event.

## Model setup

- Llama 3.1 8B Instruct, 4-bit quantized, served locally.
- Prompt optimization with DSPy (MIPROv2). No constrained sampling in the optimization work.

## Repo layout

| Path | Purpose |
| --- | --- |
| `src/` | PySide6 front end (tabs for Journal, Statistics, Ask Llama, Immersion Log) and the backend modules it needs: database, extraction, DSPy prompt setup, Ask Llama, Ollama manager |
| `tests/` | Unit and end-to-end tests for the code in `src/` |
| `data/` | Runtime assets: the optimized extractor, the journal dataset, and session JSON files for import. The app's `journal.db` is created here and is gitignored |
| `finetune/` | LoRA fine-tuning scripts (data prep, training, fuse and import into Ollama); see ADR 0003 |
| `docs/finetuning.md` | Baseline and post-fine-tuning text-to-SQL results |
| `docs/deployment.md` | Set up the app and models on a Mac, build the tuned model, verify it over HTTP, troubleshoot |
| `docs/inference-pipeline.md` | How each model call works: prompts, sampling settings, validation, and failure handling, with diagrams |
| `docs/adr/` | Architecture decision records, with an index and a list of open decisions |
| `docs/schema.sql` | Schema for `immersion_event`, including the `time_of_day` column |
| `eval/` | Text-to-SQL evaluation: seed questions, gold SQL, the seeded test-database generator and its checks, the generated datasets, and the scoring harness |
| `scripts/` | One-off and maintenance scripts: re-optimize the extraction prompt, relabel the extraction dataset, try the extractor on a sentence |

`src/` and `tests/` were copied from the `reed_johnson_assignment_11` branch of `llm-class-2026-fall-cohort` (working-tree version, including uncommitted changes at the time) and keep that layout, so modules import each other as `from src.database import ...`. Docstrings that cite "Decision N in the homework 10/11 ADR" refer to the ADRs in that homework repo, which are not copied here; ADR 0001 summarizes the ones that still matter.

## Ask Llama modes

The Ask Llama tab has an "Answer with" dropdown. **Fixed tools** is the original flow. **SQL model (tuned)** uses the fine-tuned `japanese-sql-400` Ollama model (build it with `finetune/fuse_and_import.sh`, see `docs/finetuning.md`). See ADR 0003.

## Run

```bash
uv sync
uv run python -m src.main_window
uv run pytest
```

Build the three seeded evaluation databases (written to `eval/databases/`, gitignored):

```bash
uv run python -m eval.build_databases
uv run python -m eval.validate_gold --show   # run all 42 gold queries and print the answers
uv run python -m eval.run_baseline --label baseline   # needs Ollama; record results in docs/finetuning.md
uv run python -m eval.build_dataset   # regenerate eval/datasets (train, validation, two test sets)
uv run python -m eval.run_tools --label tools-base   # needs Ollama; scores Ask Llama's Fixed tools mode on 36 questions
uv run python -m scripts.evaluate_extraction   # needs Ollama; per-field extraction scores, including time_of_day
```

The app starts Ollama itself if it is not already running. Python 3.12 or newer is required (`.python-version` pins the exact version this was developed with, 3.14).

## Status

All parts work end to end: journal extraction (with time of day), the validation window, Statistics, the Immersion Log, and both Ask Llama modes. The fine-tuned SQL model scored 85.2% on the in-distribution test and 42.0% on question types it never trained on (`docs/finetuning.md`). Extraction scored 0.900 on the test split after re-optimizing with `time_of_day` (ADR 0001). Decisions are in `docs/adr/`.
