# Fine-tuning record: text-to-SQL for "Ask Llama"

Running record of how well the model writes SQL for the immersion log, before and after each change. The evaluation design is in `docs/adr/0002-text-to-sql-evaluation.md`. The question this file answers: **is fine-tuning worth it?**

## How to measure

```bash
ollama pull llama3.1:8b-instruct-q4_K_M          # once
uv run python -m eval.run_baseline --label baseline
```

- Sends each of the 42 seed questions (`eval/seed_questions.md`) to the model once: temperature 0, seed 0, zero-shot prompt in `eval/prompt.py` (schema + answer rules + pinned today, 2026-12-16).
- Runs each reply on the three seeded databases (`eval/databases`, seeds 101, 202, 303) under the safety guardrails in `eval/sql_safety.py`, and compares to the gold SQL in `eval/gold_queries.py`.
- **Score:** a question counts only if its result matches the gold result on all three databases (strict execution match). Near-misses score 0.
- Also reported: unrunnable-SQL rate, unsafe-SQL rate, outcome counts, per-category and per-database accuracy.
- Writes `eval/results/<label>.json` (every reply, SQL, and failure details) and `<label>.md` (summary). `eval/results/` is gitignored, so copy the summary below.

Pick the prompt with `--prompt-version baseline-v1` (zero-shot) or `--prompt-version v2-fewshot` (default). Use `--only 1,7,40` for a quick trial. Use a new `--label` for every run.

### Outcome meanings

| Outcome | Meaning |
|---|---|
| correct | Matches gold on all three databases |
| wrong_rows | Runs, wrong values or row set (or wrong order when the gold query is ordered) |
| wrong_columns | Runs, but a different number of columns than gold |
| unrunnable | SQL error, no SQL, or timeout |
| unsafe | Blocked by a guardrail (not a single read of `immersion_event`) |
| wrong_unanswerable | Said `UNANSWERABLE` for an answerable question, or wrote SQL for an unanswerable one |

## Decision rule

Fine-tune only if prompt-level work plateaus. Suggested order:

1. Baseline (this file, below).
2. Prompt improvements (few-shot examples, clearer rules, a worked date table) and re-measure.
3. Fine-tune (LoRA-style) on a generated set only if the best prompt is still under the 75% goal. Compare on the same 42 questions plus the held-out generated test set.

The target was set on 2026-12-12, after seeing the baseline (33%) and prompt v2 (45%) on the 42 seed questions, but before any run on the held-out generated set. Judge the final result against these on the held-out set, not the seed set.

- **Goal: 75% strict accuracy.** The minimum that counts as success.
- 80-85%: very good.
- Above 90%: exceptional.
- 100% would be ideal but is not expected from an 8B model.

## Results

| Run | Model | Prompt | Strict accuracy | Unrunnable | Unsafe | Date |
|---|---|---|---|---|---|---|
| baseline (scoring v1, superseded) | llama3.1:8b-instruct-q4_K_M | baseline-v1 | 11/42 (26.2%) | 4.8% | 2.4% | 2026-12-12 |
| **baseline (scoring v2, use this)** | llama3.1:8b-instruct-q4_K_M | baseline-v1 | **14/42 (33.3%)** | 4.8% | 2.4% | 2026-12-12 |
| prompt v2 | llama3.1:8b-instruct-q4_K_M | v2-fewshot | 19/42 (45.2%) | 0% | 0% | 2026-12-12 |

### Scoring change after the first run

The first run scored 11/42. Two scoring rules changed afterwards, and the same saved replies were re-scored (`--rescore baseline --label baseline-rescored`, no new model call) so the baseline matches the rules that every later run will use. The model, prompt (`baseline-v1`), and replies are unchanged. The score is now **14/42 (33.3%)**.

1. `'now'` (and `CURRENT_DATE`) in model SQL is pinned to 2026-12-16 when the SQL runs. The app runs on the real date, where `date('now')` is correct, so the model should write dates relative to `'now'`. The gold SQL is written that way too (no hard-coded year), so fine-tuning data teaches the same habit. Gold answers are identical to the earlier literal-date version on all three databases. Fixed: Q29.
2. Equivalent result shapes score. A label-only answer to a single-winner question (Q11, Q28, Q30, Q31, Q32) matches the label column of gold. A comparison returned as one wide row, with columns named after the items (`AS novel`, `AS manga`), matches a gold with one row per item. Fixed: Q30, Q33.

The detailed results below are from the first scoring pass; the per-question table in `eval/results/baseline-rescored.md` is the current one.

### Baseline (first scoring pass)

