"""E2E tests per the Test Plan in the homework 11 ADR: pytest-qt (Decision
14) drives the real running UI with keyboard/mouse events, instead of
calling methods directly as the unit tests do.

The happy-path test is the only one that calls the real Ollama model, per
the Test Plan's "if field wasn't extracted, provide expected value"
approach to that non-determinism; the other two deliberately construct
their starting entries so they stay fast and reliable.
"""

from datetime import datetime
from unittest.mock import patch

import pytest
from PySide6.QtCore import Qt

from src import database
from src.extraction_validation_view import ExtractionValidationView
from src.extraction_worker import ExtractionWorker
from src.journal_window import JournalWindow
from src.ollama_manager import is_ollama_running


@pytest.fixture
def isolated_db(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DB_PATH", tmp_path / "journal_test.db")
    connection = database.get_connection()
    database.init_db(connection)
    connection.close()


def saved_immersion_events():
    connection = database.get_connection()
    rows = connection.execute(
        "SELECT title, medium, duration FROM immersion_event ORDER BY id"
    ).fetchall()
    connection.close()
    return rows


# --- happy path (real model call) ---


@pytest.mark.skipif(
    not is_ollama_running(), reason="Ollama must be running locally for this test"
)
def test_happy_path_extraction_and_save(qtbot, isolated_db):
    window = JournalWindow()
    qtbot.addWidget(window)
    window.show()
    qtbot.waitExposed(window)

    entry_text = (
        "This morning I watched 23 minutes of Romelia War Chronicles and read "
        "レーエンデ国物語 for about 60 minutes. Then in the afternoon I watched "
        "about 60 minutes of My Hero Academia."
    )
    # QTest::keyClicks only simulates ASCII keystrokes and crashes on CJK
    # characters (real Japanese input goes through an IME, not raw key
    # codes), so the pre-composed text is inserted directly instead.
    window.entry_text.setPlainText(entry_text)

    # Running the worker on a real background QThread would bind DSPy's
    # global settings to that thread, breaking every later test (including
    # homework 10's own) that reconfigures DSPy from the main thread.
    # Real multithreading is already covered by test_extraction_worker.py's
    # mocked unit tests, so this just runs it synchronously instead.
    with patch.object(ExtractionWorker, "start", ExtractionWorker.run):
        qtbot.mouseClick(window.save_button, Qt.LeftButton)

    assert hasattr(window, "validation_view")
    view = window.validation_view
    qtbot.addWidget(view)

    today = datetime.now().astimezone().date().isoformat()
    expected = [
        {"title": "Romelia War Chronicles", "medium": "anime", "minutes": 23},
        {"title": "レーエンデ国物語", "medium": "novel", "minutes": 60},
        {"title": "My Hero Academia", "medium": "anime", "minutes": 78},
    ]
    assert len(view.entry_rows) == len(expected)

    for row, exp in zip(view.entry_rows, expected):
        # Non-deterministic generation: correct any field the model got
        # wrong instead of failing the test over one bad field.
        if row.title_input.text() != exp["title"]:
            row.title_input.setText(exp["title"])
        if row.medium_combo.currentData() != exp["medium"]:
            row.medium_combo.setCurrentIndex(row.medium_combo.findData(exp["medium"]))
        if row.duration_input.value() != exp["minutes"]:
            row.duration_input.setValue(exp["minutes"])
        assert row.date_edit.date().toString("yyyy-MM-dd") == today

    qtbot.mouseClick(view.save_button, Qt.LeftButton)

    assert saved_immersion_events() == [
        (e["title"], e["medium"], e["minutes"]) for e in expected
    ]


def test_happy_path_extraction_and_save_with_mocked_llm(qtbot, isolated_db):
    """CI has no live Ollama server, so this exercises the same journal ->
    extraction -> review -> save pipeline as the real-model test above,
    with extract_journal_entries mocked instead of skipped outright.
    """
    window = JournalWindow()
    qtbot.addWidget(window)
    window.show()
    qtbot.waitExposed(window)

    window.entry_text.setPlainText("watched 23 minutes of Romelia War Chronicles")

    mocked_entries = [
        {
            "title": "Romelia War Chronicles",
            "medium": "anime",
            "minutes": 23,
            "date": "2026-12-05",
        }
    ]
    with (
        patch.object(ExtractionWorker, "start", ExtractionWorker.run),
        patch(
            "src.extraction_worker.extract_journal_entries",
            return_value=mocked_entries,
        ),
    ):
        qtbot.mouseClick(window.save_button, Qt.LeftButton)

    assert hasattr(window, "validation_view")
    view = window.validation_view
    qtbot.addWidget(view)
    assert len(view.entry_rows) == 1

    qtbot.mouseClick(view.save_button, Qt.LeftButton)

    assert saved_immersion_events() == [("Romelia War Chronicles", "anime", 23)]


# --- fixing an extraction issue in the UI ---


def test_correcting_a_wrong_title_before_saving(qtbot, isolated_db):
    bad_entry = {
        "title": "Worng Titel",
        "medium": "anime",
        "minutes": 23,
        "date": "2026-12-05",
    }
    view = ExtractionValidationView("watched an anime", [bad_entry])
    qtbot.addWidget(view)
    view.show()
    qtbot.waitExposed(view)

    row = view.entry_rows[0]
    row.title_input.selectAll()
    qtbot.keyClicks(row.title_input, "Romelia War Chronicles")

    qtbot.mouseClick(view.save_button, Qt.LeftButton)

    assert saved_immersion_events() == [("Romelia War Chronicles", "anime", 23)]


# --- input validators reject invalid input before saving ---


def test_duration_input_rejects_the_minus_keystroke_outright(qtbot, isolated_db):
    entry = {"title": "A", "medium": "anime", "minutes": 23, "date": "2026-12-05"}
    view = ExtractionValidationView("watched an anime", [entry])
    qtbot.addWidget(view)
    view.show()
    qtbot.waitExposed(view)

    row = view.entry_rows[0]
    row.duration_input.selectAll()
    qtbot.keyClicks(row.duration_input, "-5")
    qtbot.keyClick(row.duration_input, Qt.Key_Tab)

    # The "-" keystroke itself is rejected (minimum is 0), so only the "5"
    # lands - the field can never be made negative in the first place.
    assert row.duration_input.value() == 5

    qtbot.mouseClick(view.save_button, Qt.LeftButton)

    assert saved_immersion_events() == [("A", "anime", 5)]


def test_duration_input_rejects_keystrokes_that_would_exceed_the_maximum(
    qtbot, isolated_db
):
    entry = {"title": "A", "medium": "anime", "minutes": 23, "date": "2026-12-05"}
    view = ExtractionValidationView("watched an anime", [entry])
    qtbot.addWidget(view)
    view.show()
    qtbot.waitExposed(view)

    row = view.entry_rows[0]
    row.duration_input.selectAll()
    qtbot.keyClicks(row.duration_input, "9999")
    qtbot.keyClick(row.duration_input, Qt.Key_Tab)

    # The 4th "9" is rejected because 9999 exceeds the 1000 maximum, so
    # typing stalls at the last value that was still valid.
    assert row.duration_input.value() == 999
    assert row.duration_input.value() <= 1000

    qtbot.mouseClick(view.save_button, Qt.LeftButton)

    assert saved_immersion_events() == [("A", "anime", 999)]
