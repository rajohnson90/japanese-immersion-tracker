"""SQLite persistence layer for the journal app (Decisions 3 and 10 in
adr/homework_11.md): a journal_entry table holding the raw journal text,
and an immersion_event table holding each extracted/corrected entry.
"""

import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent.parent / "data" / "journal.db"


def get_connection() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(DB_PATH)
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def init_db(connection: sqlite3.Connection) -> None:
    connection.execute("""
        CREATE TABLE IF NOT EXISTS journal_entry (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            journal_text TEXT NOT NULL,
            timestamp TEXT NOT NULL
        )
    """)
    connection.execute("""
        CREATE TABLE IF NOT EXISTS immersion_event (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            journal_entry_id INTEGER NOT NULL REFERENCES journal_entry(id),
            title TEXT,
            timestamp TEXT NOT NULL,
            time_of_day TEXT,
            duration INTEGER NOT NULL,
            medium TEXT NOT NULL
        )
    """)
    _migrate_add_time_of_day(connection)
    connection.commit()


TIME_OF_DAY_OPTIONS = ["morning", "afternoon", "night"]


def _migrate_add_time_of_day(connection: sqlite3.Connection) -> None:
    """Databases created before time_of_day existed get the column added
    (nullable, so existing rows become NULL, which the evaluation treats as
    "unknown time of day"). A no-op when the column is already there.
    """
    columns = [row[1] for row in connection.execute("PRAGMA table_info(immersion_event)")]
    if "time_of_day" not in columns:
        connection.execute("ALTER TABLE immersion_event ADD COLUMN time_of_day TEXT")


