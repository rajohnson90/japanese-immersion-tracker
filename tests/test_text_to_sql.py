import sqlite3
from datetime import date
from unittest.mock import MagicMock, patch

import httpx
import pytest

from src import database, text_to_sql
from src.text_to_sql import TextToSqlError, ask_sql

TODAY = date(2026, 12, 14)


@pytest.fixture
def db_path(tmp_path):
    path = tmp_path / "journal.db"
    connection = sqlite3.connect(path)
    database.init_db(connection)
    database.save_journal_entry(
        connection,
        "x",
        "2026-12-01",
        [
            {"title": "A", "medium": "anime", "minutes": 30, "date": "2026-12-01"},
            {"title": "B", "medium": "novel", "minutes": 90, "date": "2026-12-02",
             "time_of_day": "night"},
            {"title": "A", "medium": "anime", "minutes": 45, "date": "2026-12-03"},
        ],
    )
    connection.close()
    return path


def reply(text):
    return lambda prompt: text


# --- ask_sql ---


def test_single_value_answer_is_a_sentence_without_a_table(db_path):
    answer = ask_sql(
        "total minutes?",
        TODAY,
        generate=reply("SELECT SUM(duration) FROM immersion_event"),
        db_path=db_path,
    )

    assert answer.answer == "Result: 165 minutes"
    assert answer.rows == [(165,)]
    assert answer.sql == "SELECT SUM(duration) FROM immersion_event"


def test_multi_row_answer_returns_columns_and_rows(db_path):
    answer = ask_sql(
        "minutes by medium",
        TODAY,
        generate=reply(
            "SELECT medium, SUM(duration) FROM immersion_event "
            "GROUP BY medium ORDER BY SUM(duration) DESC"
        ),
        db_path=db_path,
    )

    assert answer.answer == "1. novel - 90 minutes\n2. anime - 75 minutes"
    assert answer.columns == ["medium", "SUM(duration)"]
    assert answer.rows == [("novel", 90), ("anime", 75)]


def test_markdown_fences_are_removed(db_path):
    answer = ask_sql(
        "q",
        TODAY,
        generate=reply("```sql\nSELECT COUNT(*) FROM immersion_event\n```"),
        db_path=db_path,
    )

    assert answer.rows == [(3,)]


def test_unanswerable_reply_runs_no_sql_and_explains(db_path):
    answer = ask_sql("what was my favorite book?", TODAY, generate=reply("UNANSWERABLE"),
                     db_path=db_path)

    assert answer.sql is None
    assert answer.rows == []
    assert "can't answer" in answer.answer


def test_no_rows_says_no_matching_entries(db_path):
    answer = ask_sql(
        "q",
        TODAY,
        generate=reply("SELECT title FROM immersion_event WHERE medium = 'game'"),
        db_path=db_path,
    )

    assert answer.answer == "No matching entries."


def test_a_null_aggregate_says_no_matching_entries(db_path):
    answer = ask_sql(
        "q",
        TODAY,
        generate=reply("SELECT SUM(duration) FROM immersion_event WHERE medium = 'game'"),
        db_path=db_path,
    )

    assert answer.answer == "No matching entries."


def test_float_results_are_rounded(db_path):
    answer = ask_sql(
        "q",
        TODAY,
        generate=reply("SELECT SUM(duration) / 60.0 FROM immersion_event"),
        db_path=db_path,
    )

    assert answer.rows == [(2.75,)]
    assert answer.answer == "Result: 2.75 hours"


def test_now_means_the_given_local_date(db_path):
    answer = ask_sql(
        "q",
        TODAY,
        generate=reply("SELECT date('now')"),
        db_path=db_path,
    )

    assert answer.rows == [("2026-12-14",)]


def test_a_write_statement_is_blocked_and_leaves_the_data_alone(db_path):
    with pytest.raises(TextToSqlError, match="blocked"):
        ask_sql("q", TODAY, generate=reply("DELETE FROM immersion_event"), db_path=db_path)

    connection = sqlite3.connect(db_path)
    assert connection.execute("SELECT COUNT(*) FROM immersion_event").fetchone() == (3,)
    connection.close()


def test_reading_another_table_is_blocked(db_path):
    with pytest.raises(TextToSqlError, match="blocked"):
        ask_sql("q", TODAY, generate=reply("SELECT journal_text FROM journal_entry"),
                db_path=db_path)


