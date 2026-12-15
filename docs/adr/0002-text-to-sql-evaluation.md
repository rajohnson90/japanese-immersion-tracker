# ADR 0002: Text-to-SQL evaluation for "Ask Llama"

## Goal

Measure how well the un-tuned Llama 3.1 8B (4-bit) writes SQL for the immersion log, to decide whether fine-tuning is worth doing. Baseline first, then optimize the prompt, then consider fine-tuning only if prompt-level approaches plateau.

## Working assumption: how the model touches the database

The model writes SQL; the app runs it only after validation. Guardrails:

- Read-only connection, enforced at the database level (for SQLite, a read-only open; deny `ATTACH`, extension loading, and `PRAGMA` changes).
- Single `SELECT` statement only, allowlisted tables or views, a row limit, and a timeout.
- The SQL is shown beside the answer so mistakes can be spotted.
- Reads and writes stay separate. Logging entries goes through validated application code, never through model-written SQL.

This is now the approach. The evaluation measures model-written SQL, and the app offers it as one of two Ask Llama modes (the other is the original fixed query tools). See ADR 0003.

## Schema

See `docs/schema.sql` (the target schema). The app's `src/database.py` creates this schema and migrates older databases (it adds `time_of_day` on startup), and extraction outputs the matching field. Summary:

- `timestamp` holds the date only. `time_of_day` is a separate nullable bucket (morning, afternoon, night).
- `duration` is in minutes. `title` can be NULL. `medium` uses the fixed list.
- Consider renaming `timestamp` to `event_date`, since a model reading the schema may assume it holds a time.

## Metric

Strict execution accuracy: a question scores 1 only if the model's SQL returns the same results as the gold SQL on all three seeded databases. Near-misses score 0.

- Compare result sets. Row order matters only when the gold SQL has `ORDER BY`.
- Numbers match within normal rounding: 0.5 for minutes, 0.05 for hours.
- SQL that fails to run or breaks the safety rules scores 0. Report those two rates separately.
- Log the reason for each failure (wrong rows, wrong columns, error, unsafe). It does not affect the score.
- Score on 3 databases generated with different seeds, to rule out chance matches.

## Answer conventions (go in the prompt and the gold SQL)

**Units and numbers**
- Results are in minutes unless the question says hours; hours are `minutes / 60.0`.
- "Reading" means novel and manga. "Books" means novel. "Video games" means game.
- "Top" ranks by total duration. "Days" means distinct calendar dates with at least one event.
- "Session" means one row. "Average per day on active days" is total minutes divided by distinct days with events.

**Titles**
- Titles are matched with partial `LIKE` matching. If several titles match, results are summed across all of them unless the question asks for a per-title breakdown.
- NULL titles are excluded from title lists and distinct-title counts.

**Dates**
- Today's date is passed to the model. The model should write dates relative to SQLite's `'now'` (for example `date('now', '-30 days')`), never a hard-coded current year, so the same SQL works on any day. The evaluation pins `'now'` (and `CURRENT_DATE`) to 2026-12-16, a Wednesday, by rewriting it before the SQL runs (`eval/config.py`, `eval/sql_safety.py`). The `'localtime'` modifier is dropped when pinning. The gold SQL is written the same way.
- A month or date with no year means the current year. A range such as "June to Sept" includes the whole end month. Explicit date ranges are inclusive on both ends.
- "Since X" includes X and runs through today.
- Seasons: summer is June to August, fall is September to November, winter is December to February, spring is March to May. "This winter" means the one that began in the current year.
- Weeks run Monday through Sunday. "Last week" is the previous full week.
- "Past N days" and "last N months" are rolling windows ending today. "Last month" is the previous full calendar month; "this month" is the whole current calendar month, and "this year" the whole calendar year (both end on their last day, not today). "Since the start of last month" runs from the first day of the previous month through today.
- Time of day uses the `time_of_day` column. Events with a NULL `time_of_day` are left out of time-of-day questions.

**Result shapes**
- Ranking questions return the label and its measure (for example title and total minutes).
- List questions ("what did I read between...") return one column of distinct titles.
- Comparisons return one row per item compared, with a label and the measure. Period labels use `YYYY-MM`. One wide row is also accepted when its columns are named after the items (`SUM(...) AS novel, SUM(...) AS manga`); columns with other names are not.
- Single-winner questions ("most played", "when am I most likely", "best day": Q11, Q28, Q30, Q31, Q32) may return just the label. Top-N lists (N greater than 1) still return label and measure.
- "How much more..." returns one number: the difference in minutes.
- Weekdays are returned as names ("Monday"), which requires mapping SQLite's numeric weekday.
- Questions the table cannot answer (ratings, favorites, page counts, exact start time) must return the single word `UNANSWERABLE` instead of SQL.
- No-data questions should be count or list questions (expected `0` or no rows), not `SUM`, to avoid `NULL`-versus-`0` ambiguity.

## Harness requirements for the seeded databases

- Three databases with different seeds, differing in actual data (titles, dates, durations, medium mix), same schema.
- Events span more than one year, including reading events from Feb 5-24, 2025 (question 24), with none after the pinned "today", and none in 2023 (question 40).
- No tie at the cutoff of any top-N or "most/least" question; reject a seed if there is one.
- No events on window-boundary days for relative-date questions.
- Every weekday and every `time_of_day` bucket has events.
- Gold results are non-empty on all three databases, except deliberate no-data questions.
- Medium and period comparisons have data on both sides, and "how much more" questions satisfy their premise.
- The longest-session question has a non-NULL title.

