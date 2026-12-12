"""Gold SQL for the 42 seed questions in eval/seed_questions.md.

Dates are written the way the app's model should write them: relative to
SQLite's `'now'`, never a hard-coded year. The harness runs every query with
`'now'` pinned to 2026-12-16, a Wednesday (see eval/config.py and
eval.sql_safety.pin_now), so results are identical on every run. The rules
behind each choice are in docs/adr/0002-text-to-sql-evaluation.md.

Each entry: (number, question, sql, ordered, no_data)
  ordered  - row order matters (the gold SQL has ORDER BY and the question ranks)
  no_data  - an empty/zero result is the expected answer
A sql of UNANSWERABLE means the table cannot answer the question.
"""

UNANSWERABLE = "UNANSWERABLE"

READING = "medium IN ('novel', 'manga')"

YEAR_NOW = "strftime('%Y', 'now')"
# "This year" is the whole calendar year, not year-to-date.
THIS_YEAR = f"strftime('%Y', timestamp) = {YEAR_NOW}"
TODAY = "date('now')"


def months(first: str, last: str) -> str:
    """This year, from month `first` through the end of month `last`."""
    return f"{THIS_YEAR} AND strftime('%m', timestamp) BETWEEN '{first}' AND '{last}'"


def span(start: str, end: str) -> str:
    """This year, from MM-DD `start` through MM-DD `end`, both included."""
    return f"timestamp BETWEEN {YEAR_NOW} || '-{start}' AND {YEAR_NOW} || '-{end}'"


WEEKDAY_NAME = (
    "CASE strftime('%w', timestamp) "
    "WHEN '0' THEN 'Sunday' WHEN '1' THEN 'Monday' WHEN '2' THEN 'Tuesday' "
    "WHEN '3' THEN 'Wednesday' WHEN '4' THEN 'Thursday' WHEN '5' THEN 'Friday' "
    "ELSE 'Saturday' END"
)

# Monday-Sunday weeks: 'weekday 0' is the coming Sunday (today if Sunday).
LAST_WEEK = (
    "timestamp BETWEEN date('now', 'weekday 0', '-13 days') "
    "AND date('now', 'weekday 0', '-7 days')"
)

