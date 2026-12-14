from unittest.mock import MagicMock, patch

import pytest

from src import ask_llama


@pytest.fixture(autouse=True)
def reset_module_cache():
    ask_llama._module = None
    yield
    ask_llama._module = None


def fake_module_returning(tool_call_json):
    return MagicMock(return_value=MagicMock(tool_call_json=tool_call_json))


# --- ask_llama ---


def test_sql_mode_uses_the_text_to_sql_path_and_not_the_tool_selector():
    from src.text_to_sql import SqlAnswer

    answer = SqlAnswer("2 rows:", "SELECT a, b FROM immersion_event", ["a", "b"], [(1, 2), (3, 4)])
    with (
        patch("src.ask_llama.text_to_sql.ask_sql", return_value=answer) as fake_sql,
        patch("src.ask_llama.AskLlamaToolSelector") as fake_selector,
    ):
        result = ask_llama.ask_llama("minutes by medium", mode="sql")

    fake_sql.assert_called_once_with("minutes by medium")
    fake_selector.assert_not_called()
    assert result.answer == "2 rows:"
    assert result.sql == "SELECT a, b FROM immersion_event"
    assert result.columns == ["a", "b"]
    assert result.rows == [(1, 2), (3, 4)]


def test_tools_mode_is_the_default_and_leaves_sql_fields_empty():
    fake_module = fake_module_returning(
        '{"tool": "hours_by_title", "arguments": '
        '{"start": "2026-01-01", "end": "2026-12-31", "title": "A"}}'
    )
    with (
        patch("src.ask_llama.ensure_ollama_lm_configured"),
        patch("src.ask_llama.AskLlamaToolSelector", return_value=fake_module),
        patch(
            "src.ask_llama.ask_llama_tools.TOOLS",
            {"hours_by_title": MagicMock(return_value=1.5)},
        ),
        patch("src.ask_llama.database.get_connection"),
        patch("src.ask_llama.text_to_sql.ask_sql") as fake_sql,
    ):
        result = ask_llama.ask_llama("q", today="2026-12-05")

    fake_sql.assert_not_called()
    assert result.sql is None and result.rows is None


def test_ask_llama_dispatches_to_hours_by_title():
    fake_module = fake_module_returning(
        '{"tool": "hours_by_title", "arguments": '
        '{"start": "2026-01-01", "end": "2026-12-31", "title": "A"}}'
    )
    with (
        patch("src.ask_llama.ensure_ollama_lm_configured"),
        patch("src.ask_llama.AskLlamaToolSelector", return_value=fake_module),
        patch(
            "src.ask_llama.ask_llama_tools.TOOLS",
            {"hours_by_title": MagicMock(return_value=1.5)},
        ) as fake_tools,
        patch("src.ask_llama.database.get_connection"),
    ):
        result = ask_llama.ask_llama("How many hours on A?", today="2026-12-05")

    fake_tools["hours_by_title"].assert_called_once()
    assert result.answer == 'You\'ve logged 1.5 hours on "A".'
    assert result.tool_name == "hours_by_title"
    assert result.arguments == {
        "start": "2026-01-01",
        "end": "2026-12-31",
        "title": "A",
    }


def test_ask_llama_dispatches_to_hours_by_medium():
    fake_module = fake_module_returning(
        '{"tool": "hours_by_medium", "arguments": '
        '{"start": "2026-01-01", "end": "2026-12-31", "medium": "anime"}}'
    )
    with (
        patch("src.ask_llama.ensure_ollama_lm_configured"),
        patch("src.ask_llama.AskLlamaToolSelector", return_value=fake_module),
        patch(
            "src.ask_llama.ask_llama_tools.TOOLS",
            {"hours_by_medium": MagicMock(return_value=2.5)},
        ),
        patch("src.ask_llama.database.get_connection"),
    ):
        result = ask_llama.ask_llama("How much anime?", today="2026-12-05")

    assert result.answer == "You've logged 2.5 hours of anime."
    assert result.tool_name == "hours_by_medium"