def test_broken_sql_raises_a_readable_error(db_path):
    with pytest.raises(TextToSqlError, match="did not run"):
        ask_sql("q", TODAY, generate=reply("SELECT COUNT(Sessions) FROM immersion_event"),
                db_path=db_path)


def test_the_prompt_sent_to_the_model_contains_the_question_and_local_date(db_path):
    seen = []

    def generate(prompt):
        seen.append(prompt)
        return "SELECT 1"

    ask_sql("how many days of anime?", TODAY, generate=generate, db_path=db_path)

    assert "how many days of anime?" in seen[0]
    assert "2026-12-14" in seen[0]
    assert "immersion_event" in seen[0]


# --- describe_rows (the written-out answer) ---

describe = text_to_sql.describe_rows


def test_describe_empty_and_null_results():
    assert describe(["title"], []) == "No matching entries."
    assert describe(["SUM(duration)"], [(None,)]) == "No matching entries."


def test_describe_a_single_value_with_and_without_a_known_unit():
    assert describe(["SUM(duration)"], [(165,)]) == "Result: 165 minutes"
    assert describe(["SUM(duration) / 60.0"], [(2.75,)]) == "Result: 2.75 hours"
    assert describe(["AVG(duration)"], [(41.5,)]) == "Result: 41.5 minutes"
    assert describe(["hours"], [(3,)]) == "Result: 3 hours"
    assert describe(["COUNT(DISTINCT timestamp)"], [(12,)]) == "Result: 12 days"
    assert describe(["COUNT(*)"], [(7,)]) == "Result: 7"
    assert describe(["COUNT(duration)"], [(7,)]) == "Result: 7"
    assert describe(["something"], [(5,)]) == "Result: 5"


def test_describe_one_row_with_several_columns():
    assert describe(["time_of_day", "SUM(duration)"], [("night", 90)]) == (
        "time_of_day: night, SUM(duration): 90 minutes"
    )


def test_describe_a_ranked_list_of_two_columns():
    rows = [("A", 120), ("B", 60), (None, 30)]
    assert describe(["title", "SUM(duration)"], rows) == (
        "1. A - 120 minutes\n2. B - 60 minutes\n3. (none) - 30 minutes"
    )


def test_describe_a_list_of_one_column():
    assert describe(["title"], [("A",), ("B",)]) == "1. A\n2. B"


def test_describe_rows_with_three_or_more_columns():
    assert describe(["title", "timestamp", "duration"], [("A", "2026-12-01", 30), ("B", "2026-12-02", 90)]) == (
        "1. title: A, timestamp: 2026-12-01, duration: 30 minutes\n"
        "2. title: B, timestamp: 2026-12-02, duration: 90 minutes"
    )


def test_describe_a_long_list_is_cut_and_says_how_many_more():
    rows = [(f"T{i}",) for i in range(40)]
    text = describe(["title"], rows)

    lines = text.split("\n")
    assert lines[0] == "1. T0"
    assert lines[24] == "25. T24"
    assert lines[25] == "... and 15 more"
    assert len(lines) == 26


def test_describe_notes_when_the_query_hit_the_row_limit():
    rows = [(f"T{i}",) for i in range(200)]
    assert describe(["title"], rows).endswith(
        "... and 175 more (the query was cut off at 200 rows)"
    )


# --- generate_sql (HTTP to Ollama) ---


def test_generate_sql_returns_the_message_content():
    response = MagicMock(status_code=200)
    response.json.return_value = {"message": {"content": "SELECT 1"}}
    with patch("src.text_to_sql.httpx.post", return_value=response) as fake_post:
        assert text_to_sql.generate_sql("prompt", model="m") == "SELECT 1"

    body = fake_post.call_args.kwargs["json"]
    assert body["model"] == "m"
    assert body["messages"] == [{"role": "user", "content": "prompt"}]
    assert body["options"]["temperature"] == 0


def test_generate_sql_explains_a_missing_model():
    with patch("src.text_to_sql.httpx.post", return_value=MagicMock(status_code=404)):
        with pytest.raises(TextToSqlError, match="no model named 'japanese-sql-400'"):
            text_to_sql.generate_sql("p")


def test_generate_sql_reports_an_unreachable_ollama():
    with patch("src.text_to_sql.httpx.post", side_effect=httpx.ConnectError("refused")):
        with pytest.raises(TextToSqlError, match="Could not reach Ollama"):
            text_to_sql.generate_sql("p")
