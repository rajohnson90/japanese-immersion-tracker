import sqlite3

import pytest

from src import database


@pytest.fixture
def connection():
    conn = sqlite3.connect(":memory:")
    database.init_db(conn)
    yield conn
    conn.close()


# --- init_db ---


def test_init_db_creates_journal_entry_table(connection):
    columns = [row[1] for row in connection.execute("PRAGMA table_info(journal_entry)")]
    assert columns == ["id", "journal_text", "timestamp"]


def test_init_db_creates_immersion_event_table(connection):
    columns = [
        row[1] for row in connection.execute("PRAGMA table_info(immersion_event)")
    ]
    assert columns == [
        "id",
        "journal_entry_id",
        "title",
        "timestamp",
        "time_of_day",
        "duration",
        "medium",
    ]


def test_init_db_is_idempotent(connection):
    database.init_db(connection)
    database.init_db(connection)


def test_init_db_adds_time_of_day_to_an_old_database():
    old = sqlite3.connect(":memory:")
    old.execute("CREATE TABLE journal_entry (id INTEGER PRIMARY KEY AUTOINCREMENT, "
                "journal_text TEXT NOT NULL, timestamp TEXT NOT NULL)")
    old.execute("CREATE TABLE immersion_event (id INTEGER PRIMARY KEY AUTOINCREMENT, "
                "journal_entry_id INTEGER NOT NULL REFERENCES journal_entry(id), "
                "title TEXT, timestamp TEXT NOT NULL, duration INTEGER NOT NULL, "
                "medium TEXT NOT NULL)")
    old.execute("INSERT INTO journal_entry (journal_text, timestamp) VALUES ('x', '2026-01-01')")
    old.execute("INSERT INTO immersion_event (journal_entry_id, title, timestamp, duration, medium) "
                "VALUES (1, 'A', '2026-01-01', 30, 'anime')")

    database.init_db(old)
    database.init_db(old)  # running again must not fail

    assert old.execute("SELECT title, time_of_day, duration FROM immersion_event").fetchall() == [
        ("A", None, 30)
    ]
    old.close()


def test_save_journal_entry_stores_time_of_day_and_defaults_to_null(connection):
    database.save_journal_entry(
        connection,
        "x",
        "2026-12-05",
        [
            {"title": "A", "medium": "anime", "minutes": 20, "date": "2026-12-05",
             "time_of_day": "night"},
            {"title": "B", "medium": "novel", "minutes": 30, "date": "2026-12-05"},
        ],
    )
    rows = connection.execute(
        "SELECT title, time_of_day FROM immersion_event ORDER BY id"
    ).fetchall()
    assert rows == [("A", "night"), ("B", None)]


# --- save_journal_entry ---


def test_save_journal_entry_inserts_journal_entry_row(connection):
    database.save_journal_entry(connection, "watched anime", "2026-12-05", [])

    rows = connection.execute(
        "SELECT journal_text, timestamp FROM journal_entry"
    ).fetchall()
    assert rows == [("watched anime", "2026-12-05")]


def test_save_journal_entry_inserts_immersion_events_linked_by_fk(connection):
    entries = [
        {"title": "A", "medium": "anime", "minutes": 23, "date": "2026-12-05"},
        {"title": "B", "medium": "novel", "minutes": 60, "date": "2026-12-05"},
    ]

    journal_entry_id = database.save_journal_entry(
        connection, "watched anime", "2026-12-05", entries
    )

    rows = connection.execute(
        "SELECT journal_entry_id, title, timestamp, duration, medium "
        "FROM immersion_event ORDER BY id"
    ).fetchall()
    assert rows == [
        (journal_entry_id, "A", "2026-12-05", 23, "anime"),
        (journal_entry_id, "B", "2026-12-05", 60, "novel"),
    ]


def test_save_journal_entry_with_no_entries_inserts_no_events(connection):
    database.save_journal_entry(connection, "nothing today", "2026-12-05", [])

    count = connection.execute("SELECT COUNT(*) FROM immersion_event").fetchone()[0]
    assert count == 0


def test_save_journal_entry_allows_a_null_title(connection):
    # The extraction schema allows title: null for entries with no
    # specific name stated (e.g. "watched an anime for 30 minutes").
    entries = [{"title": None, "medium": "anime", "minutes": 30, "date": "2026-12-05"}]

    database.save_journal_entry(connection, "watched anime", "2026-12-05", entries)

    title = connection.execute("SELECT title FROM immersion_event").fetchone()[0]
    assert title is None


def test_save_journal_entry_returns_the_new_journal_entry_id(connection):
    first_id = database.save_journal_entry(connection, "first", "2026-12-05", [])
    second_id = database.save_journal_entry(connection, "second", "2026-12-06", [])

    assert second_id == first_id + 1


