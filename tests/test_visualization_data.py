import sqlite3
from datetime import date

import pytest

from src import database, visualization_data


@pytest.fixture
def connection():
    conn = sqlite3.connect(":memory:")
    database.init_db(conn)
    yield conn
    conn.close()


# --- label formatters ---


def test_format_month_label():
    assert visualization_data.format_month_label("2026-01") == "Jan 2026"
    assert visualization_data.format_month_label("2026-12") == "Dec 2026"


def test_format_day_of_month_label():
    assert visualization_data.format_day_of_month_label("2026-12-05") == "5"
    assert visualization_data.format_day_of_month_label("2026-12-25") == "25"


def test_format_weekday_label():
    # 2026-12-07 is a Monday.
    assert visualization_data.format_weekday_label("2026-12-07") == "Mon"
    assert visualization_data.format_weekday_label("2026-12-13") == "Sun"


def test_format_day_label():
    assert visualization_data.format_day_label("2026-12-05") == "2026-12-05"


def test_format_year_label():
    assert visualization_data.format_year_label("2026") == "2026"


# --- week_range ---


def test_week_range_on_a_sunday_returns_that_day_as_the_start():
    start, end = visualization_data.week_range(date(2026, 11, 29))

    assert start == date(2026, 11, 29)
    assert end == date(2026, 12, 5)


def test_week_range_on_a_saturday_returns_that_day_as_the_end():
    start, end = visualization_data.week_range(date(2026, 12, 5))

    assert start == date(2026, 11, 29)
    assert end == date(2026, 12, 5)


def test_week_range_on_a_midweek_day_snaps_to_its_sunday():
    # 2026-12-02 is a Wednesday in the same Sun-Sat week as above.
    start, end = visualization_data.week_range(date(2026, 12, 2))

    assert start == date(2026, 11, 29)
    assert end == date(2026, 12, 5)


# --- load_month_to_month ---


def test_load_month_to_month_returns_all_months(connection):
    database.save_journal_entry(
        connection,
        "test",
        "2026-01-01",
        [{"title": "A", "medium": "anime", "minutes": 60, "date": "2026-01-01"}],
    )
    database.save_journal_entry(
        connection,
        "test",
        "2026-06-01",
        [{"title": "B", "medium": "novel", "minutes": 30, "date": "2026-06-01"}],
    )

    rows, formatter, periods = visualization_data.load_month_to_month(connection)

    assert rows == [("2026-01", "anime", 1.0), ("2026-06", "novel", 0.5)]
    assert periods == ["2026-01", "2026-06"]
    assert formatter is visualization_data.format_month_label


# --- load_year_breakdown ---


def test_load_year_breakdown_scopes_to_the_most_recent_year_by_default(connection):
    database.save_journal_entry(
        connection,
        "test",
        "2025-06-01",
        [{"title": "A", "medium": "anime", "minutes": 60, "date": "2025-06-01"}],
    )
    database.save_journal_entry(
        connection,
        "test",
        "2026-01-01",
        [{"title": "B", "medium": "novel", "minutes": 30, "date": "2026-01-01"}],
    )

    slices = visualization_data.load_year_breakdown(connection)

    assert slices == [("novel", 0.5)]


def test_load_year_breakdown_uses_the_given_year(connection):
    database.save_journal_entry(
        connection,
        "test",
        "2025-06-01",
        [{"title": "A", "medium": "anime", "minutes": 60, "date": "2025-06-01"}],
    )
    database.save_journal_entry(
        connection,
        "test",
        "2026-01-01",
        [{"title": "B", "medium": "novel", "minutes": 30, "date": "2026-01-01"}],
    )

    slices = visualization_data.load_year_breakdown(connection, "2025")

    assert slices == [("anime", 1.0)]


def test_load_year_breakdown_sums_a_medium_across_months_in_the_year(connection):
    database.save_journal_entry(
        connection,
        "test",
        "2026-01-01",
        [{"title": "A", "medium": "anime", "minutes": 60, "date": "2026-01-01"}],
    )
    database.save_journal_entry(
        connection,
        "test",
        "2026-02-01",
        [{"title": "B", "medium": "anime", "minutes": 30, "date": "2026-02-01"}],
    )

    slices = visualization_data.load_year_breakdown(connection)

    assert slices == [("anime", 1.5)]


def test_load_year_breakdown_with_no_data(connection):
    slices = visualization_data.load_year_breakdown(connection)

    assert slices == []


# --- load_month_breakdown ---


