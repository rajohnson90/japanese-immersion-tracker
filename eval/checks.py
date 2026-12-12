"""Checks that a seeded database meets the harness requirements.

Each check returns a list of problem strings; an empty list means it passed.
The requirements come from docs/adr/0002-text-to-sql-evaluation.md and from
the 42 seed questions in eval/seed_questions.md.
"""

import sqlite3
from datetime import date

from eval import config

TODAY = config.PINNED_TODAY
YEAR = str(TODAY.year)
TODAY_ISO = TODAY.isoformat()
READING_SQL = "medium IN ('novel', 'manga')"


def _iso(year: int, month: int, day: int) -> str:
    return date(year, month, day).isoformat()


# (label, start, end, mediums or None, minimum number of events). Both ends are
# inclusive. These make sure each seed question has data to answer it.
WINDOWS = (
    ("anime this year", _iso(2026, 1, 1), _iso(2026, 12, 15), ("anime",), 30),
    ("reading in 2026", _iso(2026, 1, 1), _iso(2026, 12, 15), config.READING, 60),
    ("manga in 2026", _iso(2026, 1, 1), _iso(2026, 12, 15), ("manga",), 20),
    ("reading Jan-Mar 2026", _iso(2026, 1, 1), _iso(2026, 3, 31), config.READING, 15),
    ("reading in June 2026", _iso(2026, 6, 1), _iso(2026, 6, 30), config.READING, 5),
    ("reading Jun-Jul 2026", _iso(2026, 6, 1), _iso(2026, 7, 31), config.READING, 15),
    ("manga in July 2026", _iso(2026, 7, 1), _iso(2026, 7, 31), ("manga",), 3),
    ("manga in September 2026", _iso(2026, 9, 1), _iso(2026, 9, 30), ("manga",), 3),
    ("manga in summer 2026", _iso(2026, 6, 1), _iso(2026, 8, 31), ("manga",), 10),
    ("games Jun-Sep 2026", _iso(2026, 6, 1), _iso(2026, 9, 30), ("game",), 10),
    ("games Jul-Dec 2026", _iso(2026, 7, 1), _iso(2026, 12, 15), ("game",), 15),
    ("any, Jul 21-31 2026", _iso(2026, 7, 21), _iso(2026, 7, 31), None, 5),
    ("any, since Aug 12 2026", _iso(2026, 8, 12), _iso(2026, 12, 15), None, 50),
    ("reading Feb 4-Mar 5 2026", _iso(2026, 2, 4), _iso(2026, 3, 5), config.READING, 6),
    ("reading Feb 5-24 2025", _iso(2025, 2, 5), _iso(2025, 2, 24), config.READING, 3),
    ("reading, past 30 days", _iso(2026, 11, 16), _iso(2026, 12, 15), config.READING, 3),
    ("anime, last week", _iso(2026, 12, 7), _iso(2026, 12, 13), ("anime",), 2),
    ("reading, this month", _iso(2026, 12, 1), _iso(2026, 12, 15), config.READING, 2),
    ("reading, last month", _iso(2026, 11, 1), _iso(2026, 11, 30), config.READING, 4),
    ("any, since Nov 1", _iso(2026, 11, 1), _iso(2026, 12, 15), None, 20),
    ("any, last 3 months", _iso(2026, 9, 16), _iso(2026, 12, 15), None, 40),
)

# (title, minimum number of events)
TITLE_MINIMUMS = (
    ("Tales of Vesperia", 3),
    ("AI: The Somnium Files", 3),
    ("AI: The Somnium Files - nirvanA Initiative", 3),
    ("灰と幻想のグリムガル, Vol. 4", 3),
    ("灰と幻想のグリムガル, Vol. 3", 1),
    ("灰と幻想のグリムガル, Vol. 5", 1),
)

_THIS_YEAR = f"timestamp >= '{YEAR}-01-01'"

