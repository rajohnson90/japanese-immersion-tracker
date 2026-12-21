"""Imports a flat list of {title, medium, minutes, date} records (the
shape of one extracted entry) into the database, for seeding more test
data to exercise the Statistics tab (Decision 7 in the homework 11 ADR).
Each record gets its own placeholder journal_entry row, since imported
records have no journal text of their own.
"""

import json
import sqlite3

from src import database

PLACEHOLDER_JOURNAL_TEXT = "(imported)"


def import_sessions(path: str, connection: sqlite3.Connection) -> int:
    with open(path) as f:
        records = json.load(f)

    for record in records:
        database.save_journal_entry(
            connection, PLACEHOLDER_JOURNAL_TEXT, record["date"], [record], commit=False
        )
    connection.commit()
    return len(records)
