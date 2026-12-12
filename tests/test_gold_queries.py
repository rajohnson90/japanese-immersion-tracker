"""The gold SQL must run on every seeded database and give usable answers."""

import sqlite3

import pytest

from eval import config, generator
from eval.gold_queries import GOLD, UNANSWERABLE
from eval.sql_safety import pin_now
from eval.validate_gold import validate


@pytest.fixture(scope="module")
def connections(tmp_path_factory):
    directory = tmp_path_factory.mktemp("gold")
    result = {}
    for seed in config.SEEDS:
        path = directory / f"seed_{seed}.db"
        generator.build_database(seed, path)
        result[seed] = sqlite3.connect(path)
    yield result
    for connection in result.values():
        connection.close()


def test_there_are_42_questions_numbered_in_order():
    assert [entry[0] for entry in GOLD] == list(range(1, 43))


def test_every_gold_query_passes_on_every_database(connections):
    assert validate(connections) == []


def test_gold_only_reads(connections):
    for _number, _question, sql, _ordered, _no_data in GOLD:
        if sql != UNANSWERABLE:
            assert sql.lstrip().upper().startswith("SELECT")


def test_answers_differ_between_databases(connections):
    """A query that answers identically on all seeds can be passed by chance."""
    same = []
    for number, _question, sql, _ordered, no_data in GOLD:
        if sql == UNANSWERABLE or no_data:
            continue
        results = {
            repr(connection.execute(pin_now(sql, config.PINNED_TODAY)).fetchall())
            for connection in connections.values()
        }
        if len(results) == 1:
            same.append(number)
    assert same == []


def test_no_data_question_returns_zero(connections):
    sql = next(sql for number, _q, sql, _o, _n in GOLD if number == 40)
    for connection in connections.values():
        assert connection.execute(pin_now(sql, config.PINNED_TODAY)).fetchall() == [(0,)]


def test_gold_uses_now_not_a_hardcoded_current_year():
    """Relative questions must be written against 'now' so training data
    teaches the model to be date-independent."""
    for number, _q, sql, _o, _n in GOLD:
        if sql == UNANSWERABLE or number in (24, 40):  # explicit years in the question
            continue
        assert "2026" not in sql, f"Q{number} hard-codes the year"