# --- get_minutes_by_month_and_medium ---


def test_get_minutes_by_month_and_medium_sums_within_each_group(connection):
    database.save_journal_entry(
        connection,
        "november",
        "2026-11-01",
        [{"title": "A", "medium": "anime", "minutes": 60, "date": "2026-11-01"}],
    )
    database.save_journal_entry(
        connection,
        "december",
        "2026-12-05",
        [
            {"title": "B", "medium": "anime", "minutes": 90, "date": "2026-12-05"},
            {"title": "C", "medium": "novel", "minutes": 30, "date": "2026-12-10"},
        ],
    )

    assert database.get_minutes_by_month_and_medium(connection) == [
        ("2026-11", "anime", 60),
        ("2026-12", "anime", 90),
        ("2026-12", "novel", 30),
    ]


def test_get_minutes_by_month_and_medium_returns_empty_list_with_no_events(
    connection,
):
    assert database.get_minutes_by_month_and_medium(connection) == []


# --- get_minutes_by_day_and_medium ---


def test_get_minutes_by_day_and_medium_sums_within_each_group(connection):
    database.save_journal_entry(
        connection,
        "test",
        "2026-12-05",
        [
            {"title": "A", "medium": "anime", "minutes": 30, "date": "2026-12-05"},
            {"title": "B", "medium": "anime", "minutes": 20, "date": "2026-12-05"},
            {"title": "C", "medium": "novel", "minutes": 60, "date": "2026-12-06"},
        ],
    )

    assert database.get_minutes_by_day_and_medium(
        connection, "2026-12-05", "2026-12-06"
    ) == [
        ("2026-12-05", "anime", 50),
        ("2026-12-06", "novel", 60),
    ]


def test_get_minutes_by_day_and_medium_respects_the_date_range(connection):
    database.save_journal_entry(
        connection,
        "test",
        "2026-12-01",
        [{"title": "A", "medium": "anime", "minutes": 30, "date": "2026-12-01"}],
    )
    database.save_journal_entry(
        connection,
        "test",
        "2026-12-10",
        [{"title": "B", "medium": "anime", "minutes": 30, "date": "2026-12-10"}],
    )

    assert (
        database.get_minutes_by_day_and_medium(connection, "2026-12-05", "2026-12-06")
        == []
    )


# --- get_minutes_by_year_and_medium ---


def test_get_minutes_by_year_and_medium_sums_within_each_group(connection):
    database.save_journal_entry(
        connection,
        "test",
        "2025-06-01",
        [{"title": "A", "medium": "anime", "minutes": 30, "date": "2025-06-01"}],
    )
    database.save_journal_entry(
        connection,
        "test",
        "2026-01-01",
        [
            {"title": "B", "medium": "anime", "minutes": 20, "date": "2026-01-01"},
            {"title": "C", "medium": "novel", "minutes": 60, "date": "2026-02-01"},
        ],
    )

    assert database.get_minutes_by_year_and_medium(connection) == [
        ("2025", "anime", 30),
        ("2026", "anime", 20),
        ("2026", "novel", 60),
    ]


# --- get_latest_entry_date ---


def test_get_latest_entry_date_returns_the_most_recent_date(connection):
    database.save_journal_entry(
        connection,
        "test",
        "2026-01-01",
        [{"title": "A", "medium": "anime", "minutes": 30, "date": "2026-01-01"}],
    )
    database.save_journal_entry(
        connection,
        "test",
        "2026-12-05",
        [{"title": "B", "medium": "anime", "minutes": 30, "date": "2026-12-05"}],
    )

    assert database.get_latest_entry_date(connection) == "2026-12-05"


def test_get_latest_entry_date_returns_none_with_no_events(connection):
    assert database.get_latest_entry_date(connection) is None


# --- get_distinct_years ---


def test_get_distinct_years_returns_sorted_unique_years(connection):
    database.save_journal_entry(
        connection,
        "test",
        "2026-01-01",
        [{"title": "A", "medium": "anime", "minutes": 30, "date": "2026-01-01"}],
    )
    database.save_journal_entry(
        connection,
        "test",
        "2025-01-01",
        [{"title": "B", "medium": "anime", "minutes": 30, "date": "2025-01-01"}],
    )

    assert database.get_distinct_years(connection) == ["2025", "2026"]


def test_get_distinct_years_returns_empty_list_with_no_events(connection):
    assert database.get_distinct_years(connection) == []


# --- get_all_immersion_events ---