## Implementation of the harness requirements

`eval/` builds the three databases (`uv run python -m eval.build_databases`, written to `eval/databases/`, gitignored). Seeds are 101, 202, and 303. The generator is deterministic: it tries attempts 0, 1, 2, ... for a seed and keeps the first one that passes every check in `eval/checks.py`, so rebuilding gives identical data.

- Data runs from 2025-01-01 to 2026-12-15, with nothing in 2023 and nothing after the pinned today.
- Boundary-adjacent days are empty (`CLEAR_DAYS` in `eval/config.py`): today, the two days around each end of "last week", and the day on and before the start of "this month", "last month", "past 30 days", "last 3 months", and "since the start of last month".
- Anchor events are guaranteed on the ends of the explicit date ranges (for example Feb 5 and Feb 24, 2025, Jul 21 and Jul 31, 2026), so inclusive ends are tested.
- Ranking checks cover the top-N and most/least questions in the seed set, and fail a database if the answer at the cutoff is tied.
- Ranking checks also reject ties anywhere in the top N, since tied rows make the row order ambiguous.
- Some seeds never use certain titles (`UNUSED_TITLES` in `eval/generator.py`), so "how many different titles" questions have different answers per database.

## Gold SQL

`eval/gold_queries.py` holds one gold query per seed question (Q41 and Q42 are `UNANSWERABLE`). Dates are written relative to `'now'` (no hard-coded current year) and run with `'now'` pinned to 2026-12-16; the answers matched the earlier literal-date version on all three databases. `uv run python -m eval.validate_gold [--show]` builds the databases in a temp directory, runs every query on all three, and fails on errors, empty results (except Q40), or NULL values. `tests/test_gold_queries.py` also checks that no answer is identical on all three databases, which would let a wrong query pass by chance.

Choices made while writing the gold SQL, to review:

- Q1-Q6, Q27 and similar "how much" questions return minutes unless the question says hours.
- Q6 "How much did I read in jun" counts reading (novel + manga).
- Q10, Q11, Q15, Q20 and Q21 exclude NULL titles, even where the question does not mention titles.
- Q30 picks the time of day with the most total minutes (not the most sessions).
- Q13, Q14, Q33, Q35, Q36, Q37, Q38 and Q39 with no period use all time.
- Q34 returns two rows, `2026-11` and `2026-12`, with minutes.
- "This year" and "this month" end on the last day of the calendar period (Dec 31, Dec 31), not today, so the gold SQL teaches the general pattern for fine-tuning. The seeded data has nothing after today, so answers are unchanged. Rolling windows (past 30 days, last 3 months) and "since X" still end today.
- Q38 returns title and minutes of the single longest reading session.
- Q28 reads "source" as title (the author's clarification).

## Dataset plan

1. 42 hand-written seed questions in `eval/seed_questions.md`, kept as a separate test set in the author's own phrasing.
2. Gold SQL for each (done, `eval/gold_queries.py`), verified on the three evaluation databases.
3. A generated set (done, `eval/datasets/`, built by `uv run python -m eval.build_dataset`). Decided 2026-12-12: about 800 questions, templates plus varied wordings, two test sets.
   - **How:** 27 query types in `eval/templates.py`. Code builds each gold SQL from a template (same conventions as the seed gold: `'now'`-relative dates, NULL titles excluded), so it is correct by construction, and then verifies it by execution. Each instance gets two wordings from a pool of patterns with several surface forms per slot, plus light noise (lowercase, missing punctuation, typos). Instances with empty or `NULL` results, ties inside a top N, the wrong row count, or (for test sets) the same answer on every database are rejected.
   - **Splits** (ids carry the split; both wordings of an instance always stay together):

     | File | Questions | Contents | Verified on |
     |---|---|---|---|
     | `train.jsonl` | 484 | 22 query types, 11 instances each | training databases (seeds 404, 505, 606) |
     | `validation.jsonl` | 88 | the same types, 2 new instances each | training databases |
     | `test_in_distribution.jsonl` | 88 | the same types, 2 new instances each | evaluation databases (101, 202, 303) |
     | `test_unseen_types.jsonl` | 150 | 5 query types never seen in training | evaluation databases |

   - **Why two test sets:** the in-distribution set measures everyday use (new questions of types the model has seen). The unseen-type set measures generalization to new SQL patterns, and will score lower. Training and validation data are verified on separate databases, so the test databases are never used while building training data.
   - No SQL or question text appears in more than one split, and none matches a seed question (checked by `tests/test_dataset.py`, which also checks that the committed files match the generator).
4. Measure with `uv run python -m eval.run_baseline --dataset eval/datasets/<file> --label <name>`. Keep both test sets untouched until the end; tune prompts on validation.
5. Wordings are written as patterns by the author of the generator, not collected from users. They are more regular than real questions, so use the 42 seed questions as the check on real phrasing.

## Still open

Nothing. The fine-tuning method and tooling were decided after the baseline (ADR 0003).
