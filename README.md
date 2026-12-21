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

## How to setup and train model

Needs a Mac with Apple silicon (the training runs on MLX), [Ollama](https://ollama.com), `uv`, and about 40 GB of free disk while the tuned model builds. Full steps, prerequisites and troubleshooting are in [`docs/deployment.md`](docs/deployment.md).

**Before training, get access to Llama 3.1.** The model is gated under Meta's Llama 3.1 license, so the training download fails until you have been approved:

1. Create a [Hugging Face](https://huggingface.co) account and request access to Llama 3.1 8B Instruct (accept the license on the model page at huggingface.co/meta-llama/Llama-3.1-8B-Instruct). Approval is granted by Meta and can take some time.
2. Create an access token with read permission at huggingface.co/settings/tokens.
3. Log in on the training Mac with `hf auth login` (install the CLI with `brew install hf` or `pip install -U huggingface_hub`), or export the token as `HF_TOKEN`. Check with `hf auth whoami`.

Approval is only needed for training. Running the app with the base model and the tuned model uses Ollama's copy (`ollama pull`) and does not need a Hugging Face login.

```bash
# 1. App and base model (enough for extraction and the "Fixed tools" mode)
git clone https://github.com/rajohnson90/japanese-immersion-tracker.git
cd japanese-immersion-tracker
uv sync
ollama pull llama3.1:8b-instruct-q4_K_M

# 2. Train the LoRA adapter: 200 iterations, then 200 more resumed from the first run
ITERS=200 finetune/train.sh
cp -R finetune/adapters finetune/adapters-200
ADAPTERS=finetune/adapters-400 RESUME=finetune/adapters-200/adapters.safetensors ITERS=200 finetune/train.sh

# 3. Check the chat template matches training (must print OK), then fuse, convert to GGUF,
#    quantize to Q4_K_M and load into Ollama as japanese-sql-400
uv run --python 3.12 --no-project --with transformers --with jinja2 python finetune/check_template.py
NAME=japanese-sql-400 ADAPTERS=finetune/adapters-400 finetune/fuse_and_import.sh
```

The first training run downloads the base weights (`mlx-community/Meta-Llama-3.1-8B-Instruct-4bit`) from Hugging Face automatically and caches them, so it needs an internet connection, a logged-in account (see above) and several GB of space. The adapters are not in git, so a fresh checkout trains its own. Expected losses and the evaluation results are in [`docs/finetuning.md`](docs/finetuning.md); to score the tuned model, run `uv run python -m eval.run_baseline --model japanese-sql-400 --prompt-version baseline-v1 --label tuned-seed`.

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
