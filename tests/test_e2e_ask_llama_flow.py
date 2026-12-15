"""E2E test for the Ask Llama tab per the Test Plan in
the homework 11 ADR: pytest-qt (Decision 14) drives the real running UI
with keyboard/mouse events against the real Ollama model.
"""

from unittest.mock import patch

import pytest
from PySide6.QtCore import Qt

from src import database
from src.ask_llama_view import AskLlamaView
from src.ask_llama_worker import AskLlamaWorker
from src.ollama_manager import is_ollama_running


@pytest.fixture
def isolated_db(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DB_PATH", tmp_path / "journal_test.db")
    connection = database.get_connection()
    database.init_db(connection)
    database.save_journal_entry(
        connection,
        "test",
        "2026-01-01",
        [
            {
                "title": "Tales of Vesperia",
                "medium": "game",
                "minutes": 120,
                "date": "2026-01-10",
            },
            {
                "title": "Tales of Vesperia",
                "medium": "game",
                "minutes": 60,
                "date": "2026-02-01",
            },
        ],
    )
    connection.close()


@pytest.mark.skipif(
    not is_ollama_running(), reason="Ollama must be running locally for this test"
)
def test_asking_about_a_known_title_returns_its_total_hours(qtbot, isolated_db):
    view = AskLlamaView()
    qtbot.addWidget(view)
    view.show()
    qtbot.waitExposed(view)

    view.question_input.setText("How many hours have I spent on Tales of Vesperia?")

    # Running the worker on a real background QThread would bind DSPy's
    # global settings to that thread, breaking every later test that
    # reconfigures DSPy from the main thread. Real multithreading is
    # already covered by test_ask_llama_worker.py's mocked unit tests.
    with patch.object(AskLlamaWorker, "start", AskLlamaWorker.run):
        qtbot.mouseClick(view.ask_button, Qt.LeftButton)

    assert view.answer_label.text() == (
        'You\'ve logged 3.0 hours on "Tales of Vesperia".'
    )
    assert view.diagnostic_label.text().startswith(
        "Llama called this tool with these values: hours_by_title("
    )
    assert "title=Tales of Vesperia" in view.diagnostic_label.text()
