import sqlite3

import pytest

from src import database
from src.ask_llama_tools import (
    TOOLS,
    busiest_month,
    busiest_year,
    hours_by_medium,
    hours_by_title,
    top_mediums,
    top_titles,
)


@pytest.fixture
def connection():
    conn = sqlite3.connect(":memory:")
    database.init_db(conn)
    database.save_journal_entry(
        conn,
        "test",
        "2026-01-01",
        [
            {"title": "A", "medium": "anime", "minutes": 60, "date": "2026-01-10"},
            {"title": "A", "medium": "anime", "minutes": 30, "date": "2026-02-01"},
            {"title": "B", "medium": "novel", "minutes": 120, "date": "2026-01-15"},
            {"title": None, "medium": "game", "minutes": 90, "date": "2026-01-20"},
        ],
    )
    yield conn
    conn.close()


# --- hours_by_title ---


def test_hours_by_title_sums_minutes_as_hours_within_range(connection):
    assert hours_by_title(connection, "2026-01-01", "2026-12-31", "A") == 1.5


def test_hours_by_title_respects_date_range(connection):
    assert hours_by_title(connection, "2026-01-01", "2026-01-31", "A") == 1.0


def test_hours_by_title_returns_zero_when_no_match(connection):
    assert hours_by_title(connection, "2026-01-01", "2026-12-31", "Nonexistent") == 0.0


# --- hours_by_medium ---


def test_hours_by_medium_sums_minutes_as_hours(connection):
    assert hours_by_medium(connection, "2026-01-01", "2026-12-31", "anime") == 1.5


def test_hours_by_medium_returns_zero_when_no_match(connection):
    assert hours_by_medium(connection, "2026-01-01", "2026-12-31", "drama") == 0.0


# --- top_titles ---


def test_top_titles_orders_by_total_hours_descending(connection):
    assert top_titles(connection, "2026-01-01", "2026-12-31", 5) == [
        ("B", 2.0),
        ("A", 1.5),
    ]


def test_top_titles_excludes_null_titles(connection):
    titles = [
        title for title, _hours in top_titles(connection, "2026-01-01", "2026-12-31", 5)
    ]
    assert None not in titles


def test_top_titles_respects_the_limit(connection):
    assert len(top_titles(connection, "2026-01-01", "2026-12-31", 1)) == 1


def test_top_titles_returns_empty_list_with_no_data(connection):
    assert top_titles(connection, "2000-01-01", "2000-01-31", 5) == []


# --- top_mediums ---


def test_top_mediums_orders_by_total_hours_descending(connection):
    # Within January: novel=120min (2.0h), game=90min (1.5h), anime=60min (1.0h).
    assert top_mediums(connection, "2026-01-01", "2026-01-31", 5) == [
        ("novel", 2.0),
        ("game", 1.5),
        ("anime", 1.0),
    ]


def test_top_mediums_respects_the_limit(connection):
    assert len(top_mediums(connection, "2026-01-01", "2026-12-31", 1)) == 1


def test_top_mediums_returns_empty_list_with_no_data(connection):
    assert top_mediums(connection, "2000-01-01", "2000-01-31", 5) == []


# --- busiest_month ---


def test_busiest_month_returns_the_label_and_hours(connection):
    # Jan 2026 has 60 + 120 + 90 = 270 minutes; Feb 2026 only has 30.
    assert busiest_month(connection, "2026-01-01", "2026-12-31") == ("Jan 2026", 4.5)


def test_busiest_month_respects_the_date_range(connection):
    assert busiest_month(connection, "2026-02-01", "2026-02-28") == ("Feb 2026", 0.5)


def test_busiest_month_returns_none_with_no_data(connection):
    assert busiest_month(connection, "2000-01-01", "2000-01-31") is None


# --- busiest_year ---


def test_busiest_year_returns_the_label_and_hours(connection):
    assert busiest_year(connection, "2026-01-01", "2026-12-31") == ("2026", 5.0)


def test_busiest_year_returns_none_with_no_data(connection):
    assert busiest_year(connection, "2000-01-01", "2000-12-31") is None


# --- TOOLS registry ---


def test_tools_registry_contains_all_six_tools():
    assert set(TOOLS.keys()) == {
        "hours_by_title",
        "hours_by_medium",
        "top_titles",
        "top_mediums",
        "busiest_month",
        "busiest_year",
    }