def test_get_all_immersion_events_orders_newest_first(connection):
    database.save_journal_entry(
        connection,
        "test",
        "2026-01-01",
        [{"title": "A", "medium": "anime", "minutes": 30, "date": "2026-01-01"}],
    )
    database.save_journal_entry(
        connection,
        "test",
        "2026-06-01",
        [{"title": "B", "medium": "novel", "minutes": 60, "date": "2026-06-01"}],
    )

    assert database.get_all_immersion_events(connection) == [
        ("2026-06-01", "B", "novel", 60),
        ("2026-01-01", "A", "anime", 30),
    ]


def test_get_all_immersion_events_breaks_same_day_ties_by_newest_insert(connection):
    database.save_journal_entry(
        connection,
        "test",
        "2026-01-01",
        [{"title": "First", "medium": "anime", "minutes": 30, "date": "2026-01-01"}],
    )
    database.save_journal_entry(
        connection,
        "test",
        "2026-01-01",
        [{"title": "Second", "medium": "anime", "minutes": 30, "date": "2026-01-01"}],
    )

    titles = [row[1] for row in database.get_all_immersion_events(connection)]
    assert titles == ["Second", "First"]


def test_get_all_immersion_events_includes_null_titles(connection):
    database.save_journal_entry(
        connection,
        "test",
        "2026-01-01",
        [{"title": None, "medium": "anime", "minutes": 30, "date": "2026-01-01"}],
    )

    assert database.get_all_immersion_events(connection) == [
        ("2026-01-01", None, "anime", 30)
    ]


def test_get_all_immersion_events_returns_empty_list_with_no_events(connection):
    assert database.get_all_immersion_events(connection) == []


# --- get_minutes_by_title ---


def test_get_minutes_by_title_sums_within_range(connection):
    database.save_journal_entry(
        connection,
        "test",
        "2026-01-01",
        [
            {"title": "A", "medium": "anime", "minutes": 60, "date": "2026-01-10"},
            {"title": "A", "medium": "anime", "minutes": 30, "date": "2026-02-01"},
            {"title": "B", "medium": "novel", "minutes": 120, "date": "2026-01-15"},
        ],
    )

    assert (
        database.get_minutes_by_title(connection, "2026-01-01", "2026-12-31", "A") == 90
    )


def test_get_minutes_by_title_respects_the_date_range(connection):
    database.save_journal_entry(
        connection,
        "test",
        "2026-01-01",
        [
            {"title": "A", "medium": "anime", "minutes": 60, "date": "2026-01-10"},
            {"title": "A", "medium": "anime", "minutes": 30, "date": "2026-02-01"},
        ],
    )

    assert (
        database.get_minutes_by_title(connection, "2026-01-01", "2026-01-31", "A") == 60
    )


def test_get_minutes_by_title_returns_zero_when_no_match(connection):
    assert (
        database.get_minutes_by_title(connection, "2026-01-01", "2026-12-31", "A") == 0
    )


# --- get_minutes_by_medium ---


def test_get_minutes_by_medium_sums_within_range(connection):
    database.save_journal_entry(
        connection,
        "test",
        "2026-01-01",
        [
            {"title": "A", "medium": "anime", "minutes": 60, "date": "2026-01-10"},
            {"title": "A", "medium": "anime", "minutes": 30, "date": "2026-02-01"},
            {"title": "B", "medium": "novel", "minutes": 120, "date": "2026-01-15"},
        ],
    )

    assert (
        database.get_minutes_by_medium(connection, "2026-01-01", "2026-12-31", "anime")
        == 90
    )


def test_get_minutes_by_medium_returns_zero_when_no_match(connection):
    assert (
        database.get_minutes_by_medium(connection, "2026-01-01", "2026-12-31", "drama")
        == 0
    )


# --- get_top_titles_by_duration ---


def test_get_top_titles_by_duration_orders_by_total_duration_descending(connection):
    database.save_journal_entry(
        connection,
        "test",
        "2026-01-01",
        [
            {"title": "A", "medium": "anime", "minutes": 90, "date": "2026-01-10"},
            {"title": "B", "medium": "novel", "minutes": 120, "date": "2026-01-15"},
        ],
    )

    assert database.get_top_titles_by_duration(
        connection, "2026-01-01", "2026-12-31", 5
    ) == [("B", 120), ("A", 90)]


def test_get_top_titles_by_duration_excludes_null_titles(connection):
    database.save_journal_entry(
        connection,
        "test",
        "2026-01-01",
        [{"title": None, "medium": "game", "minutes": 90, "date": "2026-01-20"}],
    )

    assert (
        database.get_top_titles_by_duration(connection, "2026-01-01", "2026-12-31", 5)
        == []
    )


