import json
import sqlite3

import pytest

from src import database
from src.import_sessions import PLACEHOLDER_JOURNAL_TEXT, import_sessions


@pytest.fixture
def connection():
    conn = sqlite3.connect(":memory:")
    database.init_db(conn)
    yield conn
    conn.close()


def write_sessions_file(tmp_path, records):
    path = tmp_path / "sessions.json"
    path.write_text(json.dumps(records))
    return str(path)


# --- import_sessions ---


def test_import_sessions_returns_the_record_count(tmp_path, connection):
    records = [
        {"title": "A", "medium": "anime", "minutes": 23, "date": "2026-12-05"},
        {"title": "B", "medium": "novel", "minutes": 60, "date": "2026-12-06"},
    ]
    path = write_sessions_file(tmp_path, records)

    assert import_sessions(path, connection) == 2


def test_import_sessions_creates_one_journal_entry_per_record(tmp_path, connection):
    records = [
        {"title": "A", "medium": "anime", "minutes": 23, "date": "2026-12-05"},
        {"title": "B", "medium": "novel", "minutes": 60, "date": "2026-12-06"},
    ]
    path = write_sessions_file(tmp_path, records)

    import_sessions(path, connection)

    rows = connection.execute(
        "SELECT journal_text, timestamp FROM journal_entry ORDER BY id"
    ).fetchall()
    assert rows == [
        (PLACEHOLDER_JOURNAL_TEXT, "2026-12-05"),
        (PLACEHOLDER_JOURNAL_TEXT, "2026-12-06"),
    ]


def test_import_sessions_inserts_each_record_as_an_immersion_event(
    tmp_path, connection
):
    records = [{"title": "A", "medium": "anime", "minutes": 23, "date": "2026-12-05"}]
    path = write_sessions_file(tmp_path, records)

    import_sessions(path, connection)

    row = connection.execute(
        "SELECT title, timestamp, duration, medium FROM immersion_event"
    ).fetchone()
    assert row == ("A", "2026-12-05", 23, "anime")


def test_import_sessions_handles_a_null_title(tmp_path, connection):
    records = [{"title": None, "medium": "anime", "minutes": 30, "date": "2026-12-05"}]
    path = write_sessions_file(tmp_path, records)

    import_sessions(path, connection)

    title = connection.execute("SELECT title FROM immersion_event").fetchone()[0]
    assert title is None


def test_import_sessions_raises_on_malformed_json(tmp_path, connection):
    path = tmp_path / "sessions.json"
    path.write_text("not valid json")

    with pytest.raises(json.JSONDecodeError):
        import_sessions(str(path), connection)


def test_import_sessions_raises_on_missing_file(connection):
    with pytest.raises(OSError):
        import_sessions("/no/such/file.json", connection)