# (label, SQL returning one value per group, best first; n). The value at rank
# n must differ from the value at rank n + 1, so the top-n answer is unique.
RANKINGS = (
    (
        "top 2 games this year",
        f"SELECT SUM(duration) FROM immersion_event WHERE medium = 'game' "
        f"AND title IS NOT NULL AND {_THIS_YEAR} GROUP BY title ORDER BY 1 DESC",
        2,
    ),
    (
        "most played game Jun-Sep",
        f"SELECT SUM(duration) FROM immersion_event WHERE medium = 'game' "
        f"AND title IS NOT NULL AND timestamp BETWEEN '{YEAR}-06-01' AND '{YEAR}-09-30' "
        f"GROUP BY title ORDER BY 1 DESC",
        1,
    ),
    (
        "top 4 reading titles Jan-Mar",
        f"SELECT SUM(duration) FROM immersion_event WHERE {READING_SQL} "
        f"AND title IS NOT NULL AND timestamp BETWEEN '{YEAR}-01-01' AND '{YEAR}-03-31' "
        f"GROUP BY title ORDER BY 1 DESC",
        4,
    ),
    (
        "top 4 reading titles this year",
        f"SELECT SUM(duration) FROM immersion_event WHERE {READING_SQL} "
        f"AND title IS NOT NULL AND {_THIS_YEAR} GROUP BY title ORDER BY 1 DESC",
        4,
    ),
    (
        "top 3 manga with a title this year",
        f"SELECT SUM(duration) FROM immersion_event WHERE medium = 'manga' "
        f"AND title IS NOT NULL AND {_THIS_YEAR} GROUP BY title ORDER BY 1 DESC",
        3,
    ),
    (
        "top 3 media by minutes",
        "SELECT SUM(duration) FROM immersion_event GROUP BY medium ORDER BY 1 DESC",
        3,
    ),
    (
        "top 3 media by days",
        "SELECT COUNT(DISTINCT timestamp) FROM immersion_event "
        "GROUP BY medium ORDER BY 1 DESC",
        3,
    ),
    (
        "top 2 media with a title this year",
        f"SELECT SUM(duration) FROM immersion_event WHERE title IS NOT NULL "
        f"AND {_THIS_YEAR} GROUP BY medium ORDER BY 1 DESC",
        2,
    ),
    (
        "most immersed title since Nov 1",
        f"SELECT SUM(duration) FROM immersion_event WHERE title IS NOT NULL "
        f"AND timestamp BETWEEN '{YEAR}-11-01' AND '{TODAY_ISO}' "
        f"GROUP BY title ORDER BY 1 DESC",
        1,
    ),
    (
        "most immersed weekday",
        "SELECT SUM(duration) FROM immersion_event "
        "GROUP BY strftime('%w', timestamp) ORDER BY 1 DESC",
        1,
    ),
    (
        "least immersed weekday",
        "SELECT SUM(duration) FROM immersion_event "
        "GROUP BY strftime('%w', timestamp) ORDER BY 1 ASC",
        1,
    ),
    (
        "game time of day",
        "SELECT SUM(duration) FROM immersion_event WHERE medium = 'game' "
        "AND time_of_day IS NOT NULL GROUP BY time_of_day ORDER BY 1 DESC",
        1,
    ),
    (
        "longest reading session",
        f"SELECT duration FROM immersion_event WHERE {READING_SQL} "
        f"ORDER BY duration DESC",
        1,
    ),
)


def _scalar(connection, sql, params=()):
    return connection.execute(sql, params).fetchone()[0]


def check_valid_data(connection) -> list[str]:
    problems = []
    bad_dates = _scalar(
        connection,
        "SELECT COUNT(*) FROM immersion_event WHERE timestamp NOT GLOB "
        "'[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'",
    )
    if bad_dates:
        problems.append(f"{bad_dates} events have a timestamp that is not YYYY-MM-DD")
    mediums = ",".join(f"'{m}'" for m in config.MEDIUMS)
    bad_mediums = _scalar(
        connection,
        f"SELECT COUNT(*) FROM immersion_event WHERE medium NOT IN ({mediums})",
    )
    if bad_mediums:
        problems.append(f"{bad_mediums} events have an unknown medium")
    buckets = ",".join(f"'{b}'" for b in config.TIME_OF_DAY)
    bad_buckets = _scalar(
        connection,
        "SELECT COUNT(*) FROM immersion_event "
        f"WHERE time_of_day IS NOT NULL AND time_of_day NOT IN ({buckets})",
    )
    if bad_buckets:
        problems.append(f"{bad_buckets} events have an unknown time_of_day")
    if _scalar(connection, "SELECT COUNT(*) FROM immersion_event WHERE duration <= 0"):
        problems.append("some events have a non-positive duration")
    return problems


def check_date_range(connection) -> list[str]:
    problems = []
    after_today = _scalar(
        connection,
        "SELECT COUNT(*) FROM immersion_event WHERE timestamp > ?",
        (TODAY_ISO,),
    )
    if after_today:
        problems.append(f"{after_today} events are after the pinned today")
    in_2023 = _scalar(
        connection,
        "SELECT COUNT(*) FROM immersion_event WHERE strftime('%Y', timestamp) = '2023'",
    )
    if in_2023:
        problems.append(f"{in_2023} events are in 2023 (the no-data question)")
    for year in ("2025", "2026"):
        count = _scalar(
            connection,
            "SELECT COUNT(*) FROM immersion_event WHERE strftime('%Y', timestamp) = ?",
            (year,),
        )
        if not count:
            problems.append(f"no events in {year}")
    return problems


def check_clear_days(connection) -> list[str]:
    problems = []
    for day in sorted(config.CLEAR_DAYS):
        count = _scalar(
            connection,
            "SELECT COUNT(*) FROM immersion_event WHERE timestamp = ?",
            (day.isoformat(),),
        )
        if count:
            problems.append(f"{count} events on boundary day {day.isoformat()}")
    return problems


