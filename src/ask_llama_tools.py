"""Fixed query tools for the Ask Llama tab (Decision 11 in
the homework 11 ADR): the model picks one of these and fills in its
arguments. The actual SQL lives in database.py alongside every other
query in the app - in this (Fixed tools) mode the model never writes SQL
itself, and this module just adapts that data (minutes) into what these
tools promise (hours).
"""

import sqlite3

from src import database, visualization_data


def hours_by_title(
    connection: sqlite3.Connection, start: str, end: str, title: str
) -> float:
    return database.get_minutes_by_title(connection, start, end, title) / 60.0


def hours_by_medium(
    connection: sqlite3.Connection, start: str, end: str, medium: str
) -> float:
    return database.get_minutes_by_medium(connection, start, end, medium) / 60.0


def _top_by_duration_in_hours(rows: list[tuple[str, int]]) -> list[tuple[str, float]]:
    return [(label, total_minutes / 60.0) for label, total_minutes in rows]


def top_titles(
    connection: sqlite3.Connection, start: str, end: str, n: int
) -> list[tuple[str, float]]:
    return _top_by_duration_in_hours(
        database.get_top_titles_by_duration(connection, start, end, n)
    )


def top_mediums(
    connection: sqlite3.Connection, start: str, end: str, n: int
) -> list[tuple[str, float]]:
    return _top_by_duration_in_hours(
        database.get_top_mediums_by_duration(connection, start, end, n)
    )


def _busiest_period(
    row: tuple[str, int] | None, label_formatter
) -> tuple[str, float] | None:
    if row is None:
        return None
    period, total_minutes = row
    return label_formatter(period), total_minutes / 60.0


def busiest_month(
    connection: sqlite3.Connection, start: str, end: str
) -> tuple[str, float] | None:
    return _busiest_period(
        database.get_busiest_month(connection, start, end),
        visualization_data.format_month_label,
    )


def busiest_year(
    connection: sqlite3.Connection, start: str, end: str
) -> tuple[str, float] | None:
    return _busiest_period(
        database.get_busiest_year(connection, start, end),
        visualization_data.format_year_label,
    )


TOOLS = {
    "hours_by_title": hours_by_title,
    "hours_by_medium": hours_by_medium,
    "top_titles": top_titles,
    "top_mediums": top_mediums,
    "busiest_month": busiest_month,
    "busiest_year": busiest_year,
}
