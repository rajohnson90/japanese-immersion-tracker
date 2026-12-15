# Inference pipeline

How the app turns user input into model calls and back into something safe to show. There are three online pipelines (what runs while you use the app) and three offline ones (what produced the models and measured them). Everything runs locally through Ollama; nothing leaves the machine. Setup, building the tuned model, and the HTTP interfaces are in [`deployment.md`](deployment.md).

| Pipeline | Trigger | Model | Output the app trusts |
|---|---|---|---|
| 1. Journal extraction | Save on the Journal tab | Llama 3.1 8B Instruct, 4-bit (`llama3.1:8b-instruct-q4_K_M`) | A JSON list of records, shown for review before it is stored |
| 2. Ask Llama, Fixed tools | Ask, with "Fixed tools" selected | the same base model | A tool name and arguments, run as fixed, parameterized queries |
| 3. Ask Llama, SQL model | Ask, with "SQL model (tuned)" selected | `japanese-sql-400`, the LoRA-tuned Llama 3.1 8B | One SELECT statement, run under guardrails |

The app starts Ollama itself if it is not running (`src/ollama_manager.py`) and stops it on exit only if it started it. Every model call runs on a background `QThread`, so the window stays responsive.

## Settings at a glance

| | 1. Extraction | 2. Fixed tools | 3. SQL model |
|---|---|---|---|
| Model | `llama3.1:8b-instruct-q4_K_M` | same | `japanese-sql-400` (Q4_K_M GGUF) |
| Endpoint | Ollama's OpenAI-compatible `/v1`, through DSPy | same | Ollama's native `/api/chat`, through `httpx` |
| Prompt | DSPy signature plus the MIPROv2-optimized instructions in `data/optimized_journal_extractor.json` (no few-shot demos) | DSPy signature `SelectImmersionQueryTool` (`src/ask_llama.py`) | `baseline-v1` from `eval/prompt.py`: schema, answer rules, today's date and weekday, the question. It must match training |
| Temperature | 0 (`OLLAMA_TEMPERATURE` in `src/prompt_optimization.py`) | 0 | 0, seed 0 |
| Output length | `max_tokens` 2048 | `max_tokens` 2048 | `num_predict` 512 |
| Context | Ollama default | Ollama default | `num_ctx` 4096 (in the Modelfile) |
| Output format | JSON list, plain text | JSON object `{"tool", "arguments"}`, plain text | one SQL statement, or the word `UNANSWERABLE` |
| Request timeout | 120 s | 120 s | 120 s |
| Response cache | DSPy cache on (harmless at temperature 0: same request, same answer) | same | none |

## Sampling method and why

All three pipelines use **greedy decoding**: temperature 0, so each step takes the single most likely next token.

- **Why greedy.** Every task here has one right answer: SQL that returns the right rows, a tool call with the right arguments, a JSON record that matches the entry. Variety is a cost, not a benefit. A higher temperature occasionally picks a less likely token, which in SQL or JSON is a syntax error or a wrong column. Greedy output is also repeatable, so an evaluation number means something (the same input gives the same output on every run), and the same journal entry extracts the same way each time.
- **What it costs.** Retrying cannot help, because the same input gives the same output, so the app never retries a bad reply. It reports the failure (or, for extraction, shows the empty-result message) and the user corrects it in the validation window. Greedy decoding can also fall into a repeating loop, which is why every call has a token cap and a timeout.
- **Alternatives not used.** Sampling at temperature above 0 with several tries and a vote ("self-consistency") would likely fix a few errors, but costs several model calls per question on a local 8B model and gives up repeatability. Constrained decoding (forcing valid JSON or SQL grammar) was ruled out for the extraction work in ADR 0001; the checks happen after generation instead (JSON parse, the tool-name whitelist, the SQL guard).
- **Seed.** The SQL path also sends `seed: 0`. At temperature 0 it should change nothing; it is there so a run stays repeatable if the temperature is ever raised.
- **`top_k`, `top_p`, repeat penalty.** Not set; Ollama's defaults apply. At temperature 0 only the single most likely token is considered, so `top_k` and `top_p` cannot change the choice. The repeat penalty is the one default that can still matter. The evaluation ran with the same defaults as the app, so the measured scores include its effect, but it was not tuned or compared.
- **Reply caps.** `num_predict` 512 for SQL (a query is a few hundred tokens at most) and `max_tokens` 2048 for extraction and tools (a nine-record entry is about 600 tokens). They stop runaway output, not normal replies.

No constrained decoding is used for the model's output. DSPy's `ChatAdapter` has its JSON fallback on in the app (it only retries a reply that failed to parse); it was off during optimization (ADR 0001).

## 1. Journal extraction