def check_anchors(connection) -> list[str]:
    problems = []
    for day, allowed in config.ANCHORS:
        mediums = allowed or config.MEDIUMS
        placeholders = ",".join("?" for _ in mediums)
        count = _scalar(
            connection,
            "SELECT COUNT(*) FROM immersion_event "
            f"WHERE timestamp = ? AND medium IN ({placeholders})",
            (day.isoformat(), *mediums),
        )
        if not count:
            problems.append(f"no {'/'.join(mediums)} event on anchor day {day.isoformat()}")
    return problems


def check_coverage(connection) -> list[str]:
    problems = []
    weekdays = _scalar(
        connection, "SELECT COUNT(DISTINCT strftime('%w', timestamp)) FROM immersion_event"
    )
    if weekdays != 7:
        problems.append(f"only {weekdays} of 7 weekdays have events")
    buckets = _scalar(
        connection,
        "SELECT COUNT(DISTINCT time_of_day) FROM immersion_event "
        "WHERE time_of_day IS NOT NULL",
    )
    if buckets != len(config.TIME_OF_DAY):
        problems.append(f"only {buckets} time_of_day buckets have events")
    game_buckets = _scalar(
        connection,
        "SELECT COUNT(DISTINCT time_of_day) FROM immersion_event "
        "WHERE medium = 'game' AND time_of_day IS NOT NULL",
    )
    if game_buckets != len(config.TIME_OF_DAY):
        problems.append(f"only {game_buckets} time_of_day buckets have game events")
    for medium in config.MEDIUMS:
        if not _scalar(
            connection, "SELECT COUNT(*) FROM immersion_event WHERE medium = ?", (medium,)
        ):
            problems.append(f"no {medium} events")
    if _scalar(connection, "SELECT COUNT(*) FROM immersion_event WHERE title IS NULL") < 5:
        problems.append("fewer than 5 events with a NULL title")
    if (
        _scalar(
            connection,
            "SELECT COUNT(*) FROM immersion_event WHERE time_of_day IS NULL",
        )
        < 5
    ):
        problems.append("fewer than 5 events with a NULL time_of_day")
    return problems


def check_windows(connection) -> list[str]:
    problems = []
    for label, start, end, mediums, minimum in WINDOWS:
        sql = "SELECT COUNT(*) FROM immersion_event WHERE timestamp BETWEEN ? AND ?"
        params = [start, end]
        if mediums:
            sql += f" AND medium IN ({','.join('?' for _ in mediums)})"
            params.extend(mediums)
        count = _scalar(connection, sql, params)
        if count < minimum:
            problems.append(f"window '{label}' has {count} events, needs {minimum}")
    return problems


def check_titles(connection) -> list[str]:
    problems = []
    for title, minimum in TITLE_MINIMUMS:
        count = _scalar(
            connection,
            "SELECT COUNT(*) FROM immersion_event WHERE title = ?",
            (title,),
        )
        if count < minimum:
            problems.append(f"title '{title}' has {count} events, needs {minimum}")
    return problems


def check_rankings(connection) -> list[str]:
    problems = []
    for label, sql, n in RANKINGS:
        values = [row[0] for row in connection.execute(sql)]
        if len(values) < n:
            problems.append(f"ranking '{label}': only {len(values)} groups, needs {n}")
        else:
            # Values through rank n + 1 must all differ: a tie at the cutoff
            # makes the top-n set ambiguous, and a tie inside the top n makes
            # the row order ambiguous.
            top = values[: n + 1]
            if len(set(top)) != len(top):
                problems.append(f"ranking '{label}': tied values in the top {n + 1} ({top})")
    return problems


def check_premises(connection) -> list[str]:
    problems = []
    anime = _scalar(
        connection, "SELECT SUM(duration) FROM immersion_event WHERE medium = 'anime'"
    )
    drama = _scalar(
        connection, "SELECT SUM(duration) FROM immersion_event WHERE medium = 'drama'"
    )
    if not anime or not drama or anime <= drama:
        problems.append(f"'how much more anime than drama' needs anime > drama ({anime} vs {drama})")
    novel_days = _scalar(
        connection,
        "SELECT COUNT(DISTINCT timestamp) FROM immersion_event WHERE medium = 'novel'",
    )
    anime_days = _scalar(
        connection,
        "SELECT COUNT(DISTINCT timestamp) FROM immersion_event WHERE medium = 'anime'",
    )
    if novel_days == anime_days:
        problems.append(f"novel and anime have the same number of days ({novel_days})")
    longest = connection.execute(
        f"SELECT title FROM immersion_event WHERE {READING_SQL} "
        "ORDER BY duration DESC LIMIT 1"
    ).fetchone()
    if longest is None or longest[0] is None:
        problems.append("the longest reading session has no title")
    return problems


CHECKS = (
    check_valid_data,
    check_date_range,
    check_clear_days,
    check_anchors,
    check_coverage,
    check_windows,
    check_titles,
    check_rankings,
    check_premises,
)


def check_database(connection: sqlite3.Connection) -> list[str]:
    """Run every check and return all problems found (empty means valid)."""
    problems = []
    for check in CHECKS:
        problems.extend(check(connection))
    return problems
