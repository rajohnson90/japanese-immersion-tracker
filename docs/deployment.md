# Deployment

How the models are served and how to set the whole system up on a Mac from a fresh checkout. The "production environment" here is local: Ollama serves the models over HTTP on `localhost:11434`, and the desktop app calls it. Nothing leaves the machine, which matters because the log is personal data.

How each call works once it is running: [`inference-pipeline.md`](inference-pipeline.md). Why the tuned model exists and how it was trained: ADR 0003 and [`finetuning.md`](finetuning.md).

```mermaid
flowchart LR
    subgraph Mac["Your Mac"]
        APP["Desktop app (PySide6)<br/>uv run python -m src.main_window"]
        subgraph OLL["Ollama server, localhost:11434"]
            BASE["llama3.1:8b-instruct-q4_K_M<br/>extraction and fixed tools"]
            TUNED["japanese-sql-400<br/>LoRA-tuned, Q4_K_M"]
        end
        DB[("data/journal.db<br/>SQLite")]
    end
    APP -- "/v1 (OpenAI-compatible, via DSPy)" --> BASE
    APP -- "/api/chat (native, via httpx)" --> TUNED
    APP --> DB
```

## What is deployed

| Piece | What it is | Served from |
|---|---|---|
| Base model | Llama 3.1 8B Instruct, 4-bit GGUF (`llama3.1:8b-instruct-q4_K_M`), about 5 GB | Ollama library, `ollama pull` |
| Tuned model | The same base with a LoRA adapter fused in, re-quantized to Q4_K_M (`japanese-sql-400`), a 4.6 GB GGUF file | Built locally, loaded with `ollama create` |
| Server | Ollama, HTTP on `localhost:11434` | Started by the app if it is not running |
| App | Python 3.12+, PySide6 desktop app | `uv run python -m src.main_window` |
| Data | SQLite database, created on first start | `data/journal.db` (gitignored) |

## 1. Prerequisites