```mermaid
flowchart TD
    A["Journal tab: free-text entry"] --> B["ExtractionWorker (background thread)"]
    B --> C["DSPy Predict: today + entry"]
    C --> D["Llama 3.1 8B via Ollama"]
    D --> E["entries_json (text)"]
    E --> F{"Valid JSON list?"}
    F -- no --> G["Empty list: 'No immersion entries detected'"]
    F -- yes --> H["Clean time_of_day: valid bucket or null; null if the entry has no time cue"]
    H --> I["Validation window: user edits, removes, confirms"]
    I --> J["Save: journal_entry + immersion_event rows"]
    B -. exception .-> K["Logged; controls restored, nothing saved"]
```

- **Input:** the entry text and today's date (the local date, as `YYYY-MM-DD`). The date lets the model resolve "yesterday" and "last Thursday".
- **Prompt:** the signature in `src/prompt_optimization.py` names the fields (`title`, `medium`, `minutes`, `date`, `time_of_day`). When the program is loaded, DSPy replaces its instructions with the optimized ones saved in `data/optimized_journal_extractor.json`, so editing the signature text has no effect until the optimizer is re-run (`scripts/optimize_extraction.py`).
- **Post-processing (`src/extraction.py`):** the reply must parse as a JSON list, otherwise the result is an empty list. Each record's `time_of_day` is reduced to a valid bucket or null; "evening", "tonight" and similar words become night, and anything unknown becomes null. If the entry text has no time-of-day cue (a word such as morning or tonight, or a clock time such as 7am), the value is set to null, because the model invents one for most records that do not state it.
- **Validation:** the user always reviews the records in the validation window before anything is stored. Medium and time of day are dropdowns restricted to the allowed values, and duration is a number box limited to 0-1000.
- **Failure handling:** an exception from the model call is caught in the worker and printed; the Save button is restored and nothing is written. Bad JSON becomes "No immersion entries detected" rather than an error.
- **Quality:** 0.868 on validation and 0.900 on the test split (field-weighted score, ADR 0001); invalid JSON 0.0%. `scripts/evaluate_extraction.py` breaks the score down per field, with `time_of_day` reported on its own: how often a stated time is right (as the model wrote it, and after the app's cleanup), and how often the model invents one when the entry gives none. Results: see "Measured results" below.

## 2. Ask Llama, Fixed tools

```mermaid
flowchart TD
    A["Ask tab: question"] --> B["AskLlamaWorker (background thread)"]
    B --> C["DSPy Predict: today + question"]
    C --> D["Llama 3.1 8B via Ollama"]
    D --> E["tool_call_json"]
    E --> F{"Known tool name?"}
    F -- no --> G["Error shown: unknown tool"]
    F -- yes --> H["Run the tool: fixed, parameterized SQL in database.py"]
    H --> I["Format a sentence or ranked list"]
    I --> J["Answer; 'See how' shows the tool and arguments"]
```

- **What the model decides:** only which of six tools to use (`hours_by_title`, `hours_by_medium`, `top_titles`, `top_mediums`, `busiest_month`, `busiest_year`) and its arguments (a date range, a title, a medium, a count). It never writes SQL.
- **Safety:** the SQL for each tool is fixed in `src/database.py` and takes its values as bound parameters. A wrong tool name is rejected before anything runs.
- **Failure handling:** unparsable JSON, a missing key, or wrong arguments raise an exception; the worker emits it and the tab shows "Sorry, I couldn't answer that: ...".
- **Limits:** six tools cannot answer everything (no time of day, no per-day averages), and the mode has no way to say "I cannot answer". That is why the SQL mode exists.
- **Quality:** `eval/run_tools.py` scores 36 questions (6 per tool, `eval/tool_questions.py`). A question is correct only if the model picks the right tool and the call returns the same results as the gold call on all three seeded databases, so a different date range that covers the same data still counts. Results: see "Measured results" below.

## 3. Ask Llama, SQL model

```mermaid
flowchart TD
    A["Ask tab: question"] --> B["Build the baseline-v1 prompt: schema + rules + today + question"]
    B --> C["Ollama /api/chat: japanese-sql-400, temperature 0, seed 0"]
    C --> D["Reply text"]
    D --> E["Strip markdown fences"]
    E --> F{"UNANSWERABLE?"}
    F -- yes --> G["Explain: the log cannot answer this; no SQL runs"]
    F -- no --> H{"Single SELECT or WITH? No forbidden keywords?"}
    H -- no --> X["Blocked: error shown"]
    H -- yes --> I["Read-only connection + authorizer: immersion_event only"]
    I --> J["'now' pinned to the local date; 200-row limit; 5 s timeout"]
    J --> K{"Ran?"}
    K -- error --> Y["Error shown: query did not run"]
    K -- ok --> L["Result table (capitalized titles); SQL under 'See how'"]
```

- **Prompt:** built by `eval/prompt.py` (`baseline-v1`) from `docs/schema.sql`, the answer rules, today's date and weekday, and the question. It is the same prompt the model was trained on, so changing it would make the model worse. The Ollama Modelfile reproduces the Llama 3.1 chat template exactly (checked by `finetune/check_template.py`).
- **Guardrails (`eval/sql_safety.py`, ADR 0002):** a text check (one statement, starts with SELECT or WITH, no INSERT/UPDATE/DELETE/DROP/PRAGMA/ATTACH and similar), a read-only SQLite connection, an authorizer that allows reads of `immersion_event` only, a 200-row limit, and a 5-second timeout. Any one of them tripping blocks the query. Model-written SQL can never change data.
- **Dates:** SQLite's `'now'` is UTC, so the app replaces it with the user's local date before running, which keeps "this month" correct in the evening.
- **Failure handling:** a missing model ("create it with `finetune/fuse_and_import.sh`"), an unreachable Ollama, a blocked query, or SQL that fails to run all show "Sorry, I couldn't answer that: ..." and nothing is changed.
- **Trust:** the SQL is shown under "See how" so a wrong answer can be spotted. On question types the model was trained on it scored 85.2% (strict execution match); on new types 42.0%, and there it can return a plausible wrong number (`docs/finetuning.md`).

## Offline pipelines

These produce and measure the models the online pipelines use.

```mermaid
flowchart LR
    subgraph Extraction prompt
        D1["data/journal_dataset.json: 300 cases"] --> O1["MIPROv2 (scripts/optimize_extraction.py)"]
        O1 --> P1["data/optimized_journal_extractor.json"]
    end
    subgraph SQL model
        T1["eval/templates.py: question + SQL templates"] --> T2["eval/build_dataset.py: train / validation / 2 test sets"]
        T2 --> T3["finetune/train.sh: LoRA on Llama 3.1 8B 4-bit (MLX-LM)"]
        T3 --> T4["finetune/fuse_and_import.sh: fuse, GGUF Q4_K_M, ollama create"]
        T4 --> T5["Ollama model japanese-sql-400"]
        T5 --> T6["eval/run_baseline.py: strict execution accuracy"]
    end
```

- **Extraction optimization (ADR 0001):** MIPROv2 on 150 training and 75 validation cases, temperature 0, the test split scored once. The metric is a field-weighted score with best-match record pairing and an F1-style penalty for missing or extra records.
- **SQL data and training (ADR 0002, 0003):** about 810 generated question and SQL pairs, each verified on seeded databases. LoRA: 16 layers, rank 8, batch 4, learning rate 5e-5, 400 iterations, loss on the SQL only.
- **Evaluation (ADR 0002):** a question counts only if its result matches the gold result on all three databases. The 42 hand-written seed questions and two generated test sets are run once on the final model. Results are in `docs/finetuning.md`.

### Extraction: why the prompt was not re-optimized

Re-running MIPROv2 with a "null unless stated" rule removed the model's made-up times (0.0% as written) but lowered title accuracy from 95.0% to 55.0%, because the optimizer kept demos in which the model's own outputs had a null title. The previous prompt was kept, and the app's cue check handles the made-up times instead (2.4% after the check). Details are in ADR 0001.

## Latency

Measured with `scripts/measure_latency.py` on the development Mac (Apple silicon, 32 GB), Ollama running locally, DSPy's response cache off, 10 different inputs per pipeline run one after another (2026-12-15).

| Pipeline | First call | Median | Mean | Fastest | Slowest |
|---|---|---|---|---|---|
| 1. Extraction (entry to cleaned records) | 10.6 s | 2.8 s | 3.0 s | 2.4 s | 4.7 s |
| 2. Fixed tools (model call only) | 3.5 s | 2.2 s | 2.2 s | 2.0 s | 2.5 s |
| 3. SQL model (question to rows, with guardrails) | 7.5 s | 1.8 s | 1.7 s | 0.8 s | 2.3 s |

The median, mean, fastest and slowest are over the nine calls after the first.

- **A normal call takes two to three seconds**, short enough that the app shows a spinner and stays responsive (each call runs on a background thread).
- **The first call is slower** because Ollama has to load the model into memory (10.6 s for the base model; 7.5 s for the tuned model). Ollama then keeps it loaded for a while. The two modes use two different models, so the first question after switching modes pays that load once. The 3.5 s first call for tools is smaller because the base model was already loaded by the extraction run before it.
- **SQL mode is the fastest** even though its prompt is the longest (schema and rules), because its reply is short, a single statement (the safety checks and the query were not timed separately, but they are plain SQLite calls on a small table). Extraction takes longer because it writes a JSON record for every item in the entry, so its time probably grows with the number of records; that was not broken out.
- **What makes it fast enough on a laptop:** the models are 4-bit (the tuned model is a 4.6 GB file instead of about 15 GB in bf16), temperature 0 needs no extra tries, replies are capped, and Ollama serves both models from memory without a network hop. The Q4_K_M level was chosen to match the base model so the comparison is fair; the effect of other quantization levels on speed or accuracy was not measured.
- **Caveats:** one machine, ten calls per pipeline, and nothing else controlled for, so treat these as typical values, not benchmarks. Throughput under several simultaneous requests was not measured; this is a single-user desktop app.

## Measuring each pipeline

| Pipeline | Command | What it reports |
|---|---|---|
| 1. Extraction | `uv run python -m scripts.evaluate_extraction --split test` | Per-field accuracy, records missing or extra, invalid JSON, and `time_of_day` recall and false-positive rate |
| 2. Fixed tools | `uv run python -m eval.run_tools --label tools-base` | Accuracy, tool-choice accuracy, per-tool counts, and each question's tool call |
| 3. SQL model | `uv run python -m eval.run_baseline --model japanese-sql-400 --prompt-version baseline-v1 --dataset eval/datasets/test_in_distribution.jsonl --label tuned-400-test-in-dist` | Strict execution accuracy (see `docs/finetuning.md`) |
| Latency, all three | `uv run python -m scripts.measure_latency --runs 10` | First call, median, mean, fastest and slowest seconds per pipeline |

All three need Ollama running. Run the test split / test sets once per prompt or model; do not tune against them.

## Measured results

| Pipeline | Result | Source |
|---|---|---|
| 1. Extraction, field-weighted score | 0.868 validation, 0.900 test | ADR 0001 |
| 1. Extraction, per field (test split) | title 95.0%, medium 88.8%, minutes 100.0%, date 96.2%; `time_of_day` correct 97.4% when stated (after cleanup), but the model invents one for 58.5% of records that state none, as written. With the app's cue check that is 2.4% (1 of 41), and correct-when-stated stays 97.4% | `scripts.evaluate_extraction` |
| 2. Fixed tools, 36 questions | 28/36 correct (77.8%); right tool 88.9%. Per tool: hours_by_medium 6/6, busiest_month 6/6, busiest_year 5/6, top_titles 5/6, top_mediums 4/6, hours_by_title 2/6 | `eval.run_tools` (2026-12-15, base model, temperature 0) |
| 3. SQL model | 85.2% in-distribution, 42.0% unseen types, 97.6% on the 42 seed questions | `docs/finetuning.md` |

### What the fixed-tools run showed

The 8 misses (see the per-question table in `eval/results/tools-base.md`) fall into four groups:

- **Japanese titles get garbled (3 of the 4 `hours_by_title` misses).** Asked about 半沢直樹, 葬送のフリーレン and コンビニ人間, the model copied the title into its JSON wrongly: different characters (`後後本游`, `かわうパラビストムストィショナ`) or a broken `\u` escape that is not valid JSON. English titles were copied correctly. Because a title must match exactly, one wrong character returns 0 hours. The SQL mode does not have this problem in the same way, since its training included these titles.
- **"Last year" gets today as its end date (2 questions).** The model wrote `2025-01-01` to `2026-12-16` for "last year" in two questions, which includes this year's data. (A third "last year" question passed only because the model's end date, 2026-01-01, happened to add no data.)
- **Ranking questions with no count get the wrong tool (2 questions).** "Which medium do I spend the most time on?" became `hours_by_medium` with medium `other`, and "Rank all my media types" became `hours_by_medium` with all seven names joined by commas, instead of `top_mediums`.
- **An invented argument (1 question).** For "Was 2025 or 2026 my bigger year?" the model added an `other` argument that `busiest_year` does not take, so the call failed.

This is a different question set from the SQL evaluation, so 77.8% here is not comparable to the SQL model's 85.2%. It does show the fixed-tools mode is reasonable for plain questions (medium totals and busiest month or year: 17 of 18) and weak for exact titles written in Japanese.

## Known limits

1. **Fixed tools mishandles Japanese titles** (see above), which is most of the titles in this log.
2. **Fixed tools cannot decline.** It must pick one of the six tools even when none fits, so it always returns an answer, sometimes to a different question than the one asked. The SQL mode can reply `UNANSWERABLE`.
3. **SQL mode on new question shapes** is unreliable (42.0% on types it never trained on) and can return a plausible wrong number; the SQL under "See how" is there to check it.
