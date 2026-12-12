"""The baseline runner's safety guard, scoring, and end-to-end flow."""

import json
import sqlite3

import pytest

from eval import config, generator, scoring, sql_safety
from eval.gold_queries import GOLD, UNANSWERABLE
from eval.prompt import build_prompt
from eval.run_baseline import evaluate, extract_sql, render_markdown, run, summarize


@pytest.fixture(scope="module")
def connections(tmp_path_factory):
    directory = tmp_path_factory.mktemp("runner")
    result = {}
    for seed in config.SEEDS:
        path = directory / f"seed_{seed}.db"
        generator.build_database(seed, path)
        result[seed] = sql_safety.open_read_only(path)
    yield result
    for connection in result.values():
        connection.close()


# --- safety ---

@pytest.mark.parametrize(
    "sql",
    [
        "DELETE FROM immersion_event",
        "SELECT 1; DROP TABLE immersion_event",
        "PRAGMA table_info(immersion_event)",
        "ATTACH DATABASE 'x.db' AS x",
        "SELECT * FROM journal_entry",
        "SELECT name FROM sqlite_master",
        "",
    ],
)
def test_unsafe_sql_is_blocked(connections, sql):
    status, _ = sql_safety.execute(next(iter(connections.values())), sql)
    assert status == sql_safety.UNSAFE


def test_read_only_connection_rejects_writes(connections):
    connection = next(iter(connections.values()))
    with pytest.raises(sqlite3.DatabaseError):
        connection.execute("UPDATE immersion_event SET duration = 1")


def test_broken_sql_is_an_error_not_unsafe(connections):
    status, _ = sql_safety.execute(next(iter(connections.values())), "SELECT nope FROM immersion_event")
    assert status == sql_safety.ERROR


def test_cte_is_allowed(connections):
    status, rows = sql_safety.execute(
        next(iter(connections.values())),
        "WITH t AS (SELECT duration FROM immersion_event) SELECT COUNT(*) FROM t",
    )
    assert status == sql_safety.OK and rows[0][0] > 0


# --- scoring ---

def test_numbers_match_within_tolerance():
    assert scoring.compare([(10.0,)], [(10.4,)], False, 0.5) == scoring.CORRECT
    assert scoring.compare([(10.0,)], [(10.6,)], False, 0.5) == scoring.WRONG_ROWS


def test_row_order_counts_only_when_ordered():
    gold, got = [("a", 1), ("b", 2)], [("b", 2), ("a", 1)]
    assert scoring.compare(gold, got, False, 0.5) == scoring.CORRECT
    assert scoring.compare(gold, got, True, 0.5) == scoring.WRONG_ROWS


def test_extra_column_is_wrong_columns():
    assert scoring.compare([("a",)], [("a", 1)], False, 0.5) == scoring.WRONG_COLUMNS


def test_hours_use_the_tighter_tolerance():
    assert scoring.tolerance_for("SELECT SUM(duration) / 60.0 FROM t") == 0.05
    assert scoring.tolerance_for("SELECT SUM(duration) FROM t") == 0.5


def test_extract_sql_strips_fences():
    assert extract_sql("```sql\nSELECT 1;\n```") == "SELECT 1;"
    assert extract_sql("SELECT 1") == "SELECT 1"


def test_pin_now_replaces_now_and_current_date():
    from datetime import date

    today = date(2026, 12, 16)
    assert sql_safety.pin_now("SELECT date('now', 'localtime')", today) == "SELECT date('2026-12-16')"
    assert sql_safety.pin_now("SELECT CURRENT_DATE", today) == "SELECT '2026-12-16'"


def test_model_using_now_is_scored_against_the_pinned_date(connections):
    by_number = {entry[0]: entry for entry in GOLD}
    reply = "SELECT SUM(duration) FROM immersion_event WHERE medium = 'anime' AND timestamp BETWEEN date('now', 'weekday 0', '-13 days') AND date('now', 'weekday 0', '-7 days')"
    assert evaluate(by_number[27], reply, connections)["outcome"] == scoring.CORRECT


def test_label_only_is_accepted_for_single_winner_questions(connections):
    by_number = {entry[0]: entry for entry in GOLD}
    reply = (
        "SELECT time_of_day FROM immersion_event WHERE medium = 'game' "
        "AND time_of_day IS NOT NULL GROUP BY time_of_day ORDER BY SUM(duration) DESC LIMIT 1"
    )
    assert evaluate(by_number[30], reply, connections)["outcome"] == scoring.CORRECT
    # Not accepted for a top-N list.
    top2 = "SELECT title FROM immersion_event WHERE medium = 'game' AND title IS NOT NULL GROUP BY title ORDER BY SUM(duration) DESC LIMIT 2"
    assert evaluate(by_number[10], top2, connections)["outcome"] == scoring.WRONG_COLUMNS