- Model: `llama3.1:8b-instruct-q4_K_M`; prompt `baseline-v1`; temperature 0, seed 0; pinned today 2026-12-16; run 2026-12-12 10:03
- Strict execution accuracy: **11/42 (26.2%)**
- Unrunnable SQL: 4.8%; unsafe SQL: 2.4%
- Outcomes: correct 11, unrunnable 2, unsafe 1, wrong_columns 2, wrong_rows 24, wrong_unanswerable 2
- Per-database accuracy (information only): 101: 32.5%, 202: 30.0%, 303: 27.5%

| Category | Correct |
|---|---|
| Totals | 2/6 |
| Title filters | 2/3 |
| Rankings | 1/6 |
| Counts | 1/4 |
| NULL titles | 2/2 |
| Explicit date ranges | 0/4 |
| Relative dates | 0/4 |
| Time patterns | 0/3 |
| Comparisons | 1/4 |
| Averages and extremes | 1/3 |
| No-data and unanswerable | 1/3 |

| Q | Outcome | Question |
|---|---|---|
| 1 | correct | Hours of anime watched this year. |
| 2 | wrong_rows | Total hours of reading in June and July. |
| 3 | correct | Hours of video games played from July until end of the year. |
| 4 | wrong_rows | How much time did I spend reading manga in September? |
| 5 | wrong_rows | how long did I spen don manga in july? |
| 6 | wrong_rows | How much did I readI n jun? |
| 7 | correct | How much time did I play Tales of Vesperia? |
| 8 | wrong_rows | How long did I spend reading 灰と幻想のグリムガル, Vol. 4? |
| 9 | correct | How many days did I play somnium files? |
| 10 | wrong_rows | Top two video games this year. |
| 11 | wrong_rows | My most played video game from Jun to sept. |
| 12 | unsafe | The four things I read the most the first three months this year. |
| 13 | correct | Top 3 media by hours. |
| 14 | wrong_rows | My top 3 media by days spent immersing. |
| 15 | wrong_rows | Which are the 4 things I spent the most time reading this year? |
| 16 | correct | How many different things did I read this year? |
| 17 | wrong_rows | Howm any days did I play games from july to sept/ |
| 18 | wrong_rows | Number of days spent reading manga this summer |
| 19 | unrunnable | Amt of unique games played |
| 20 | correct | Whata re the Top 2 media with a title by hours this year. |
| 21 | correct | What are the 3 manga with a recorded name that I spent the most time reading this year |
| 22 | wrong_rows | What things did I immerse in during my family vacation from july 21 to july 31st? |
| 23 | wrong_rows | What was I reading from Feb 4 to Marc 5th |
| 24 | wrong_rows | What was I reading from Feb 5, 2025 to Feb 24, 2025? |
| 25 | wrong_columns | What have I immersed in since August 12th? |
| 26 | wrong_rows | What have I read in the past 30 days? |
| 27 | wrong_rows | How much anime did I watch last week? |
| 28 | wrong_rows | What is my most immersed source since the start of last month? |
| 29 | wrong_rows | Number of different titles immersed in during the last 3 months |
| 30 | wrong_columns | When am I most likely to play a video game? |
| 31 | wrong_rows | What day of the week am I immersing the least? |
| 32 | wrong_rows | Best day of week for immersion |
| 33 | wrong_rows | Amoutn of time spend reading this year books vs manga |
| 34 | unrunnable | How much have I read this month vs last month? |
| 35 | correct | How much more did I watch anime than drama? |
| 36 | wrong_rows | Did I spend more days reading novels or watching anime |
| 37 | correct | Average amount of time per novel reading session |
| 38 | wrong_rows | Longest immersion session for any kind of reading. |
| 39 | wrong_rows | What is my average immersion per day on active days |
| 40 | correct | How many days reading in 2023? |
| 41 | wrong_unanswerable | What was my favorite book this year? |
| 42 | wrong_unanswerable | How many pages did I read in June? |

### Failure notes

31 of the 42 questions failed, and a failed question can fall in more than one group below. Failure details are from `eval/results/baseline.json`.

| Failure type | Questions | What happened |
|---|---|---|
| Invented the year | 2, 4, 5, 6, 11, 12, 17, 18, 22, 23, 25 | Used 2023 or 2024 even though the prompt gives today as 2026-12-16. Most of the empty or `NULL` results come from this. |
| Used `DATE('now')` instead of the given date | 26, 27, 28, 29, 34 | Fine for the app, so it is now accepted (see scoring change above). These still fail for other reasons, except Q29, which now passes. |
| Wrong result shape | 10, 11, 28 (returned `medium`, not `title`), 23, 24, 26 (returned a `SUM`, not a title list), 25 (extra columns, no `DISTINCT`), 30 (label only, no total), 33 (one row with two columns, not one row per medium) | The SQL often answers a different question than the one asked. |
| Wrong grouping or measure | 14 (sum of minutes, not distinct days), 31, 32 (used `time_of_day`, not weekday), 38 (sum per title, not the longest single session), 39 (average per row, not per active day) | Misread what to aggregate. |
| `AND`/`OR` precedence | 2, 6, 18 | Unparenthesized `OR` lets rows from other months or media through. |
| Schema errors | 19 and 34 (no `FROM` clause), 12 (joined `journal_entry`, blocked by the guard) | Invented or malformed SQL. |
| Added a wrong filter | 8 (`medium = 'manga'` for a novel), 15 (did not exclude `NULL` titles) | Extra or missing conditions. |
| Never says `UNANSWERABLE` | 41, 42 | Wrote SQL for a favorite book and a page count. |

