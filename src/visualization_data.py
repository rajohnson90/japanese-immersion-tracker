"""Pulls and shapes the data behind each visualization type in the
Statistics tab's dropdown (Decision 7 in the homework 11 ADR). Kept free
of PySide6 so the period-selection and label-formatting logic is
testable without a chart.

Month/Day/Year/Week breakdowns take an optional reference period
(selected via the UI's month/day/year/week selector) and default to
the most recent period with data when none is given. Weekly always
shows the full Sun-Sat week, including empty days.

Everything except Daily Breakdown reports in hours rather than
database.py's raw minutes, since totals over a week or longer are
easier to read as hours; Daily stays in minutes since a single day's
total is rarely even one full hour.
"""

from datetime import date, timedelta

from src import database

MONTH_ABBREVIATIONS = [
    "Jan",
    "Feb",
    "Mar",
    "Apr",
    "May",
    "Jun",
    "Jul",
    "Aug",
    "Sep",
    "Oct",
    "Nov",
    "Dec",
]
WEEKDAY_ABBREVIATIONS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


def format_month_label(month: str) -> str:
    """month is a "YYYY-MM" string, e.g. from strftime('%Y-%m', ...)."""
    year, month_number = month.split("-")
    return f"{MONTH_ABBREVIATIONS[int(month_number) - 1]} {year}"


def format_day_of_month_label(day: str) -> str:
    """day is a "YYYY-MM-DD" string; shown as just the day-of-month number."""
    return str(int(day[-2:]))


def format_weekday_label(day: str) -> str:
    """day is a "YYYY-MM-DD" string; shown as an abbreviated weekday."""
    return WEEKDAY_ABBREVIATIONS[date.fromisoformat(day).weekday()]


def format_day_label(day: str) -> str:
    return day


def format_year_label(year: str) -> str:
    return year


def _month_range(reference: date) -> tuple[date, date]:
    start = reference.replace(day=1)
    if start.month == 12:
        next_month_start = date(start.year + 1, 1, 1)
    else:
        next_month_start = date(start.year, start.month + 1, 1)
    end = next_month_start - timedelta(days=1)
    return start, end


def week_range(reference: date) -> tuple[date, date]:
    """Sunday-to-Saturday week containing reference. date.weekday() is
    0=Monday..6=Sunday, so (weekday + 1) % 7 is the number of days back
    to that week's Sunday.
    """
    start = reference - timedelta(days=(reference.weekday() + 1) % 7)
    end = start + timedelta(days=6)
    return start, end


def _minutes_to_hours(rows: list[tuple[str, str, int]]) -> list[tuple[str, str, float]]:
    return [(period, medium, minutes / 60.0) for period, medium, minutes in rows]


def load_month_to_month(connection):
    rows = _minutes_to_hours(database.get_minutes_by_month_and_medium(connection))
    periods = sorted({row[0] for row in rows})
    return rows, format_month_label, periods


def load_year_breakdown(connection, year: str | None = None) -> list[tuple[str, float]]:
    """Pie chart: each medium's share of the given year's (or, if none is
    given, the most recent year's) total hours.
    """
    if year is None:
        latest = database.get_latest_entry_date(connection)
        if latest is None:
            return []
        year = latest[:4]
    rows = database.get_minutes_by_month_and_medium(connection)
    totals = {}
    for month, medium, minutes in rows:
        if month.startswith(year):
            totals[medium] = totals.get(medium, 0) + minutes
    return sorted((medium, total / 60.0) for medium, total in totals.items())


def load_month_breakdown(connection, month: str | None = None):
    if month is None:
        latest = database.get_latest_entry_date(connection)
        if latest is None:
            return [], format_day_of_month_label, []
        month = latest[:7]
    start, end = _month_range(date.fromisoformat(f"{month}-01"))
    rows = _minutes_to_hours(
        database.get_minutes_by_day_and_medium(
            connection, start.isoformat(), end.isoformat()
        )
    )
    periods = sorted({row[0] for row in rows})
    return rows, format_day_of_month_label, periods


def load_weekly_breakdown(connection, reference: str | None = None):
    """Always shows all 7 days of the Sun-Sat week containing reference
    (or, if none is given, the most recent week with data), including
    the days with nothing logged.
    """
    if reference is None:
        reference = database.get_latest_entry_date(connection)
        if reference is None:
            return [], format_weekday_label, []
    start, end = week_range(date.fromisoformat(reference))
    rows = _minutes_to_hours(
        database.get_minutes_by_day_and_medium(
            connection, start.isoformat(), end.isoformat()
        )
    )
    periods = [(start + timedelta(days=offset)).isoformat() for offset in range(7)]
    return rows, format_weekday_label, periods


def load_daily_breakdown(connection, day: str | None = None):
    if day is None:
        day = database.get_latest_entry_date(connection)
        if day is None:
            return [], format_day_label, []
    rows = database.get_minutes_by_day_and_medium(connection, day, day)
    return rows, format_day_label, [day]


def load_year_by_year(connection):
    rows = _minutes_to_hours(database.get_minutes_by_year_and_medium(connection))
    periods = sorted({row[0] for row in rows})
    return rows, format_year_label, periods


VISUALIZATIONS = {
    "Month-to-Month": load_month_to_month,
    "Year Breakdown": load_year_breakdown,
    "Month Breakdown": load_month_breakdown,
    "Weekly Breakdown": load_weekly_breakdown,
    "Daily Breakdown": load_daily_breakdown,
    "Year-by-Year": load_year_by_year,
}

# "bar" loaders return (rows, label_formatter, periods); "pie" loaders
# return a flat list of (medium, minutes) slices.
CHART_KINDS = {
    "Month-to-Month": "bar",
    "Year Breakdown": "pie",
    "Month Breakdown": "bar",
    "Weekly Breakdown": "bar",
    "Daily Breakdown": "bar",
    "Year-by-Year": "bar",
}

# Which visualizations get a period-selector widget, and what kind.
# "month_and_year" is two separate dropdowns (a fixed Jan-Dec list plus
# the years with data) rather than one combined "Jan 2026"-style list,
# so the month dropdown doesn't grow with every month that passes.
PERIOD_SELECTOR_KINDS = {
    "Month Breakdown": "month_and_year",
    "Daily Breakdown": "day",
    "Year Breakdown": "year",
    "Weekly Breakdown": "week",
}

# "hours" for anything a week or longer; "minutes" for Daily Breakdown,
# where a single day's total is rarely even one full hour.
VISUALIZATION_UNITS = {
    "Month-to-Month": "hours",
    "Year Breakdown": "hours",
    "Month Breakdown": "hours",
    "Weekly Breakdown": "hours",
    "Daily Breakdown": "minutes",
    "Year-by-Year": "hours",
}

VISUALIZATION_TITLES = {
    "Month-to-Month": "Hours Immersed by Month and Medium",
    "Year Breakdown": "Hours Immersed by Medium",
    "Month Breakdown": "Hours Immersed by Day and Medium",
    "Weekly Breakdown": "Hours Immersed by Day (Sun-Sat)",
    "Daily Breakdown": "Minutes Immersed by Medium",
    "Year-by-Year": "Hours Immersed by Year and Medium",
}