def test_get_top_titles_by_duration_respects_the_limit(connection):
    database.save_journal_entry(
        connection,
        "test",
        "2026-01-01",
        [
            {"title": "A", "medium": "anime", "minutes": 90, "date": "2026-01-10"},
            {"title": "B", "medium": "novel", "minutes": 120, "date": "2026-01-15"},
        ],
    )

    assert (
        len(
            database.get_top_titles_by_duration(
                connection, "2026-01-01", "2026-12-31", 1
            )
        )
        == 1
    )


def test_get_top_titles_by_duration_returns_empty_list_with_no_data(connection):
    assert (
        database.get_top_titles_by_duration(connection, "2000-01-01", "2000-01-31", 5)
        == []
    )


# --- get_top_mediums_by_duration ---


def test_get_top_mediums_by_duration_orders_by_total_duration_descending(connection):
    database.save_journal_entry(
        connection,
        "test",
        "2026-01-01",
        [
            {"title": "A", "medium": "anime", "minutes": 60, "date": "2026-01-10"},
            {"title": "B", "medium": "novel", "minutes": 120, "date": "2026-01-15"},
        ],
    )

    assert database.get_top_mediums_by_duration(
        connection, "2026-01-01", "2026-12-31", 5
    ) == [("novel", 120), ("anime", 60)]


def test_get_top_mediums_by_duration_respects_the_limit(connection):
    database.save_journal_entry(
        connection,
        "test",
        "2026-01-01",
        [
            {"title": "A", "medium": "anime", "minutes": 60, "date": "2026-01-10"},
            {"title": "B", "medium": "novel", "minutes": 120, "date": "2026-01-15"},
        ],
    )

    assert (
        len(
            database.get_top_mediums_by_duration(
                connection, "2026-01-01", "2026-12-31", 1
            )
        )
        == 1
    )


def test_get_top_mediums_by_duration_returns_empty_list_with_no_data(connection):
    assert (
        database.get_top_mediums_by_duration(connection, "2000-01-01", "2000-01-31", 5)
        == []
    )


# --- get_busiest_month ---


def test_get_busiest_month_returns_the_month_with_the_most_minutes(connection):
    database.save_journal_entry(
        connection,
        "test",
        "2026-01-01",
        [
            {"title": "A", "medium": "anime", "minutes": 60, "date": "2026-11-01"},
            {"title": "B", "medium": "anime", "minutes": 90, "date": "2026-12-05"},
            {"title": "C", "medium": "novel", "minutes": 30, "date": "2026-12-10"},
        ],
    )

    assert database.get_busiest_month(connection, "2026-01-01", "2026-12-31") == (
        "2026-12",
        120,
    )


def test_get_busiest_month_respects_the_date_range(connection):
    database.save_journal_entry(
        connection,
        "test",
        "2026-01-01",
        [
            {"title": "A", "medium": "anime", "minutes": 60, "date": "2026-11-01"},
            {"title": "B", "medium": "anime", "minutes": 90, "date": "2026-12-05"},
        ],
    )

    assert database.get_busiest_month(connection, "2026-11-01", "2026-11-30") == (
        "2026-11",
        60,
    )


def test_get_busiest_month_returns_none_with_no_data(connection):
    assert database.get_busiest_month(connection, "2026-01-01", "2026-12-31") is None


# --- get_busiest_year ---


def test_get_busiest_year_returns_the_year_with_the_most_minutes(connection):
    database.save_journal_entry(
        connection,
        "test",
        "2025-06-01",
        [{"title": "A", "medium": "anime", "minutes": 30, "date": "2025-06-01"}],
    )
    database.save_journal_entry(
        connection,
        "test",
        "2026-01-01",
        [
            {"title": "B", "medium": "anime", "minutes": 20, "date": "2026-01-01"},
            {"title": "C", "medium": "novel", "minutes": 60, "date": "2026-02-01"},
        ],
    )

    assert database.get_busiest_year(connection, "2000-01-01", "2026-12-31") == (
        "2026",
        80,
    )


def test_get_busiest_year_respects_the_date_range(connection):
    database.save_journal_entry(
        connection,
        "test",
        "2025-06-01",
        [{"title": "A", "medium": "anime", "minutes": 100, "date": "2025-06-01"}],
    )
    database.save_journal_entry(
        connection,
        "test",
        "2026-01-01",
        [{"title": "B", "medium": "anime", "minutes": 20, "date": "2026-01-01"}],
    )

    assert database.get_busiest_year(connection, "2026-01-01", "2026-12-31") == (
        "2026",
        20,
    )


def test_get_busiest_year_returns_none_with_no_data(connection):
    assert database.get_busiest_year(connection, "2026-01-01", "2026-12-31") is None