- A Mac. Apple silicon is required to train the adapter (MLX); running the app and Ollama only needs enough memory for an 8B 4-bit model. Training was done on a 32 GB Mac.
- [uv](https://docs.astral.sh/uv/) (installs Python 3.12 or newer on demand) and [Ollama](https://ollama.com).
- To train the tuned model: approved access to Llama 3.1 (Meta's license, requested through Hugging Face) and a logged-in Hugging Face CLI, because `mlx_lm.lora` downloads the gated base weights on its first run. Request access on the model page (huggingface.co/meta-llama/Llama-3.1-8B-Instruct), create a read token, then run `hf auth login` or set `HF_TOKEN`. Running the app does not need this, since Ollama supplies its own copy.
- To build the tuned model: `git`, and either `cmake` or llama.cpp (`brew install cmake` or `brew install llama.cpp`), plus about 40 GB of free disk while it builds (a 15 GB bf16 copy, an f16 GGUF of about 15 GB that is deleted at the end, and the final 4.6 GB Q4 GGUF).

## 2. Set up the app and base model

```bash
git clone https://github.com/rajohnson90/japanese-immersion-tracker.git
cd japanese-immersion-tracker
uv sync
ollama pull llama3.1:8b-instruct-q4_K_M
uv run pytest            # optional: unit and UI tests; the end-to-end tests also need Ollama running
```

At this point extraction and the "Fixed tools" mode of Ask Llama work. The "SQL model (tuned)" mode needs step 3.

## 3. Build the tuned model

The adapter files are large and are not in git (`finetune/adapters*/` is gitignored), so a fresh checkout trains its own. Run these from the repo root. Each script prints what it is doing, and `docs/finetuning.md` has the losses to expect.

```bash
# a. Train: 200 iterations, then 200 more resumed from the first run (about 16 s per iteration on a 32 GB Mac)
ITERS=200 finetune/train.sh
cp -R finetune/adapters finetune/adapters-200
ADAPTERS=finetune/adapters-400 RESUME=finetune/adapters-200/adapters.safetensors ITERS=200 finetune/train.sh

# b. Check that Ollama's prompt template matches the one used in training. It must print OK.
uv run --python 3.12 --no-project --with transformers --with jinja2 python finetune/check_template.py

# c. Fuse the adapter, convert to GGUF, quantize to Q4_K_M, and load into Ollama
NAME=japanese-sql-400 ADAPTERS=finetune/adapters-400 finetune/fuse_and_import.sh
```

What step c does (`finetune/fuse_and_import.sh`):

1. `mlx_lm.fuse --dequantize` merges the adapter into the 4-bit base and writes a bf16 model.
2. llama.cpp converts that to a GGUF file and quantizes it to Q4_K_M, the same level as the base model, so the baseline and the tuned model are compared fairly. (Ollama's own `--quantize` offers only int4 and int8, not Q4_K_M.)
3. `ollama create japanese-sql-400` loads it with `finetune/Modelfile`, which sets the chat template, the stop tokens, `temperature 0` and `num_ctx 4096`.

The template in the Modelfile must render prompts exactly as training did, including the default system header, otherwise accuracy drops quietly. That is what step b checks.

## 4. Verify the deployment

```bash
ollama list                                   # japanese-sql-400 and llama3.1:8b-instruct-q4_K_M should both appear
curl http://localhost:11434                   # prints "Ollama is running"
```

Call the tuned model through the same HTTP API the app uses. This is a bare smoke test; it shows the endpoint answers, not the model's accuracy:

```bash
curl http://localhost:11434/api/chat -d '{
  "model": "japanese-sql-400",
  "messages": [{"role": "user", "content": "Reply with the single word OK."}],
  "stream": false,
  "options": {"temperature": 0, "seed": 0, "num_predict": 20}
}'
```

The reply is JSON; the model's text is in `message.content`.

To make a real request, build the prompt the model was trained on (schema, rules, today's date, the question) and send it. This is what SQL mode does:

```bash
uv run python - <<'PY'
from datetime import date
from eval.prompt import BASELINE, build_prompt
from src.text_to_sql import generate_sql

prompt = build_prompt("How many hours of anime did I watch this year?", date.today(), BASELINE)
print(generate_sql(prompt))      # one SELECT statement on immersion_event, or the word UNANSWERABLE
PY
```

Measure accuracy with the evaluation commands in `docs/finetuning.md` and `docs/inference-pipeline.md` ("Measuring each pipeline").

## 5. Run the app

```bash
uv run python -m src.main_window
```

On start the app creates `data/journal.db` (or adds the `time_of_day` column to an older one), makes sure Ollama is running (it starts `ollama serve` itself if needed, and stops it on exit only if it started it), and configures DSPy once on the main thread. In the Ask Llama tab, the "Answer with" dropdown switches between Fixed tools and the SQL model; the choice is remembered in `data/settings.json`.

## The HTTP interfaces the app uses

All requests go to Ollama on `localhost:11434`; the app exposes no network interface of its own.

| Endpoint | Used by | Request | Reply |
|---|---|---|---|
| `GET /` | startup check (`src/ollama_manager.py`) | none | 200 and "Ollama is running" |
| `POST /v1/chat/completions` | extraction and Fixed tools, through DSPy (`src/prompt_optimization.py`) | OpenAI-style chat request with `temperature` 0, `max_tokens` 2048, 120 s timeout | `choices[0].message.content`, parsed as JSON by the app |
| `POST /api/chat` | SQL mode (`src/text_to_sql.py`) | `{"model", "messages": [{"role": "user", "content": prompt}], "stream": false, "options": {"temperature": 0, "seed": 0, "num_predict": 512}}` | `message.content`: one SQL statement, or `UNANSWERABLE` |

Errors the app turns into messages: HTTP 404 from `/api/chat` means the model name does not exist in Ollama; a connection error means Ollama is not reachable.

## Configuration

| Setting | Where | Default |
|---|---|---|
| Base model name | `OLLAMA_MODEL` in `src/prompt_optimization.py` | `llama3.1:8b-instruct-q4_K_M` |
| Tuned model name | `TUNED_MODEL` in `src/text_to_sql.py` | `japanese-sql-400` |
| Ollama address | `OLLAMA_API_BASE` in `src/prompt_optimization.py`, `OLLAMA_URL` in `src/text_to_sql.py` and `src/ollama_manager.py` | `http://localhost:11434` |
| Sampling, reply cap, timeout | `OLLAMA_TEMPERATURE`, `OLLAMA_MAX_TOKENS`, `OLLAMA_TIMEOUT_SECONDS` in `src/prompt_optimization.py`; the `options` in `src/text_to_sql.py` | 0, 2048 tokens, 120 s (SQL mode: 0, seed 0, 512 tokens, 120 s) |
| Ask Llama mode | `data/settings.json`, set from the dropdown | Fixed tools |
| Extraction prompt | `data/optimized_journal_extractor.json` | MIPROv2 output, ADR 0001 |

## Troubleshooting

| Symptom | Cause and fix |
|---|---|
| "Ollama has no model named 'japanese-sql-400'" | The tuned model was never built or has another name. Run step 3c, check `ollama list`, or switch Ask Llama to Fixed tools. |
| "Could not reach Ollama" | The server is not running and the app could not start it. Check that the `ollama` command works in a terminal. |
| `check_template.py` prints MISMATCH | The Modelfile template differs from the training template. Fix `TEMPLATE` in `finetune/Modelfile` and re-run step 3c; an unchecked mismatch lowers accuracy without any error. |
| First question after starting is slow | Ollama is loading the model into memory. Later calls are faster (see the latency table in `inference-pipeline.md`). |
| A call stops after 120 seconds | The timeout caught a stuck or runaway reply; the app shows an error and nothing is saved. Ask again. |
| "The query the model wrote was blocked" | The SQL guard stopped a statement that was not a single read of `immersion_event`. Nothing ran. Rephrase, or check the SQL under "See how" on a later answer. |
| `fuse_and_import.sh` says it needs cmake | Run `brew install cmake` (or `brew install llama.cpp`) and run it again. |
| `Exception ignored in ... filelock` while downloading | Harmless noise from the model download; the download completes. |
| The build runs out of disk | It needs about 40 GB free while building. The f16 file is deleted at the end; the 15 GB bf16 folder `finetune/fused` stays (gitignored) and can be deleted once the model is in Ollama. |