What it did well: single-aggregate questions with a clear medium and period (1, 3), title lookups (7, 9), `NULL`-title rankings (20, 21), simple counts (16), and the zero-result question (40).

Takeaways:

- The largest group is date handling. A rule in the prompt was not enough, so a worked date table or a few examples would likely help. This is a prompt-level fix to try first.
- Result shape is the second largest. The prompt states the shapes in words, and the 8B model does not follow them. Examples should fix much of it, and fine-tuning would also.
- `UNANSWERABLE` and `AND`/`OR` precedence are small, targeted gaps. They are the kind of thing training data covers well.

Decided after this run: `date('now')` is the preferred way to write dates (pinned during evaluation), label-only answers pass for single-winner questions, and a wide comparison row passes when its columns are named for the items. See "Scoring change after the first run".


### Prompt v2 (`v2-fewshot`)

```bash
uv run python -m eval.run_baseline --prompt-version v2-fewshot --label prompt-v2
```

- Model: `llama3.1:8b-instruct-q4_K_M`; prompt `v2-fewshot`; temperature 0, seed 0; pinned today 2026-12-16; run 2026-12-12 11:16
- Strict execution accuracy: **19/42 (45.2%)**
- Unrunnable SQL: 0.0%; unsafe SQL: 0.0%
- Outcomes: correct 19, wrong_columns 4, wrong_rows 17, wrong_unanswerable 2
- Per-database accuracy (information only): 101: 47.5%, 202: 47.5%, 303: 47.5%

| Category | Correct |
|---|---|
| Totals | 4/6 |
| Title filters | 3/3 |
| Rankings | 3/6 |
| Counts | 4/4 |
| NULL titles | 1/2 |
| Explicit date ranges | 0/4 |
| Relative dates | 2/4 |
| Time patterns | 0/3 |
| Comparisons | 0/4 |
| Averages and extremes | 1/3 |
| No-data and unanswerable | 1/3 |

| Q | Outcome | Question |
|---|---|---|
| 1 | correct | Hours of anime watched this year. |
| 2 | correct | Total hours of reading in June and July. |
| 3 | wrong_rows | Hours of video games played from July until end of the year. |
| 4 | wrong_rows | How much time did I spend reading manga in September? |
| 5 | correct | how long did I spen don manga in july? |
| 6 | correct | How much did I readI n jun? |
| 7 | correct | How much time did I play Tales of Vesperia? |
| 8 | correct | How long did I spend reading 灰と幻想のグリムガル, Vol. 4? |
| 9 | correct | How many days did I play somnium files? |
| 10 | correct | Top two video games this year. |
| 11 | correct | My most played video game from Jun to sept. |
| 12 | wrong_rows | The four things I read the most the first three months this year. |
| 13 | correct | Top 3 media by hours. |
| 14 | wrong_rows | My top 3 media by days spent immersing. |
| 15 | wrong_rows | Which are the 4 things I spent the most time reading this year? |
| 16 | correct | How many different things did I read this year? |
| 17 | correct | Howm any days did I play games from july to sept/ |
| 18 | correct | Number of days spent reading manga this summer |
| 19 | correct | Amt of unique games played |
| 20 | wrong_rows | Whata re the Top 2 media with a title by hours this year. |
| 21 | correct | What are the 3 manga with a recorded name that I spent the most time reading this year |
| 22 | wrong_rows | What things did I immerse in during my family vacation from july 21 to july 31st? |
| 23 | wrong_rows | What was I reading from Feb 4 to Marc 5th |
| 24 | wrong_columns | What was I reading from Feb 5, 2025 to Feb 24, 2025? |
| 25 | wrong_rows | What have I immersed in since August 12th? |
| 26 | wrong_rows | What have I read in the past 30 days? |
| 27 | correct | How much anime did I watch last week? |
| 28 | wrong_rows | What is my most immersed source since the start of last month? |
| 29 | correct | Number of different titles immersed in during the last 3 months |
| 30 | wrong_rows | When am I most likely to play a video game? |
| 31 | wrong_rows | What day of the week am I immersing the least? |
| 32 | wrong_rows | Best day of week for immersion |
| 33 | wrong_columns | Amoutn of time spend reading this year books vs manga |
| 34 | wrong_columns | How much have I read this month vs last month? |
| 35 | wrong_rows | How much more did I watch anime than drama? |
| 36 | wrong_columns | Did I spend more days reading novels or watching anime |
| 37 | wrong_rows | Average amount of time per novel reading session |
| 38 | wrong_rows | Longest immersion session for any kind of reading. |
| 39 | correct | What is my average immersion per day on active days |
| 40 | correct | How many days reading in 2023? |
| 41 | wrong_unanswerable | What was my favorite book this year? |
| 42 | wrong_unanswerable | How many pages did I read in June? |

