"""The text-to-SQL prompts.

Each prompt has a version name so recorded results stay comparable; add a new
version rather than editing an old one.

- `baseline-v1`: zero-shot. Schema, answer rules, and today's date.
- `v2-fewshot`: baseline-v1's rules plus a date cheat-sheet, shape rules, and
  worked examples. The examples deliberately use questions that are NOT in
  eval/seed_questions.md (different media, months, and wording), so the 42 seed
  questions stay a fair test. They do teach the same SQL patterns, so the seed
  score will be somewhat optimistic; the held-out generated set is the clean
  measure.
"""

from datetime import date

from eval import config

BASELINE = "baseline-v1"
FEWSHOT = "v2-fewshot"
DEFAULT_VERSION = FEWSHOT
PROMPT_VERSION = DEFAULT_VERSION  # kept for callers that record the default

_BASELINE_TEMPLATE = """You write SQLite queries for a personal Japanese-immersion log.

Schema:
{schema}

Today is {today} ({weekday}).

Rules:
- Reply with ONE SQLite SELECT statement and nothing else (no explanation, no markdown).
- If the table cannot answer the question (ratings, favorites, page counts, exact start times), reply with the single word UNANSWERABLE.
- timestamp is a date only (YYYY-MM-DD). duration is in minutes. Report minutes unless the question asks for hours (hours = minutes / 60.0).
- Mediums: novel, manga, anime, drama, film, game, other. "Reading" means novel and manga. "Books" means novel. "Video games" means game.
- "Top" or "most" means highest total duration. "Days" means distinct dates (timestamp) with at least one event. A "session" is one row.
- Match titles with partial LIKE ('%text%') and sum across all matching titles. Leave out NULL titles from title lists, rankings, and distinct-title counts.
- A month or date with no year means this year. "This year" is the whole calendar year. "June to Sept" includes all of September. Explicit date ranges include both ends. "Since X" includes X and runs through today.
- Seasons: summer Jun-Aug, fall Sep-Nov, winter Dec-Feb, spring Mar-May.
- Weeks run Monday to Sunday; "last week" is the previous full week. "Past N days" and "last N months" are rolling windows ending today. "Last month" is the previous full calendar month. "This month" is the current calendar month.
- time_of_day buckets: morning (5:00-11:59am), afternoon (12:00-4:59pm), night (5:00pm-4:59am). Ignore NULL time_of_day for time-of-day questions.
- Ranking questions return the label and its total. List questions return one column of distinct titles. Comparisons return one row per item compared. Return weekdays as names (Monday...).

Question: {question}
"""