def test_load_month_breakdown_scopes_to_the_most_recent_month_by_default(connection):
    database.save_journal_entry(
        connection,
        "test",
        "2026-11-20",
        [{"title": "A", "medium": "anime", "minutes": 60, "date": "2026-11-20"}],
    )
    database.save_journal_entry(
        connection,
        "test",
        "2026-12-05",
        [{"title": "B", "medium": "novel", "minutes": 30, "date": "2026-12-05"}],
    )

    rows, formatter, periods = visualization_data.load_month_breakdown(connection)

    assert rows == [("2026-12-05", "novel", 0.5)]
    assert periods == ["2026-12-05"]
    assert formatter is visualization_data.format_day_of_month_label


def test_load_month_breakdown_uses_the_given_month(connection):
    database.save_journal_entry(
        connection,
        "test",
        "2026-11-20",
        [{"title": "A", "medium": "anime", "minutes": 60, "date": "2026-11-20"}],
    )
    database.save_journal_entry(
        connection,
        "test",
        "2026-12-05",
        [{"title": "B", "medium": "novel", "minutes": 30, "date": "2026-12-05"}],
    )

    rows, _formatter, periods = visualization_data.load_month_breakdown(
        connection, "2026-11"
    )

    assert rows == [("2026-11-20", "anime", 1.0)]
    assert periods == ["2026-11-20"]


def test_load_month_breakdown_with_no_data(connection):
    rows, _formatter, periods = visualization_data.load_month_breakdown(connection)

    assert rows == []
    assert periods == []


def test_load_month_breakdown_excludes_the_following_month(connection):
    # Regression check for the month-rollover math when the latest month
    # isn't December (i.e. next month doesn't also roll the year over).
    database.save_journal_entry(
        connection,
        "test",
        "2026-06-15",
        [{"title": "A", "medium": "anime", "minutes": 60, "date": "2026-06-15"}],
    )
    database.save_journal_entry(
        connection,
        "test",
        "2026-07-01",
        [{"title": "B", "medium": "novel", "minutes": 30, "date": "2026-07-01"}],
    )

    rows, _formatter, _periods = visualization_data.load_month_breakdown(connection)

    assert rows == [("2026-07-01", "novel", 0.5)]


# --- load_weekly_breakdown ---


def test_load_weekly_breakdown_scopes_to_the_most_recent_week(connection):
    # 2026-12-05 is a Saturday; its Sun-Sat week is 2026-11-29..2026-12-05.
    database.save_journal_entry(
        connection,
        "test",
        "2026-11-20",
        [{"title": "A", "medium": "anime", "minutes": 60, "date": "2026-11-20"}],
    )
    database.save_journal_entry(
        connection,
        "test",
        "2026-12-05",
        [{"title": "B", "medium": "novel", "minutes": 30, "date": "2026-12-05"}],
    )

    rows, formatter, periods = visualization_data.load_weekly_breakdown(connection)

    assert rows == [("2026-12-05", "novel", 0.5)]
    assert formatter is visualization_data.format_weekday_label
    assert periods == [
        "2026-11-29",
        "2026-11-30",
        "2026-12-01",
        "2026-12-02",
        "2026-12-03",
        "2026-12-04",
        "2026-12-05",
    ]


def test_load_weekly_breakdown_with_explicit_reference(connection):
    # 2026-12-05 is a Saturday; its Sun-Sat week is 2026-11-29..2026-12-05.
    # Pass that Saturday as the reference even though the latest entry is
    # in a later week, to confirm the reference overrides "most recent".
    database.save_journal_entry(
        connection,
        "test",
        "2026-12-05",
        [{"title": "A", "medium": "anime", "minutes": 30, "date": "2026-12-05"}],
    )
    database.save_journal_entry(
        connection,
        "test",
        "2026-12-20",
        [{"title": "B", "medium": "novel", "minutes": 30, "date": "2026-12-20"}],
    )

    rows, _formatter, periods = visualization_data.load_weekly_breakdown(
        connection, "2026-12-05"
    )

    assert rows == [("2026-12-05", "anime", 0.5)]
    assert periods[0] == "2026-11-29"
    assert periods[-1] == "2026-12-05"


def test_load_weekly_breakdown_includes_empty_days(connection):
    # Only one day in the week has data; all 7 should still appear.
    database.save_journal_entry(
        connection,
        "test",
        "2026-12-05",
        [{"title": "A", "medium": "anime", "minutes": 30, "date": "2026-12-05"}],
    )

    _rows, _formatter, periods = visualization_data.load_weekly_breakdown(connection)

    assert len(periods) == 7


