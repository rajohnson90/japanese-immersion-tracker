"""Constants shared by the database generator and its checks.

Every date-dependent rule in docs/adr/0002-text-to-sql-evaluation.md is
evaluated against one pinned "today", so gold SQL gives the same answer on
every run.
"""

from datetime import date
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SCHEMA_PATH = REPO_ROOT / "docs" / "schema.sql"
DATABASE_DIR = Path(__file__).resolve().parent / "databases"

# A Wednesday, mid-month, so "last week" (Mon Dec 7 - Sun Dec 13) and
# "this month" (Dec 1 - Dec 16) both have room for data.
PINNED_TODAY = date(2026, 12, 16)

# One database per seed. Each differs in the actual data (titles, dates,
# durations, medium mix); the schema is identical.
SEEDS = (101, 202, 303)

# Databases used only to verify generated training and validation questions.
# The test sets are verified on SEEDS, so the test databases are never touched
# while building training data.
TRAIN_SEEDS = (404, 505, 606)
DATASET_DIR = Path(__file__).resolve().parent / "datasets"

# Events are generated from here up to the day before PINNED_TODAY. Nothing
# is generated for 2023 (no-data question) or after today.
DATA_START = date(2025, 1, 1)

MEDIUMS = ("novel", "manga", "anime", "drama", "film", "game", "other")
READING = ("novel", "manga")
TIME_OF_DAY = ("morning", "afternoon", "night")

# Days with no events at all. These sit on or next to the boundaries of the
# relative-date windows, so an off-by-one in a model's query cannot change
# the answer (ADR 0002, "Harness requirements").
CLEAR_DAYS = frozenset(
    {
        date(2026, 12, 16),  # today (so "through today" vs "before today" agree)
        date(2026, 12, 14),  # last week ends Sun Dec 13
        date(2026, 12, 13),
        date(2026, 12, 7),  # last week starts Mon Dec 7
        date(2026, 12, 6),
        date(2026, 12, 1),  # this month starts Dec 1
        date(2026, 11, 30),  # last month ends Nov 30
        date(2026, 11, 16),  # past 30 days starts Nov 16
        date(2026, 11, 15),
        date(2026, 11, 1),  # last month / "since start of last month" starts Nov 1
        date(2026, 10, 31),
        date(2026, 9, 16),  # last 3 months starts Sep 16
        date(2026, 9, 15),
    }
)

# (date, allowed mediums or None for any). At least one qualifying event must
# exist on each of these dates, so inclusive range ends are actually tested.
ANCHORS = (
    (date(2025, 2, 5), READING),  # "Feb 5, 2025 to Feb 24, 2025"
    (date(2025, 2, 24), READING),
    (date(2026, 1, 1), READING),  # "first three months this year"
    (date(2026, 2, 4), READING),  # "Feb 4 to Mar 5"
    (date(2026, 3, 5), READING),
    (date(2026, 3, 31), READING),
    (date(2026, 6, 1), ("game",)),  # "Jun to sept" (games)
    (date(2026, 7, 21), None),  # "family vacation from July 21 to July 31"
    (date(2026, 7, 31), None),
    (date(2026, 8, 12), None),  # "since August 12th"
    (date(2026, 9, 30), ("game",)),  # end month is included
)

MAX_ATTEMPTS = 500