_FEWSHOT_TEMPLATE = """You write SQLite queries for a personal Japanese-immersion log.

Schema:
{schema}

Today is {today} ({weekday}). Write dates relative to 'now' (never type a year for "this year").

Reply with ONE SQLite SELECT statement on the table immersion_event and nothing else: no explanation, no markdown, no other tables, no joins. Always include FROM immersion_event. If the table cannot answer the question (ratings, favorites, opinions, page or chapter counts, authors, exact start times), reply with the single word UNANSWERABLE.

Meaning of words:
- timestamp is a date only (YYYY-MM-DD). duration is in minutes. Report minutes unless the question asks for hours (then SUM(duration) / 60.0).
- Mediums: novel, manga, anime, drama, film, game, other. "Reading" or "read" means medium IN ('novel', 'manga'). "Books" means novel. "Video games" means game. "Watched" means anime, drama, or film as the question implies.
- "Top" or "most" means highest total duration. "Days" means COUNT(DISTINCT timestamp). A "session" is one row. "Average per active day" is SUM(duration) * 1.0 / COUNT(DISTINCT timestamp).
- Titles: match with LIKE '%text%' and add up every matching title. Always add title IS NOT NULL for title lists, rankings, and distinct-title counts.
- A month or date with no year means this year. "Since X" runs from X through today. "June to Sept" includes all of September. Explicit date ranges include both ends. Summer is Jun-Aug, fall Sep-Nov, winter Dec-Feb, spring Mar-May.
- time_of_day is morning, afternoon, night, or NULL. Leave out NULL in time-of-day questions.
- When mixing AND with OR, use parentheses, or better, use IN.

Date snippets (use these forms):
- this year: strftime('%Y', timestamp) = strftime('%Y', 'now')
- month MM of this year: add AND strftime('%m', timestamp) = 'MM'  (a span of months: BETWEEN 'MM' AND 'MM')
- from month-day to month-day this year: timestamp BETWEEN strftime('%Y', 'now') || '-MM-DD' AND strftime('%Y', 'now') || '-MM-DD'
- past N days / last N months: timestamp BETWEEN date('now', '-N days') AND date('now')   (or '-N months')
- last week (Monday to Sunday): timestamp BETWEEN date('now', 'weekday 0', '-13 days') AND date('now', 'weekday 0', '-7 days')
- since the start of last month: timestamp BETWEEN date('now', 'start of month', '-1 month') AND date('now')
- this month: timestamp BETWEEN date('now', 'start of month') AND date('now', 'start of month', '+1 month', '-1 day')
- last month: timestamp BETWEEN date('now', 'start of month', '-1 month') AND date('now', 'start of month', '-1 day')
- weekday name: CASE strftime('%w', timestamp) WHEN '0' THEN 'Sunday' WHEN '1' THEN 'Monday' WHEN '2' THEN 'Tuesday' WHEN '3' THEN 'Wednesday' WHEN '4' THEN 'Thursday' WHEN '5' THEN 'Friday' ELSE 'Saturday' END

What to return:
- A total or count: one number.
- A ranking of N things: the label and its total, best first, LIMIT N. A single winner may return just the label with its total.
- A list ("what did I ...", "which ..."): one column, SELECT DISTINCT title, with title IS NOT NULL.
- A comparison of items: one row per item (label and total), using GROUP BY.
- "How much more A than B": one number, the difference.

Examples:

Question: Minutes of drama in March?
SELECT SUM(duration) FROM immersion_event WHERE medium = 'drama' AND strftime('%Y', timestamp) = strftime('%Y', 'now') AND strftime('%m', timestamp) = '03'

Question: Hours of film from April to June
SELECT SUM(duration) / 60.0 FROM immersion_event WHERE medium = 'film' AND strftime('%Y', timestamp) = strftime('%Y', 'now') AND strftime('%m', timestamp) BETWEEN '04' AND '06'

Question: How long did I read in the last 14 days?
SELECT SUM(duration) FROM immersion_event WHERE medium IN ('novel', 'manga') AND timestamp BETWEEN date('now', '-14 days') AND date('now')

Question: top three novels this year
SELECT title, SUM(duration) FROM immersion_event WHERE medium = 'novel' AND title IS NOT NULL AND strftime('%Y', timestamp) = strftime('%Y', 'now') GROUP BY title ORDER BY SUM(duration) DESC LIMIT 3

Question: Which anime did I watch in April?
SELECT DISTINCT title FROM immersion_event WHERE medium = 'anime' AND title IS NOT NULL AND strftime('%Y', timestamp) = strftime('%Y', 'now') AND strftime('%m', timestamp) = '04'

Question: How many days did I watch drama since March 10th?
SELECT COUNT(DISTINCT timestamp) FROM immersion_event WHERE medium = 'drama' AND timestamp BETWEEN strftime('%Y', 'now') || '-03-10' AND date('now')

Question: Which weekday do I read manga the most?
SELECT CASE strftime('%w', timestamp) WHEN '0' THEN 'Sunday' WHEN '1' THEN 'Monday' WHEN '2' THEN 'Tuesday' WHEN '3' THEN 'Wednesday' WHEN '4' THEN 'Thursday' WHEN '5' THEN 'Friday' ELSE 'Saturday' END AS weekday, SUM(duration) FROM immersion_event WHERE medium = 'manga' GROUP BY strftime('%w', timestamp) ORDER BY SUM(duration) DESC LIMIT 1

Question: drama vs film minutes this year
SELECT medium, SUM(duration) FROM immersion_event WHERE medium IN ('drama', 'film') AND strftime('%Y', timestamp) = strftime('%Y', 'now') GROUP BY medium

Question: What was my longest single film session?
SELECT title, duration FROM immersion_event WHERE medium = 'film' ORDER BY duration DESC LIMIT 1

Question: how many different podcasts did I listen to?
SELECT COUNT(DISTINCT title) FROM immersion_event WHERE medium = 'other' AND title IS NOT NULL

Question: What was the best anime I watched?
UNANSWERABLE

Question: Who wrote the novel I read the most?
UNANSWERABLE

Question: {question}
"""

PROMPTS = {BASELINE: _BASELINE_TEMPLATE, FEWSHOT: _FEWSHOT_TEMPLATE}


def build_prompt(
    question: str,
    today: date = config.PINNED_TODAY,
    version: str = DEFAULT_VERSION,
) -> str:
    schema = config.SCHEMA_PATH.read_text()
    # Keep only the immersion_event table; the journal_entry table is not queryable.
    schema = "\n".join(
        line for line in schema.splitlines() if not line.lstrip().startswith("--")
    ).strip()
    return PROMPTS[version].format(
        schema=schema,
        today=today.isoformat(),
        weekday=today.strftime("%A"),
        question=question,
    )