def test_load_weekly_breakdown_with_no_data(connection):
    rows, _formatter, periods = visualization_data.load_weekly_breakdown(connection)

    assert rows == []
    assert periods == []


# --- load_daily_breakdown ---


def test_load_daily_breakdown_scopes_to_the_most_recent_day_by_default(connection):
    database.save_journal_entry(
        connection,
        "test",
        "2026-12-04",
        [{"title": "A", "medium": "anime", "minutes": 60, "date": "2026-12-04"}],
    )
    database.save_journal_entry(
        connection,
        "test",
        "2026-12-05",
        [{"title": "B", "medium": "novel", "minutes": 30, "date": "2026-12-05"}],
    )

    rows, formatter, periods = visualization_data.load_daily_breakdown(connection)

    assert rows == [("2026-12-05", "novel", 30)]
    assert periods == ["2026-12-05"]
    assert formatter is visualization_data.format_day_label


def test_load_daily_breakdown_uses_the_given_day(connection):
    database.save_journal_entry(
        connection,
        "test",
        "2026-12-04",
        [{"title": "A", "medium": "anime", "minutes": 60, "date": "2026-12-04"}],
    )
    database.save_journal_entry(
        connection,
        "test",
        "2026-12-05",
        [{"title": "B", "medium": "novel", "minutes": 30, "date": "2026-12-05"}],
    )

    rows, _formatter, periods = visualization_data.load_daily_breakdown(
        connection, "2026-12-04"
    )

    assert rows == [("2026-12-04", "anime", 60)]
    assert periods == ["2026-12-04"]


def test_load_daily_breakdown_shows_the_given_day_even_with_no_data(connection):
    rows, _formatter, periods = visualization_data.load_daily_breakdown(
        connection, "2026-12-04"
    )

    assert rows == []
    assert periods == ["2026-12-04"]


def test_load_daily_breakdown_with_no_data_and_no_day_given(connection):
    rows, _formatter, periods = visualization_data.load_daily_breakdown(connection)

    assert rows == []
    assert periods == []


# --- load_year_by_year ---


def test_load_year_by_year_returns_all_years(connection):
    database.save_journal_entry(
        connection,
        "test",
        "2025-06-01",
        [{"title": "A", "medium": "anime", "minutes": 60, "date": "2025-06-01"}],
    )
    database.save_journal_entry(
        connection,
        "test",
        "2026-01-01",
        [{"title": "B", "medium": "novel", "minutes": 30, "date": "2026-01-01"}],
    )

    rows, formatter, periods = visualization_data.load_year_by_year(connection)

    assert rows == [("2025", "anime", 1.0), ("2026", "novel", 0.5)]
    assert periods == ["2025", "2026"]
    assert formatter is visualization_data.format_year_label


# --- registries ---


def test_visualizations_and_titles_have_matching_keys():
    assert set(visualization_data.VISUALIZATIONS.keys()) == set(
        visualization_data.VISUALIZATION_TITLES.keys()
    )


def test_visualizations_are_in_the_adr_priority_order():
    assert list(visualization_data.VISUALIZATIONS.keys()) == [
        "Month-to-Month",
        "Year Breakdown",
        "Month Breakdown",
        "Weekly Breakdown",
        "Daily Breakdown",
        "Year-by-Year",
    ]


def test_visualizations_and_chart_kinds_have_matching_keys():
    assert set(visualization_data.VISUALIZATIONS.keys()) == set(
        visualization_data.CHART_KINDS.keys()
    )


def test_year_breakdown_is_the_only_pie_chart():
    pie_charts = [
        name for name, kind in visualization_data.CHART_KINDS.items() if kind == "pie"
    ]
    assert pie_charts == ["Year Breakdown"]


def test_period_selector_kinds_match_month_day_year_week_breakdowns():
    assert visualization_data.PERIOD_SELECTOR_KINDS == {
        "Month Breakdown": "month_and_year",
        "Daily Breakdown": "day",
        "Year Breakdown": "year",
        "Weekly Breakdown": "week",
    }


def test_visualizations_and_units_have_matching_keys():
    assert set(visualization_data.VISUALIZATIONS.keys()) == set(
        visualization_data.VISUALIZATION_UNITS.keys()
    )


def test_daily_breakdown_is_the_only_one_in_minutes():
    minutes_viz = [
        name
        for name, unit in visualization_data.VISUALIZATION_UNITS.items()
        if unit == "minutes"
    ]
    assert minutes_viz == ["Daily Breakdown"]