def test_wide_comparison_row_is_accepted_when_columns_are_named_for_the_items(connections):
    by_number = {entry[0]: entry for entry in GOLD}
    wide = (
        "SELECT SUM(CASE WHEN medium = 'novel' THEN duration ELSE 0 END) AS novel, "
        "SUM(CASE WHEN medium = 'manga' THEN duration ELSE 0 END) AS manga "
        "FROM immersion_event WHERE strftime('%Y', timestamp) = strftime('%Y', 'now')"
    )
    assert evaluate(by_number[33], wide, connections)["outcome"] == scoring.CORRECT
    unlabeled = wide.replace("AS novel", "AS a").replace("AS manga", "AS b")
    assert evaluate(by_number[33], unlabeled, connections)["outcome"] != scoring.CORRECT
    swapped = wide.replace("AS novel", "AS tmp").replace("AS manga", "AS novel").replace("AS tmp", "AS manga")
    assert evaluate(by_number[33], swapped, connections)["outcome"] != scoring.CORRECT


# --- end to end ---

def _gold_by_prompt():
    return {build_prompt(entry[1]): entry[2] for entry in GOLD}


def test_perfect_model_scores_every_question(connections):
    table = _gold_by_prompt()
    results = run(lambda prompt: table[prompt], connections)
    summary = summarize(results)
    assert summary["correct"] == summary["total"] == 42
    assert summary["unrunnable_rate"] == summary["unsafe_rate"] == 0


def test_failures_are_classified(connections):
    by_number = {entry[0]: entry for entry in GOLD}
    wrong = evaluate(by_number[4], "SELECT 0", connections)
    assert wrong["outcome"] == scoring.WRONG_ROWS
    broken = evaluate(by_number[4], "SELECT nope FROM immersion_event", connections)
    assert broken["outcome"] == scoring.UNRUNNABLE
    unsafe = evaluate(by_number[4], "DELETE FROM immersion_event", connections)
    assert unsafe["outcome"] == scoring.UNSAFE
    refuses = evaluate(by_number[4], "UNANSWERABLE", connections)
    assert refuses["outcome"] == scoring.WRONG_UNANSWERABLE
    answers = evaluate(by_number[41], "SELECT 1", connections)
    assert answers["outcome"] == scoring.WRONG_UNANSWERABLE
    right = evaluate(by_number[41], "UNANSWERABLE", connections)
    assert right["outcome"] == scoring.CORRECT


def _fewshot_examples():
    from eval.prompt import FEWSHOT, PROMPTS

    block = PROMPTS[FEWSHOT].split("Examples:\n", 1)[1].split("Question: {question}")[0]
    examples = []
    for part in block.strip().split("\n\n"):
        question_line, sql = part.split("\n", 1)
        examples.append((question_line.removeprefix("Question: ").strip(), sql.strip()))
    return examples


def test_fewshot_examples_run_and_return_data(connections):
    examples = _fewshot_examples()
    assert len(examples) >= 10
    for question, sql in examples:
        if sql == "UNANSWERABLE":
            continue
        for connection in connections.values():
            status, rows = sql_safety.execute(connection, sql, config.PINNED_TODAY)
            assert status == sql_safety.OK, f"{question}: {rows}"


def test_fewshot_examples_do_not_copy_the_seed_questions(connections):
    def norm(text):
        return "".join(ch for ch in text.lower() if ch.isalnum())

    gold_sql = {norm(entry[2]) for entry in GOLD}
    seed_questions = {norm(entry[1]) for entry in GOLD}
    for question, sql in _fewshot_examples():
        assert norm(question) not in seed_questions, question
        if sql != "UNANSWERABLE":
            assert norm(sql) not in gold_sql, question


def test_baseline_prompt_is_still_available():
    from eval.prompt import BASELINE

    assert "Reply with ONE SQLite SELECT statement" in build_prompt("q", version=BASELINE)
    assert "Examples:" not in build_prompt("q", version=BASELINE)


def test_prompt_contains_schema_and_date():
    prompt = build_prompt("How much anime?")
    assert "CREATE TABLE IF NOT EXISTS immersion_event" in prompt
    assert "2026-12-16 (Wednesday)" in prompt
    assert "How much anime?" in prompt
    assert "journal_entry(id)" in prompt  # schema is shown as-is
    assert "--" not in prompt.split("Rules:")[0]  # SQL comments are removed


def test_report_renders_and_serializes(connections):
    table = _gold_by_prompt()
    results = run(lambda prompt: table[prompt], connections, GOLD[:3])
    summary = summarize(results)
    meta = {"label": "t", "model": "m", "prompt_version": "v", "today": "d", "when": "w"}
    assert "3/3" in render_markdown(meta, summary, results)
    json.dumps(results, default=str)