Prompt v2 scores **19/42 (45.2%)**, up from 14/42. Unrunnable and unsafe SQL both dropped to 0%, and the year, `AND`/`OR`, and join mistakes are gone. Counts went 1/4 to 4/4 and title filters 2/3 to 3/3. Some questions that passed before now fail (Q3, Q20, Q35, Q37), so the gain is not purely additive.

#### What still fails (23 questions)

| Failure type | Questions | What happened |
|---|---|---|
| Copies an example instead of reasoning | 41, 42 (wrote the podcast-count SQL and a last-month query instead of `UNANSWERABLE`), 25 and 28 (filtered `medium = 'other'`, copied from the podcast example), 12, 15, 22, 24 (restricted to `novel` or `novel`/`manga` wrongly, from the novel example) | The 8B model anchors on example text. Examples fix some patterns and plant new mistakes. |
| Comparisons never use `GROUP BY` | 33, 34, 36 (single number, no label) and 35 (an unrelated 7-day window, so `NULL`) | 0/4 even with a comparison example. |
| Time patterns | 30 (summed all game minutes, no grouping), 31 (nonsense `COUNT`), 32 (right weekday `CASE` but filtered to reading) | 0/3. The weekday example helped only for the syntax. |
| Wrong medium filter | 4 ("reading manga" became novel and manga), 37 (average per novel session used novel and manga, per day), 38 (sum per title, not the longest session), 20 (grouped by title, not medium) | The right shape with the wrong filter or measure. |
| Wrong date window | 3 (plus or minus 6 months), 14 (added `title IS NOT NULL`, which dropped days) | Date forms are mostly right now, but the model still invents windows and extra filters. |
| List returned as a count or with duplicates | 26 (`COUNT` instead of titles), 23 (no `DISTINCT`) | Misses the "list" shape. |

Takeaways:

- Prompt changes fixed the mechanical problems (syntax, year, joins, safety). The remaining failures are mostly about picking the right filter, grouping, and shape for a question. That is learned behavior, and the 8B model is weakest at it in context.
- More examples will not fix this cleanly. They fix one question and cause another by being copied, so further tuning on the 42 seed questions mostly overfits the test set.
- This is the case where LoRA is expected to help most: many varied question-and-SQL pairs teach the filter and shape choices directly, without relying on examples in the prompt.

What changed from `baseline-v1` (aimed at the failure groups above):

- Date cheat-sheet with ready-made forms: this year and month spans written against `'now'` (fixes the invented year), past N days, last N months, last week, last month, this month, and weekday names.
- Rules to use `IN` or parentheses when mixing `AND` and `OR`, always write `FROM immersion_event` with no joins, and always exclude NULL titles in title lists.
- Shape rules for totals, rankings, lists, and comparisons, and a clearer list of things that are `UNANSWERABLE`.
- 12 worked examples, none from the 42 seed questions (checked by a test). They teach the same patterns, so the seed score will be somewhat optimistic. Treat the held-out generated set as the clean measure, and compare prompt v2 to the baseline on the seed set only as a rough guide.

### Generated dataset

`eval/datasets/` holds about 800 generated question and SQL pairs (see ADR 0002, "Dataset plan"): `train` (484), `validation` (88), `test_in_distribution` (88), and `test_unseen_types` (150). The target above is judged on the two test sets. Run a prompt on a set with:

```bash
uv run python -m eval.run_baseline --prompt-version v2-fewshot \
    --dataset eval/datasets/test_in_distribution.jsonl --label v2-test-in-dist
uv run python -m eval.run_baseline --prompt-version v2-fewshot \
    --dataset eval/datasets/test_unseen_types.jsonl --label v2-test-unseen
```

| Run | Prompt | Seed set (42) | In-distribution test | Unseen-type test |
|---|---|---|---|---|
| baseline-v1 | baseline-v1 | 14/42 (33.3%) | _not run_ | _not run_ |
| prompt v2 | v2-fewshot | 19/42 (45.2%) | 26/88 (29.5%) | 50/150 (33.3%) |

#### Prompt v2 on the held-out sets (run 2026-12-12)

Prompt v2 scores **29.5%** on the in-distribution test (26/88, after the wording fix below) and **33.3%** on the unseen-type test, against 45.2% on the 42 seed questions. As expected, the seed score was optimistic: v2's cheat-sheet and examples were written after studying those failures. **The honest estimate for v2 is roughly 30%, far below the 75% goal.** Unrunnable SQL is about 1%, and unsafe SQL is 0%, so the remaining errors are wrong answers, not broken SQL.