def save_journal_entry(
    connection: sqlite3.Connection,
    journal_text: str,
    timestamp: str,
    entries: list[dict],
) -> int:
    cursor = connection.execute(
        "INSERT INTO journal_entry (journal_text, timestamp) VALUES (?, ?)",
        (journal_text, timestamp),
    )
    journal_entry_id = cursor.lastrowid
    connection.executemany(
        """
        INSERT INTO immersion_event
            (journal_entry_id, title, timestamp, time_of_day, duration, medium)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        [
            (
                journal_entry_id,
                entry["title"],
                entry["date"],
                entry.get("time_of_day"),
                entry["minutes"],
                entry["medium"],
            )
            for entry in entries
        ],
    )
    connection.commit()
    return journal_entry_id


def get_minutes_by_month_and_medium(
    connection: sqlite3.Connection,
) -> list[tuple[str, str, int]]:
    """Decision 7's Month-to-Month Comparison, split by medium so each
    month's total can be rendered as a stacked bar.
    """
    return connection.execute("""
        SELECT strftime('%Y-%m', timestamp) AS month, medium,
               SUM(duration) AS total_minutes
        FROM immersion_event
        GROUP BY month, medium
        ORDER BY month, medium
    """).fetchall()


def get_minutes_by_day_and_medium(
    connection: sqlite3.Connection, start: str, end: str
) -> list[tuple[str, str, int]]:
    """Per-day breakdown by medium within [start, end], for the Daily,
    Weekly, and Month breakdown visualizations in Decision 7.
    """
    return connection.execute(
        """
        SELECT timestamp AS day, medium, SUM(duration) AS total_minutes
        FROM immersion_event
        WHERE timestamp BETWEEN ? AND ?
        GROUP BY day, medium
        ORDER BY day, medium
        """,
        (start, end),
    ).fetchall()


def get_minutes_by_year_and_medium(
    connection: sqlite3.Connection,
) -> list[tuple[str, str, int]]:
    """Decision 7's Year-By-Year Breakdown: total minutes per calendar
    year, split by medium.
    """
    return connection.execute("""
        SELECT strftime('%Y', timestamp) AS year, medium,
               SUM(duration) AS total_minutes
        FROM immersion_event
        GROUP BY year, medium
        ORDER BY year, medium
    """).fetchall()


def get_latest_entry_date(connection: sqlite3.Connection) -> str | None:
    """Most recent date with any logged entry, used to default the Daily/
    Weekly/Month/Year breakdowns to the most recent period with data.
    """
    row = connection.execute("SELECT MAX(timestamp) FROM immersion_event").fetchone()
    return row[0]


def get_distinct_years(connection: sqlite3.Connection) -> list[str]:
    """Every "YYYY" year with at least one entry, oldest first - for
    populating the Year Breakdown and Month Breakdown year selectors.
    """
    rows = connection.execute("""
        SELECT DISTINCT strftime('%Y', timestamp) AS year
        FROM immersion_event
        ORDER BY year
    """).fetchall()
    return [row[0] for row in rows]


def get_minutes_by_title(
    connection: sqlite3.Connection, start: str, end: str, title: str
) -> int:
    """Total minutes logged for one title within [start, end], backing
    Ask Llama's hours_by_title tool (Decision 11).
    """
    row = connection.execute(
        "SELECT SUM(duration) FROM immersion_event "
        "WHERE title = ? AND timestamp BETWEEN ? AND ?",
        (title, start, end),
    ).fetchone()
    return row[0] or 0


def get_minutes_by_medium(
    connection: sqlite3.Connection, start: str, end: str, medium: str
) -> int:
    """Total minutes logged for one medium within [start, end], backing
    Ask Llama's hours_by_medium tool (Decision 11).
    """
    row = connection.execute(
        "SELECT SUM(duration) FROM immersion_event "
        "WHERE medium = ? AND timestamp BETWEEN ? AND ?",
        (medium, start, end),
    ).fetchone()
    return row[0] or 0


def get_top_titles_by_duration(
    connection: sqlite3.Connection, start: str, end: str, n: int
) -> list[tuple[str, int]]:
    """The n titles with the most minutes logged within [start, end],
    excluding untitled entries. Backs Ask Llama's top_titles tool
    (Decision 11).
    """
    return connection.execute(
        """
        SELECT title, SUM(duration) AS total_duration
        FROM immersion_event
        WHERE title IS NOT NULL AND timestamp BETWEEN ? AND ?
        GROUP BY title
        ORDER BY total_duration DESC
        LIMIT ?
        """,
        (start, end, n),
    ).fetchall()


def get_top_mediums_by_duration(
    connection: sqlite3.Connection, start: str, end: str, n: int
) -> list[tuple[str, int]]:
    """The n mediums with the most minutes logged within [start, end].
    Backs Ask Llama's top_mediums tool (Decision 11).
    """
    return connection.execute(
        """
        SELECT medium, SUM(duration) AS total_duration
        FROM immersion_event
        WHERE timestamp BETWEEN ? AND ?
        GROUP BY medium
        ORDER BY total_duration DESC
        LIMIT ?
        """,
        (start, end, n),
    ).fetchall()


def get_busiest_month(
    connection: sqlite3.Connection, start: str, end: str
) -> tuple[str, int] | None:
    """The "YYYY-MM" month with the most minutes logged within [start,
    end], or None if nothing was logged. Backs Ask Llama's busiest_month
    tool (Decision 11).
    """
    return connection.execute(
        """
        SELECT strftime('%Y-%m', timestamp) AS month, SUM(duration) AS total_minutes
        FROM immersion_event
        WHERE timestamp BETWEEN ? AND ?
        GROUP BY month
        ORDER BY total_minutes DESC
        LIMIT 1
        """,
        (start, end),
    ).fetchone()


def get_busiest_year(
    connection: sqlite3.Connection, start: str, end: str
) -> tuple[str, int] | None:
    """The "YYYY" year with the most minutes logged within [start, end],
    or None if nothing was logged. Backs Ask Llama's busiest_year tool
    (Decision 11).
    """
    return connection.execute(
        """
        SELECT strftime('%Y', timestamp) AS year, SUM(duration) AS total_minutes
        FROM immersion_event
        WHERE timestamp BETWEEN ? AND ?
        GROUP BY year
        ORDER BY total_minutes DESC
        LIMIT 1
        """,
        (start, end),
    ).fetchone()


def get_all_immersion_events(
    connection: sqlite3.Connection,
) -> list[tuple[str, str | None, str, int]]:
    """Every immersion_event row as (timestamp, title, medium, duration),
    newest first, for the Immersion Log tab.
    """
    return connection.execute("""
        SELECT timestamp, title, medium, duration
        FROM immersion_event
        ORDER BY timestamp DESC, id DESC
    """).fetchall()
