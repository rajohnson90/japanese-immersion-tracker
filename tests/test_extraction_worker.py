from unittest.mock import patch

from src.extraction_worker import ExtractionWorker

# --- ExtractionWorker.run ---
# run() is called directly (not via .start()) so these stay fast,
# deterministic unit tests instead of real threading.


def test_run_emits_finished_with_entries_on_success(qtbot):
    worker = ExtractionWorker("some entry")
    with (
        patch(
            "src.extraction_worker.extract_journal_entries",
            return_value=[{"title": "A"}],
        ) as fake_extract,
        qtbot.waitSignal(worker.finished_with_entries, timeout=1000) as blocker,
    ):
        worker.run()

    fake_extract.assert_called_once_with("some entry")
    assert blocker.args == [[{"title": "A"}]]


def test_run_emits_failed_on_exception(qtbot):
    worker = ExtractionWorker("some entry")
    with (
        patch(
            "src.extraction_worker.extract_journal_entries",
            side_effect=RuntimeError("model unavailable"),
        ),
        qtbot.waitSignal(worker.failed, timeout=1000) as blocker,
    ):
        worker.run()

    assert blocker.args == ["model unavailable"]


def test_run_does_not_emit_finished_on_exception(qtbot):
    worker = ExtractionWorker("some entry")
    received = []
    worker.finished_with_entries.connect(received.append)

    with patch(
        "src.extraction_worker.extract_journal_entries",
        side_effect=RuntimeError("boom"),
    ):
        worker.run()

    assert received == []