def test_ask_llama_dispatches_to_top_titles():
    fake_module = fake_module_returning(
        '{"tool": "top_titles", "arguments": '
        '{"start": "2026-01-01", "end": "2026-12-31", "n": 2}}'
    )
    with (
        patch("src.ask_llama.ensure_ollama_lm_configured"),
        patch("src.ask_llama.AskLlamaToolSelector", return_value=fake_module),
        patch(
            "src.ask_llama.ask_llama_tools.TOOLS",
            {"top_titles": MagicMock(return_value=[("A", 3.0), ("B", 1.0)])},
        ),
        patch("src.ask_llama.database.get_connection"),
    ):
        result = ask_llama.ask_llama("What are my top titles?", today="2026-12-05")

    assert result.answer == "1. A (3.0 hours)\n2. B (1.0 hours)"
    assert result.tool_name == "top_titles"


def test_ask_llama_top_titles_handles_no_results():
    fake_module = fake_module_returning(
        '{"tool": "top_titles", "arguments": '
        '{"start": "2026-01-01", "end": "2026-12-31", "n": 2}}'
    )
    with (
        patch("src.ask_llama.ensure_ollama_lm_configured"),
        patch("src.ask_llama.AskLlamaToolSelector", return_value=fake_module),
        patch(
            "src.ask_llama.ask_llama_tools.TOOLS",
            {"top_titles": MagicMock(return_value=[])},
        ),
        patch("src.ask_llama.database.get_connection"),
    ):
        result = ask_llama.ask_llama("What are my top titles?", today="2026-12-05")

    assert result.answer == "No titles found for that range."


def test_ask_llama_dispatches_to_top_mediums():
    fake_module = fake_module_returning(
        '{"tool": "top_mediums", "arguments": '
        '{"start": "2026-01-01", "end": "2026-12-31", "n": 2}}'
    )
    with (
        patch("src.ask_llama.ensure_ollama_lm_configured"),
        patch("src.ask_llama.AskLlamaToolSelector", return_value=fake_module),
        patch(
            "src.ask_llama.ask_llama_tools.TOOLS",
            {"top_mediums": MagicMock(return_value=[("novel", 3.0), ("anime", 1.0)])},
        ),
        patch("src.ask_llama.database.get_connection"),
    ):
        result = ask_llama.ask_llama("What are my top mediums?", today="2026-12-05")

    assert result.answer == "1. Novel (3.0 hours)\n2. Anime (1.0 hours)"
    assert result.tool_name == "top_mediums"


def test_ask_llama_top_mediums_handles_no_results():
    fake_module = fake_module_returning(
        '{"tool": "top_mediums", "arguments": '
        '{"start": "2026-01-01", "end": "2026-12-31", "n": 2}}'
    )
    with (
        patch("src.ask_llama.ensure_ollama_lm_configured"),
        patch("src.ask_llama.AskLlamaToolSelector", return_value=fake_module),
        patch(
            "src.ask_llama.ask_llama_tools.TOOLS",
            {"top_mediums": MagicMock(return_value=[])},
        ),
        patch("src.ask_llama.database.get_connection"),
    ):
        result = ask_llama.ask_llama("What are my top mediums?", today="2026-12-05")

    assert result.answer == "No mediums found for that range."


def test_ask_llama_dispatches_to_busiest_month():
    fake_module = fake_module_returning(
        '{"tool": "busiest_month", "arguments": '
        '{"start": "2026-01-01", "end": "2026-12-31"}}'
    )
    with (
        patch("src.ask_llama.ensure_ollama_lm_configured"),
        patch("src.ask_llama.AskLlamaToolSelector", return_value=fake_module),
        patch(
            "src.ask_llama.ask_llama_tools.TOOLS",
            {"busiest_month": MagicMock(return_value=("Sep 2026", 33.2))},
        ),
        patch("src.ask_llama.database.get_connection"),
    ):
        result = ask_llama.ask_llama("What was my busiest month?", today="2026-12-05")

    assert result.answer == "Your busiest period was Sep 2026, with 33.2 hours logged."
    assert result.tool_name == "busiest_month"


def test_ask_llama_busiest_month_handles_no_results():
    fake_module = fake_module_returning(
        '{"tool": "busiest_month", "arguments": '
        '{"start": "2026-01-01", "end": "2026-12-31"}}'
    )
    with (
        patch("src.ask_llama.ensure_ollama_lm_configured"),
        patch("src.ask_llama.AskLlamaToolSelector", return_value=fake_module),
        patch(
            "src.ask_llama.ask_llama_tools.TOOLS",
            {"busiest_month": MagicMock(return_value=None)},
        ),
        patch("src.ask_llama.database.get_connection"),
    ):
        result = ask_llama.ask_llama("What was my busiest month?", today="2026-12-05")

    assert result.answer == "No immersion logged in that month range."


