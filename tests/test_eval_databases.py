import sqlite3

import pytest

from eval import build_databases, checks, config, generator


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    out = tmp_path_factory.mktemp("eval_databases")
    build_databases.main(["--out", str(out)])
    return out


def _connect(directory, seed):
    return sqlite3.connect(directory / f"seed_{seed}.db")


def _rows(connection):
    return connection.execute(
        "SELECT title, timestamp, time_of_day, duration, medium "
        "FROM immersion_event ORDER BY id"
    ).fetchall()


def test_builds_one_database_per_seed(built):
    for seed in config.SEEDS:
        assert (built / f"seed_{seed}.db").exists()


def test_every_database_passes_all_checks(built):
    for seed in config.SEEDS:
        connection = _connect(built, seed)
        assert checks.check_database(connection) == []
        connection.close()


def test_seeds_produce_different_data(built):
    data = []
    for seed in config.SEEDS:
        connection = _connect(built, seed)
        data.append(_rows(connection))
        connection.close()
    assert data[0] != data[1] != data[2] != data[0]


def test_generation_is_deterministic(built, tmp_path):
    seed = config.SEEDS[0]
    again = tmp_path / "again.db"
    generator.build_database(seed, again)
    first = _connect(built, seed)
    second = sqlite3.connect(again)
    assert _rows(first) == _rows(second)
    first.close()
    second.close()


def test_schema_has_time_of_day_and_journal_entries(built):
    connection = _connect(built, config.SEEDS[0])
    columns = [row[1] for row in connection.execute("PRAGMA table_info(immersion_event)")]
    assert columns == [
        "id",
        "journal_entry_id",
        "title",
        "timestamp",
        "time_of_day",
        "duration",
        "medium",
    ]
    orphans = connection.execute(
        "SELECT COUNT(*) FROM immersion_event e "
        "LEFT JOIN journal_entry j ON j.id = e.journal_entry_id WHERE j.id IS NULL"
    ).fetchone()[0]
    assert orphans == 0
    connection.close()


def _add_event(connection, timestamp, medium="anime", title="x"):
    connection.execute(
        "INSERT INTO immersion_event "
        "(journal_entry_id, title, timestamp, time_of_day, duration, medium) "
        "VALUES (1, ?, ?, 'night', 30, ?)",
        (title, timestamp, medium),
    )


@pytest.fixture
def database(built):
    """A fresh in-memory copy of the first seed's database."""
    source = _connect(built, config.SEEDS[0])
    copy = sqlite3.connect(":memory:")
    source.backup(copy)
    source.close()
    yield copy
    copy.close()


def test_check_flags_event_after_today(database):
    _add_event(database, "2026-12-17")
    assert any("after the pinned today" in p for p in checks.check_database(database))


def test_check_flags_event_in_2023(database):
    _add_event(database, "2023-06-01")
    assert any("2023" in p for p in checks.check_database(database))


def test_check_flags_event_on_a_boundary_day(database):
    _add_event(database, "2026-12-07")
    assert any("boundary day 2026-12-07" in p for p in checks.check_database(database))


def test_check_flags_missing_anchor_event(database):
    database.execute("DELETE FROM immersion_event WHERE timestamp = '2026-07-31'")
    assert any("anchor day 2026-07-31" in p for p in checks.check_database(database))


def test_check_flags_a_tie_at_a_ranking_cutoff(database):
    # Make the 3rd and 4th media by minutes exactly equal.
    totals = database.execute(
        "SELECT medium, SUM(duration) FROM immersion_event "
        "GROUP BY medium ORDER BY 2 DESC"
    ).fetchall()
    third, fourth = totals[2], totals[3]
    database.execute(
        "UPDATE immersion_event SET duration = duration + 1 "
        "WHERE id = (SELECT id FROM immersion_event WHERE medium = ? LIMIT 1)",
        (fourth[0],),
    )
    gap = third[1] - fourth[1] - 1
    if gap > 0:
        database.execute(
            "UPDATE immersion_event SET duration = duration + ? "
            "WHERE id = (SELECT id FROM immersion_event WHERE medium = ? LIMIT 1)",
            (gap, fourth[0]),
        )
    problems = checks.check_database(database)
    assert any("top 3 media by minutes" in p and "tie" in p for p in problems)
