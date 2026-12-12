"""The baseline text-to-SQL prompt.

Zero-shot: schema, the answer conventions from docs/adr/0002-text-to-sql-evaluation.md,
and today's date. No example questions, so the baseline measures the model
rather than the prompt's examples. Bump PROMPT_VERSION whenever the text
changes so recorded results stay comparable.
"""

from datetime import date

from eval import config

PROMPT_VERSION = "baseline-v1"

TEMPLATE = """You write SQLite queries for a personal Japanese-immersion log.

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


def build_prompt(question: str, today: date = config.PINNED_TODAY) -> str:
    schema = config.SCHEMA_PATH.read_text()
    # Keep only the immersion_event table; the journal_entry table is not queryable.
    schema = "\n".join(
        line for line in schema.splitlines() if not line.lstrip().startswith("--")
    ).strip()
    return TEMPLATE.format(
        schema=schema,
        today=today.isoformat(),
        weekday=today.strftime("%A"),
        question=question,
    )