def test_ask_llama_dispatches_to_busiest_year():
    fake_module = fake_module_returning(
        '{"tool": "busiest_year", "arguments": '
        '{"start": "2000-01-01", "end": "2026-12-31"}}'
    )
    with (
        patch("src.ask_llama.ensure_ollama_lm_configured"),
        patch("src.ask_llama.AskLlamaToolSelector", return_value=fake_module),
        patch(
            "src.ask_llama.ask_llama_tools.TOOLS",
            {"busiest_year": MagicMock(return_value=("2026", 120.0))},
        ),
        patch("src.ask_llama.database.get_connection"),
    ):
        result = ask_llama.ask_llama("What was my busiest year?", today="2026-12-05")

    assert result.answer == "Your busiest period was 2026, with 120.0 hours logged."
    assert result.tool_name == "busiest_year"


def test_ask_llama_busiest_year_handles_no_results():
    fake_module = fake_module_returning(
        '{"tool": "busiest_year", "arguments": '
        '{"start": "2000-01-01", "end": "2026-12-31"}}'
    )
    with (
        patch("src.ask_llama.ensure_ollama_lm_configured"),
        patch("src.ask_llama.AskLlamaToolSelector", return_value=fake_module),
        patch(
            "src.ask_llama.ask_llama_tools.TOOLS",
            {"busiest_year": MagicMock(return_value=None)},
        ),
        patch("src.ask_llama.database.get_connection"),
    ):
        result = ask_llama.ask_llama("What was my busiest year?", today="2026-12-05")

    assert result.answer == "No immersion logged in that year range."


def test_ask_llama_raises_on_unknown_tool():
    fake_module = fake_module_returning(
        '{"tool": "delete_everything", "arguments": {}}'
    )
    with (
        patch("src.ask_llama.ensure_ollama_lm_configured"),
        patch("src.ask_llama.AskLlamaToolSelector", return_value=fake_module),
        pytest.raises(ValueError, match="unknown tool"),
    ):
        ask_llama.ask_llama("do something bad", today="2026-12-05")


def test_ask_llama_raises_on_malformed_json():
    fake_module = fake_module_returning("not valid json")
    with (
        patch("src.ask_llama.ensure_ollama_lm_configured"),
        patch("src.ask_llama.AskLlamaToolSelector", return_value=fake_module),
        pytest.raises(ValueError),
    ):
        ask_llama.ask_llama("some question", today="2026-12-05")


def test_ask_llama_defaults_today_to_current_date():
    fake_module = fake_module_returning(
        '{"tool": "hours_by_medium", "arguments": '
        '{"start": "2026-01-01", "end": "2026-12-31", "medium": "anime"}}'
    )
    with (
        patch("src.ask_llama.ensure_ollama_lm_configured"),
        patch("src.ask_llama.AskLlamaToolSelector", return_value=fake_module),
        patch(
            "src.ask_llama.ask_llama_tools.TOOLS",
            {"hours_by_medium": MagicMock(return_value=1.0)},
        ),
        patch("src.ask_llama.database.get_connection"),
        patch("src.ask_llama.datetime") as fake_datetime,
    ):
        fake_today = fake_datetime.now.return_value.astimezone.return_value.date
        fake_today.return_value.isoformat.return_value = "2026-01-01"
        ask_llama.ask_llama("How much anime?")

    fake_module.assert_called_once_with(today="2026-01-01", question="How much anime?")


def test_ask_llama_only_configures_and_builds_the_module_once():
    fake_module = fake_module_returning(
        '{"tool": "hours_by_medium", "arguments": '
        '{"start": "2026-01-01", "end": "2026-12-31", "medium": "anime"}}'
    )
    with (
        patch("src.ask_llama.ensure_ollama_lm_configured") as fake_configure,
        patch(
            "src.ask_llama.AskLlamaToolSelector", return_value=fake_module
        ) as fake_module_cls,
        patch(
            "src.ask_llama.ask_llama_tools.TOOLS",
            {"hours_by_medium": MagicMock(return_value=1.0)},
        ),
        patch("src.ask_llama.database.get_connection"),
    ):
        ask_llama.ask_llama("first", today="2026-12-05")
        ask_llama.ask_llama("second", today="2026-12-05")

    fake_configure.assert_called_once()
    fake_module_cls.assert_called_once()