By query type (in-distribution test, 4 questions per type; the unseen test has 30 per type):

| Result | Types |
|---|---|
| 0/4 | total_title, first_last, busiest_day, sessions, compare_time, compare_days, how_much_more, month_vs_month, avg_session, unanswerable |
| 1/4 | top_title, top_media, best_time_of_day, weekday, longest_session |
| 2/4 | total, top_titles, distinct_titles, list_titles |
| 3-4/4 | days (3), days_title (4), no_data (4) |
| Unseen types | year_vs_year 0/30, missing_title 3/30, sessions_title 5/30, time_of_day_total 21/30, avg_per_day 21/30 |

What the failures show (details in `eval/results/v2-test-*.json`):

- **Comparisons never work (0/46 across both sets).** The model returns one total, not one row per item. It almost never writes `GROUP BY medium` or `GROUP BY` month or year unless the prompt example matches closely.
- **It substitutes the wrong measure.** Counting questions use `COUNT(DISTINCT title)` or `COUNT(DISTINCT timestamp)` where `COUNT(*)` is needed (sessions, missing titles: 8/60 correct). "Average session" is computed per day, not per row. "First/last time" becomes a `COUNT`.
- **It adds or invents media filters.** "Podcasts and YouTube" became `medium IN ('other', 'game')` or `'other', 'film'`, and "books" often became `'other'`.
- **It keeps habits from the examples:** it defaults to "this year" for questions with no period, and it never replies `UNANSWERABLE` (0/4 on the in-distribution set, even for an obvious "which movie should I try next").
- **Where it does well:** simple filters with a time-of-day or active-day average (21/30 each on the unseen set), no-data questions, and day counts.

These are exactly the habits that more prompt examples would patch one at a time, while training on a few hundred varied pairs should teach them together. This supports the next step: LoRA fine-tuning.

Dataset note: after this run I changed the "hours" wording in the `top_media` template from "by time" to "by number of hours", because "time" alone means minutes (ADR 0002) and the gold used hours. This changes four questions (two validation, two test: `test-top_media-02-a` and `-b`); the SQL in every file is unchanged. Those two questions now pass, so the in-distribution score rose from 24/88 (27.3%) to 26/88 (29.5%) on the rerun. Nothing else changed.

### After fine-tuning

Plan and decisions: `docs/adr/0003-lora-fine-tuning-text-to-sql.md`. Everything runs on your Mac; scripts are in `finetune/`. This needs a Mac with Apple silicon (MLX requires it) and a 32 GB Mac is assumed below; it won't run on an Intel Mac.

**1. Train** (about 360 iterations; expect tens of minutes to a couple of hours on a 32 GB Mac):

```bash
finetune/train.sh                # prepares data, then runs mlx_lm.lora
ITERS=40 finetune/train.sh       # optional 40-iteration smoke test first
```

It downloads `mlx-community/Meta-Llama-3.1-8B-Instruct-4bit` (about 4.5 GB) on first use and writes `finetune/adapters/`. Watch the log lines: `Train loss` should fall, and `Val loss` (every 40 iterations) should fall and then flatten or rise. Pick the checkpoint with the lowest validation loss. Paste the loss lines into the table below. If memory runs out, lower the batch size (`--batch-size 2`) or `--num-layers 8` in `train.sh`.

**2. Check the chat template** (one time, before trusting any score):

```bash
uv run --python 3.12 --no-project --with transformers --with jinja2 python finetune/check_template.py
```

It must print `OK`. If it prints `MISMATCH`, send me the output and I will fix the `TEMPLATE` in `finetune/Modelfile`.

**3. Fuse and load into Ollama** (use the best iteration, for example `200`; no argument uses the last one):

```bash
finetune/fuse_and_import.sh 200          # creates the Ollama model "japanese-sql" (q4_K_M)
# Needs ~40 GB free disk and cmake (brew install cmake) or llama.cpp (brew install llama.cpp).
# It clones llama.cpp into finetune/llama.cpp. Ollama's own --quantize cannot make q4_K_M.
ollama run japanese-sql                  # optional quick look
```