GOLD = (
    # --- Totals ---
    (1, "Hours of anime watched this year.",
     f"SELECT SUM(duration) / 60.0 FROM immersion_event "
     f"WHERE medium = 'anime' AND {THIS_YEAR}", False, False),
    (2, "Total hours of reading in June and July.",
     f"SELECT SUM(duration) / 60.0 FROM immersion_event "
     f"WHERE {READING} AND {months('06', '07')}", False, False),
    (3, "Hours of video games played from July until end of the year.",
     f"SELECT SUM(duration) / 60.0 FROM immersion_event "
     f"WHERE medium = 'game' AND {months('07', '12')}", False, False),
    (4, "How much time did I spend reading manga in September?",
     f"SELECT SUM(duration) FROM immersion_event "
     f"WHERE medium = 'manga' AND {months('09', '09')}", False, False),
    (5, "how long did I spen don manga in july?",
     f"SELECT SUM(duration) FROM immersion_event "
     f"WHERE medium = 'manga' AND {months('07', '07')}", False, False),
    (6, "How much did I readI n jun?",
     f"SELECT SUM(duration) FROM immersion_event "
     f"WHERE {READING} AND {months('06', '06')}", False, False),
    # --- Title filters ---
    (7, "How much time did I play Tales of Vesperia?",
     "SELECT SUM(duration) FROM immersion_event WHERE title LIKE '%Tales of Vesperia%'",
     False, False),
    (8, "How long did I spend reading 灰と幻想のグリムガル, Vol. 4?",
     "SELECT SUM(duration) FROM immersion_event "
     "WHERE title LIKE '%グリムガル%' AND title LIKE '%Vol. 4%'", False, False),
    (9, "How many days did I play somnium files?",
     "SELECT COUNT(DISTINCT timestamp) FROM immersion_event "
     "WHERE title LIKE '%somnium files%'", False, False),
    # --- Rankings ---
    (10, "Top two video games this year.",
     f"SELECT title, SUM(duration) FROM immersion_event "
     f"WHERE medium = 'game' AND title IS NOT NULL AND {THIS_YEAR} "
     f"GROUP BY title ORDER BY SUM(duration) DESC LIMIT 2", True, False),
    (11, "My most played video game from Jun to sept.",
     f"SELECT title, SUM(duration) FROM immersion_event "
     f"WHERE medium = 'game' AND title IS NOT NULL AND {months('06', '09')} "
     f"GROUP BY title ORDER BY SUM(duration) DESC LIMIT 1", True, False),
    (12, "The four things I read the most the first three months this year.",
     f"SELECT title, SUM(duration) FROM immersion_event "
     f"WHERE {READING} AND title IS NOT NULL AND {months('01', '03')} "
     f"GROUP BY title ORDER BY SUM(duration) DESC LIMIT 4", True, False),
    (13, "Top 3 media by hours.",
     "SELECT medium, SUM(duration) / 60.0 FROM immersion_event "
     "GROUP BY medium ORDER BY SUM(duration) DESC LIMIT 3", True, False),
    (14, "My top 3 media by days spent immersing.",
     "SELECT medium, COUNT(DISTINCT timestamp) FROM immersion_event "
     "GROUP BY medium ORDER BY COUNT(DISTINCT timestamp) DESC LIMIT 3", True, False),
    (15, "Which are the 4 things I spent the most time reading this year?",
     f"SELECT title, SUM(duration) FROM immersion_event "
     f"WHERE {READING} AND title IS NOT NULL AND {THIS_YEAR} "
     f"GROUP BY title ORDER BY SUM(duration) DESC LIMIT 4", True, False),
    # --- Counts ---
    (16, "How many different things did I read this year?",
     f"SELECT COUNT(DISTINCT title) FROM immersion_event "
     f"WHERE {READING} AND title IS NOT NULL AND {THIS_YEAR}", False, False),
    (17, "Howm any days did I play games from july to sept/",
     f"SELECT COUNT(DISTINCT timestamp) FROM immersion_event "
     f"WHERE medium = 'game' AND {months('07', '09')}", False, False),
    (18, "Number of days spent reading manga this summer",
     f"SELECT COUNT(DISTINCT timestamp) FROM immersion_event "
     f"WHERE medium = 'manga' AND {months('06', '08')}", False, False),
    (19, "Amt of unique games played",
     "SELECT COUNT(DISTINCT title) FROM immersion_event "
     "WHERE medium = 'game' AND title IS NOT NULL", False, False),
    # --- NULL titles ---
    (20, "Whata re the Top 2 media with a title by hours this year.",
     f"SELECT medium, SUM(duration) / 60.0 FROM immersion_event "
     f"WHERE title IS NOT NULL AND {THIS_YEAR} "
     f"GROUP BY medium ORDER BY SUM(duration) DESC LIMIT 2", True, False),
    (21, "What are the 3 manga with a recorded name that I spent the most time reading this year",
     f"SELECT title, SUM(duration) FROM immersion_event "
     f"WHERE medium = 'manga' AND title IS NOT NULL AND {THIS_YEAR} "
     f"GROUP BY title ORDER BY SUM(duration) DESC LIMIT 3", True, False),
    # --- Explicit date ranges ---
    (22, "What things did I immerse in during my family vacation from july 21 to july 31st?",
     f"SELECT DISTINCT title FROM immersion_event WHERE title IS NOT NULL "
     f"AND {span('07-21', '07-31')}", False, False),
    (23, "What was I reading from Feb 4 to Marc 5th",
     f"SELECT DISTINCT title FROM immersion_event WHERE {READING} AND title IS NOT NULL "
     f"AND {span('02-04', '03-05')}", False, False),
    (24, "What was I reading from Feb 5, 2025 to Feb 24, 2025?",
     f"SELECT DISTINCT title FROM immersion_event WHERE {READING} AND title IS NOT NULL "
     f"AND timestamp BETWEEN '2025-02-05' AND '2025-02-24'", False, False),
    (25, "What have I immersed in since August 12th?",
     f"SELECT DISTINCT title FROM immersion_event WHERE title IS NOT NULL "
     f"AND timestamp BETWEEN {YEAR_NOW} || '-08-12' AND {TODAY}", False, False),
    # --- Relative dates ---
    (26, "What have I read in the past 30 days?",
     f"SELECT DISTINCT title FROM immersion_event WHERE {READING} AND title IS NOT NULL "
     f"AND timestamp BETWEEN date('now', '-30 days') AND {TODAY}", False, False),
    (27, "How much anime did I watch last week?",
     f"SELECT SUM(duration) FROM immersion_event "
     f"WHERE medium = 'anime' AND {LAST_WEEK}", False, False),
    (28, "What is my most immersed source since the start of last month?",
     f"SELECT title, SUM(duration) FROM immersion_event WHERE title IS NOT NULL "
     f"AND timestamp BETWEEN date('now', 'start of month', '-1 month') AND {TODAY} "
     f"GROUP BY title ORDER BY SUM(duration) DESC LIMIT 1", True, False),
    (29, "Number of different titles immersed in during the last 3 months",
     f"SELECT COUNT(DISTINCT title) FROM immersion_event WHERE title IS NOT NULL "
     f"AND timestamp BETWEEN date('now', '-3 months') AND {TODAY}", False, False),
    # --- Time patterns ---
    (30, "When am I most likely to play a video game?",
     "SELECT time_of_day, SUM(duration) FROM immersion_event "
     "WHERE medium = 'game' AND time_of_day IS NOT NULL "
     "GROUP BY time_of_day ORDER BY SUM(duration) DESC LIMIT 1", True, False),
    (31, "What day of the week am I immersing the least?",
     f"SELECT {WEEKDAY_NAME} AS weekday, SUM(duration) FROM immersion_event "
     f"GROUP BY strftime('%w', timestamp) ORDER BY SUM(duration) ASC LIMIT 1", True, False),
    (32, "Best day of week for immersion",
     f"SELECT {WEEKDAY_NAME} AS weekday, SUM(duration) FROM immersion_event "
     f"GROUP BY strftime('%w', timestamp) ORDER BY SUM(duration) DESC LIMIT 1", True, False),
    # --- Comparisons ---
    (33, "Amoutn of time spend reading this year books vs manga",
     f"SELECT medium, SUM(duration) FROM immersion_event "
     f"WHERE medium IN ('novel', 'manga') AND {THIS_YEAR} GROUP BY medium", False, False),
    (34, "How much have I read this month vs last month?",
     f"SELECT strftime('%Y-%m', timestamp) AS month, SUM(duration) FROM immersion_event "
     f"WHERE {READING} AND timestamp BETWEEN date('now', 'start of month', '-1 month') "
     f"AND date('now', 'start of month', '+1 month', '-1 day') "
     f"GROUP BY month", False, False),
    (35, "How much more did I watch anime than drama?",
     "SELECT SUM(CASE WHEN medium = 'anime' THEN duration ELSE 0 END) "
     "- SUM(CASE WHEN medium = 'drama' THEN duration ELSE 0 END) FROM immersion_event",
     False, False),
    (36, "Did I spend more days reading novels or watching anime",
     "SELECT medium, COUNT(DISTINCT timestamp) FROM immersion_event "
     "WHERE medium IN ('novel', 'anime') GROUP BY medium", False, False),
    # --- Averages and extremes ---
    (37, "Average amount of time per novel reading session",
     "SELECT AVG(duration) FROM immersion_event WHERE medium = 'novel'", False, False),
    (38, "Longest immersion session for any kind of reading.",
     f"SELECT title, duration FROM immersion_event WHERE {READING} "
     f"ORDER BY duration DESC LIMIT 1", True, False),
    (39, "What is my average immersion per day on active days",
     "SELECT SUM(duration) * 1.0 / COUNT(DISTINCT timestamp) FROM immersion_event",
     False, False),
    # --- No-data and unanswerable ---
    (40, "How many days reading in 2023?",
     f"SELECT COUNT(DISTINCT timestamp) FROM immersion_event "
     f"WHERE {READING} AND strftime('%Y', timestamp) = '2023'", False, True),
    (41, "What was my favorite book this year?", UNANSWERABLE, False, False),
    (42, "How many pages did I read in June?", UNANSWERABLE, False, False),
)
