from unittest.mock import MagicMock, patch

import pytest

from src import extraction


@pytest.fixture(autouse=True)
def reset_module_cache():
    extraction._module = None
    yield
    extraction._module = None


# --- extract_journal_entries ---


def test_extract_journal_entries_parses_valid_json_from_the_module():
    fake_module_instance = MagicMock(
        return_value=MagicMock(entries_json='[{"title": "A"}]')
    )
    with (
        patch("src.extraction.ensure_ollama_lm_configured"),
        patch("src.extraction.JournalExtractor", return_value=fake_module_instance),
    ):
        result = extraction.extract_journal_entries("some entry", today="2026-12-05")

    fake_module_instance.load.assert_called_once_with(
        str(extraction.OPTIMIZED_PROGRAM_PATH)
    )
    fake_module_instance.assert_called_once_with(today="2026-12-05", entry="some entry")
    assert result == [{"title": "A", "time_of_day": None}]


def run_extraction(entries_json, entry_text):
    fake_module_instance = MagicMock(
        return_value=MagicMock(entries_json=entries_json)
    )
    with (
        patch("src.extraction.ensure_ollama_lm_configured"),
        patch("src.extraction.JournalExtractor", return_value=fake_module_instance),
    ):
        return extraction.extract_journal_entries(entry_text, today="2026-12-05")


def test_extract_journal_entries_keeps_valid_time_of_day_and_drops_invented_ones():
    result = run_extraction(
        '[{"title": "A", "time_of_day": "Night"},'
        ' {"title": "B", "time_of_day": "evening"},'
        ' {"title": "C", "time_of_day": null},'
        ' {"title": "D"},'
        ' {"title": "E", "time_of_day": "teatime"}]',
        "Watched some things last night.",
    )

    # "evening" is a synonym for night; "teatime" is unknown and dropped.
    assert [entry["time_of_day"] for entry in result] == [
        "night",
        "night",
        None,
        None,
        None,
    ]


def test_extract_journal_entries_drops_a_time_of_day_the_entry_never_mentions():
    result = run_extraction(
        '[{"title": "A", "time_of_day": "morning"}, {"title": "B", "time_of_day": "night"}]',
        "Watched A for 30 minutes and B for 20 minutes.",
    )

    assert [entry["time_of_day"] for entry in result] == [None, None]


def test_extract_journal_entries_keeps_a_time_of_day_given_as_a_clock_time():
    result = run_extraction(
        '[{"title": "A", "time_of_day": "morning"}]', "Read A for 30 minutes at 7am."
    )

    assert result[0]["time_of_day"] == "morning"


def test_extract_journal_entries_returns_empty_list_on_invalid_json():
    fake_module_instance = MagicMock(
        return_value=MagicMock(entries_json="not valid json")
    )
    with (
        patch("src.extraction.ensure_ollama_lm_configured"),
        patch("src.extraction.JournalExtractor", return_value=fake_module_instance),
    ):
        result = extraction.extract_journal_entries("some entry", today="2026-12-05")

    assert result == []


def test_extract_journal_entries_defaults_today_to_current_date():
    fake_module_instance = MagicMock(return_value=MagicMock(entries_json="[]"))
    with (
        patch("src.extraction.ensure_ollama_lm_configured"),
        patch("src.extraction.JournalExtractor", return_value=fake_module_instance),
        patch("src.extraction.datetime") as fake_datetime,
    ):
        fake_today = fake_datetime.now.return_value.astimezone.return_value.date
        fake_today.return_value.isoformat.return_value = "2026-01-01"
        extraction.extract_journal_entries("some entry")

    fake_module_instance.assert_called_once_with(today="2026-01-01", entry="some entry")


def test_extract_journal_entries_only_configures_and_loads_the_module_once():
    fake_module_instance = MagicMock(return_value=MagicMock(entries_json="[]"))
    with (
        patch("src.extraction.ensure_ollama_lm_configured") as fake_configure,
        patch(
            "src.extraction.JournalExtractor", return_value=fake_module_instance
        ) as fake_module_cls,
    ):
        extraction.extract_journal_entries("first", today="2026-12-05")
        extraction.extract_journal_entries("second", today="2026-12-05")

    fake_configure.assert_called_once()
    fake_module_cls.assert_called_once()
    fake_module_instance.load.assert_called_once()