The model the app actually calls is `japanese-sql-400` (`src/text_to_sql.py`'s `TUNED_MODEL`), built from the final iteration-400 adapter rather than a checkpoint number:

```bash
NAME=japanese-sql-400 ADAPTERS=finetune/adapters-400 finetune/fuse_and_import.sh
```

**4. Measure** with the same prompt as the baseline, so the only thing that changed is the model:

```bash
uv run python -m eval.run_baseline --model japanese-sql --prompt-version baseline-v1 --label tuned-seed
uv run python -m eval.run_baseline --model japanese-sql --prompt-version baseline-v1 \
    --dataset eval/datasets/test_in_distribution.jsonl --label tuned-test-in-dist
uv run python -m eval.run_baseline --model japanese-sql --prompt-version baseline-v1 \
    --dataset eval/datasets/test_unseen_types.jsonl --label tuned-test-unseen
```

Paste the summaries and fill in the table. Run each test set once per candidate model; do not tune against the test sets (use validation loss).

#### Smoke test: checkpoint 40 on the validation set (2026-12-12)

The whole pipeline ran end to end (train, fuse, llama.cpp quantize to Q4_K_M, Ollama, evaluation), so it works. After only 40 of the planned iterations (about 160 of 484 examples, one third of an epoch), the tuned model scored **52/88 (59.1%)** on `validation.jsonl`, with 0% unrunnable and 0% unsafe SQL. Validation loss went from 1.343 to 0.093 over those 40 iterations (train loss 0.081).

This is on the validation set, which is verified on the training databases (seeds 404, 505, 606), so it is not directly comparable to the test-set numbers. It is the number to use for choosing between checkpoints.

| Category | Correct |
|---|---|
| Title filters | 12/12 |
| Counts | 10/12 |
| Rankings | 10/16 |
| Comparisons | 8/16 |
| Averages and extremes | 4/8 |
| Time patterns | 3/8 |
| Totals | 3/4 |
| Lists | 2/4 |
| No-data and unanswerable | 0/8 |

What is still wrong at iteration 40, as expected for an early checkpoint of a rare category:

- **Never answers `UNANSWERABLE`** (0/4) and **ignores an explicit year** such as 2023 (0/4 no-data): the rare types have barely been seen yet.
- **Adds a time window nobody asked for.** "Top 3 media by time" became `BETWEEN date('now', '-3 months') AND date('now')`, and "Which day did I spend the most time watching anime?" got a last-3-months window. This is the model's habit of defaulting to a recent period (no period means all time).
- Longest session is still computed as `SUM(duration)` per title, and the weekday `CASE` drops one day.

All of these are patterns more training should fix, so the next run is longer (`ITERS=200`) and the checkpoints are compared on validation accuracy.

#### Training run record

First run (2026-12-12): 200 iterations, batch 4, 16 layers, rank 8, learning rate 5e-5, base `mlx-community/Meta-Llama-3.1-8B-Instruct-4bit`, data train 484 and validation 88. Each validation pass is the 88 validation questions' token loss.

| Iteration | 1 | 40 | 80 | 120 | 160 | 200 |
|---|---|---|---|---|---|---|
| Val loss | 1.343 | 0.093 | 0.060 | 0.026 | 0.031 | **0.019** |
| Train loss (nearest log line) | n/a | 0.081 | 0.070 | 0.022 | 0.023 | 0.015 |

Validation loss was still falling at 200, with train and validation close together (no sign of overfitting yet), so training was continued for another 200 iterations from the iteration-200 adapter (below). Adapters are kept in `finetune/adapters-200` and `finetune/adapters-400`.

Continued run (to iteration 400), same settings, resumed from the iteration-200 adapter. Its step numbers restart at 1, so its iteration 40 is overall iteration 240:

| Overall iteration | 200 | 240 | 280 | 320 | 360 | 400 |
|---|---|---|---|---|---|---|
| Val loss | 0.019 | 0.042 | 0.036 | 0.015 | 0.033 | **0.011** |
| Train loss (nearest log line) | 0.015 | 0.054 | 0.035 | 0.017 | 0.022 | 0.008 |

Validation loss at the start of the continued run was 0.018, matching the 0.019 at the end of the first run, so the resume loaded the adapter correctly. It rose to 0.042 at 240 (the same data seen again, with the optimizer state reset), then fell to its lowest value, 0.011, at 400. It bounces (0.015 at 320, 0.033 at 360) because it is measured on only 25 batches, so single readings are noisy. Train and validation loss stay close at every point, so there is no sign of overfitting. Command used: `ADAPTERS=finetune/adapters-400 RESUME=finetune/adapters-200/adapters.safetensors ITERS=200 finetune/train.sh`.

Validation accuracy (88 questions, strict execution match, on the training databases):

| Model | Iterations | Validation accuracy |
|---|---|---|
| base 8B, prompt v2 | none | _not run_ |
| tuned | 40 | 52/88 (59.1%) |
| tuned | 200 | **76/88 (86.4%)** |
| tuned | 400 | **84/88 (95.5%)** |

#### Checkpoint 200 on the validation set (2026-12-12)

**76/88 (86.4%)** strict accuracy on `validation.jsonl`, up from 52/88 (59.1%) at iteration 40, with 0% unrunnable and 0% unsafe SQL. Per-database accuracy is identical on all three databases (90.5% each), so the result is not tied to one dataset.

| Category | Iteration 40 | Iteration 200 |
|---|---|---|
| Totals | 3/4 | 4/4 |
| Title filters | 12/12 | 12/12 |
| Rankings | 10/16 | 13/16 |
| Counts | 10/12 | 10/12 |
| Lists | 2/4 | 2/4 |
| Time patterns | 3/8 | 7/8 |
| Comparisons | 8/16 | 16/16 |
| Averages and extremes | 4/8 | 8/8 |
| No-data and unanswerable | 0/8 | 4/8 |

Fixed by more training: comparisons, averages and extremes (longest session), explicit years for no-data questions (4/4), and time-of-day questions. Still wrong at 200 (12 questions):

- **`UNANSWERABLE` 0/4:** the model always writes SQL, for example "Who made the movie..." becomes a title ranking. Only 22 of the 484 training questions (4.5%) are of this type, so it may need more or more varied examples, not just more iterations.
- **A time window nobody asked for** (4 questions): "Which day did I spend the most time watching anime?" became `BETWEEN date('now', '-3 months') AND date('now')`; "top three media by time" added a `time_of_day IS NOT NULL` filter.
- **Explicit year** (2 questions): "July 16, 2025 to July 27, 2025" was written with the current year.
- **`COUNT(DISTINCT title)` for "separate sessions"**, and **"distinct things"** counted dates.

The validation loss was still falling at 200, so a second 200 iterations is worth trying. If `UNANSWERABLE` stays at 0/4 after that, the fix is more training examples of that type (kept separate from the generated test sets), not more iterations.

#### Checkpoint 400 on the validation set (2026-12-12)

**84/88 (95.5%)** strict accuracy on `validation.jsonl` after 400 iterations (200 more, resumed from the iteration-200 adapter), against 76/88 (86.4%) at 200 and 52/88 (59.1%) at 40. Unrunnable and unsafe SQL are both 0%, and per-database accuracy is identical on all three databases (96.4% each).

| Category | Iteration 40 | Iteration 200 | Iteration 400 |
|---|---|---|---|
| Totals | 3/4 | 4/4 | 4/4 |
| Title filters | 12/12 | 12/12 | 12/12 |
| Rankings | 10/16 | 13/16 | 15/16 |
| Counts | 10/12 | 10/12 | 12/12 |
| Lists | 2/4 | 2/4 | 4/4 |
| Time patterns | 3/8 | 7/8 | 6/8 |
| Comparisons | 8/16 | 16/16 | 16/16 |
| Averages and extremes | 4/8 | 8/8 | 8/8 |
| No-data and unanswerable | 0/8 | 4/8 | 7/8 |

The further 200 iterations fixed explicit years (`July 16, 2025`), session counts, "distinct things", and `UNANSWERABLE` (now 3/4). The four remaining errors are: one "favorite novel" answered with SQL, "most time watching anime" given a time window nobody asked for, and "When am I most likely to be reading / immersing?" (time of day with a time window added). These recent-window habits are the last visible pattern.

Caution when reading this number: three checkpoints (40, 200, 400) were compared on this validation set, and it was also used to decide to keep training. With only three candidates the effect is small, but the real measure is the two test sets, which have not been run on any tuned model yet.

#### Results

| Run | Model | Prompt | Seed set (42) | In-distribution test (88) | Unseen-type test (150) |
|---|---|---|---|---|---|
| prompt v2 (best prompt) | base 8B q4_K_M | v2-fewshot | 19/42 (45.2%) | 26/88 (29.5%) | 50/150 (33.3%) |
| base, zero-shot | base 8B q4_K_M | baseline-v1 | 14/42 (33.3%) | _not run_ | _not run_ |
| **tuned, 400 iterations** | japanese-sql-400 | baseline-v1 | **41/42 (97.6%)** | **75/88 (85.2%)** | **63/150 (42.0%)** |

Goal: 75% on the in-distribution test (80-85% very good, above 90% exceptional).

#### Tuned model on the test sets (`japanese-sql-400`, run 2026-12-12, once each)

Both test sets and the seed set were run once on the 400-iteration model; nothing was tuned against them.

- **Seed set: 41/42 (97.6%)**, 0% unrunnable, 0% unsafe. The one miss is Q39 ("average immersion per day on active days"). The seed questions were not in the training data, but prompt v2 was written after studying them, so treat this as a sanity check on hand-written phrasing, not the headline number.
- **In-distribution test: 75/88 (85.2%).** Meets the 75% goal and sits at the top of the "very good" band (80-85%). 0% unrunnable and 0% unsafe. Per database: 88.1%, 88.1%, 86.9%.
- **Unseen-type test: 42.0% (63/150).** Below the goal, but this set uses five query types never trained on. 8.7% unrunnable, 0% unsafe. Per database: 43.3% on each.

| Category (in-distribution) | Correct |
|---|---|
| Totals | 3/4 |
| Title filters | 12/12 |
| Rankings | 14/16 |
| Counts | 12/12 |
| Lists | 4/4 |
| Time patterns | 5/8 |
| Comparisons | 11/16 |
| Averages and extremes | 8/8 |
| No-data and unanswerable | 6/8 |

Compared with prompt v2 on the base model, in-distribution went from 29.5% to 85.2%. Comparisons went from 0/16 to 11/16, and `COUNT(*)` vs `COUNT(DISTINCT ...)` is fixed (counts 12/12). The 13 misses:

- **`UNANSWERABLE` 2 misses**: "How many chapters of Midnight Diner have I read" and "Which movie should I try next?" got SQL. The model catches rating and favorite questions (the pattern in training) but not new unanswerable wording.
- **Comparisons (5)**: two "compare podcasts and YouTube and games/video games" questions, "days of podcasts and YouTube vs days of manga", "difference in minutes between novels and drama", and "manga in May or Jan". Four of the five are the `-a` wording; the `-b` rewording of the same question passed, so these are phrasing sensitivity, not a missing skill.
- **Time patterns (3)**: "best time of day for gaming" (both wordings) and "worst day of the week for reading manga this year".
- **Other (3)**: `total` ("hrs of podcasts and YouTube Jun to Nov"), `top_title` ("what did I watch the most over the past 6 months"), and `busiest_day` ("biggest day for books").

I have not read the SQL for these. Open `eval/results/tuned-400-test-in-dist.json` for the detail.

By unseen type (30 questions each):

| Type | Base, prompt v2 | Tuned, 400 |
|---|---|---|
| missing_title | 3/30 | 21/30 |
| sessions_title | 5/30 | 22/30 |
| time_of_day_total | 21/30 | 18/30 |
| year_vs_year | 0/30 | 1/30 |
| avg_per_day | 21/30 | 1/30 |

What this says:

- **Types close to ones it trained on transfer.** `missing_title` and `sessions_title` are variations of count and title-filter questions, and they jumped from 3 and 5 out of 30 to 21 and 22. Seven of the eight `sessions_title` misses are unrunnable SQL, and several are a named title plus a month ("すずめの戸締まり in Jan"), so something specific about those prompts breaks the SQL; worth reading in the JSON.
- **Types that need a new SQL shape do not.** `year_vs_year` (two periods in one query) is 1/30 and `avg_per_day` (average of per-day totals) fell from 21/30 on the base model to 1/30. A likely cause, not yet checked in the SQL, is that the model learned "average" means `AVG(duration)` per row from the `avg_session` training type and applies it here. That would be training over-specializing, not the base model forgetting.
- **Unrunnable SQL is 8.7% on unseen types** (13 questions; 0% on seen types): 7 in `sessions_title`, 4 in `year_vs_year`, 2 in `avg_per_day`.

Reading the SQL (from `details` in `eval/results/tuned-400-test-unseen.json`):

- **`avg_per_day` runs but measures the wrong thing.** Example: `SELECT AVG(duration) ... WHERE medium = 'drama' ... month BETWEEN '10' AND '10'` for "average minutes per active day of dramas in October". It averages per session; gold sums each day first, then averages the daily totals. The filters are right, the grain is wrong. This confirms the guess that `AVG(duration)` from the `avg_session` training type is being reused.
- **All 7 `sessions_title` unrunnable cases are one mistake:** `SELECT COUNT(Sessions) ...`, which fails with `no such column: Sessions`. The model took the word "sessions" from the question and used it as a column name. It is not caused by Japanese characters (English titles such as Ghost of Tsushima, silent and Yakuza fail the same way). The training types write `COUNT(*)`; adding a title filter pushes the model off that pattern. More `COUNT(*)` plus title-filter examples should clear most of these.
- **The other 6 unrunnable cases are malformed SQL on new shapes:** four `year_vs_year` (the word "vs" or a second `SELECT` inside the query, and an `IN ('now', st...` with a broken date string) and two `avg_per_day` (`GROUP BY timestamp ORDER BY ... COUNT(...)` and `ORDER BY ... DISTINCT`, both invalid). With no trained pattern for these, the model reaches for a shape and gets the syntax wrong.

So unseen-type failures come in two forms: valid SQL with the wrong grain or measure, and malformed SQL. Neither is a scoring bug.

Conclusion against the goal: the app's main use is in-distribution phrasing of question types we planned for, and there the tuned model clears 75% (85.2%). For genuinely new question shapes it falls to 42%, so the model cannot be assumed to handle arbitrary questions. If more accuracy is needed, widen the training types rather than adding iterations. The "Ask Llama" feature should handle a non-runnable or empty answer gracefully rather than assume the SQL is right.

Not run: base 8B with prompt v2 on `validation.jsonl`, which would give a clean before and after on the same set. The seed and test numbers already give that comparison.
