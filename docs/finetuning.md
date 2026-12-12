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

Use `--only 1,7,40` for a quick trial. Use a new `--label` for every run.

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
3. Fine-tune (LoRA-style) on a generated set only if the score is still well below what the app needs. Compare on the same 42 questions plus the held-out generated test set.

The target is not set yet. Pick one before reading the baseline, so the number cannot move the goalposts.

- Target strict accuracy: _TBD_

## Results

| Run | Model | Prompt | Strict accuracy | Unrunnable | Unsafe | Date |
|---|---|---|---|---|---|---|
| baseline (scoring v1, superseded) | llama3.1:8b-instruct-q4_K_M | baseline-v1 | 11/42 (26.2%) | 4.8% | 2.4% | 2026-12-12 |
| **baseline (scoring v2, use this)** | llama3.1:8b-instruct-q4_K_M | baseline-v1 | **14/42 (33.3%)** | 4.8% | 2.4% | 2026-12-12 |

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


### After fine-tuning

_Same table and format, same 42 questions, same databases and prompt version where possible, so the comparison is direct. Record the training data size, method, and hyperparameters here._
