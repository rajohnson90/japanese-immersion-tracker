from unittest.mock import patch

from src.ask_llama import AskLlamaResult
from src.ask_llama_worker import AskLlamaWorker

# --- AskLlamaWorker.run ---
# run() is called directly (not via .start()) so these stay fast,
# deterministic unit tests instead of real threading.


def test_run_emits_answered_on_success(qtbot):
    worker = AskLlamaWorker("How much anime?")
    fake_result = AskLlamaResult(
        answer="You've logged 1.0 hours.",
        tool_name="hours_by_medium",
        arguments={"start": "2026-01-01", "end": "2026-12-31", "medium": "anime"},
    )
    with (
        patch("src.ask_llama_worker.ask_llama", return_value=fake_result) as fake_ask,
        qtbot.waitSignal(worker.answered, timeout=1000) as blocker,
    ):
        worker.run()

    fake_ask.assert_called_once_with("How much anime?", mode="tools")
    assert blocker.args == [fake_result]


def test_run_passes_the_chosen_mode_to_ask_llama(qtbot):
    worker = AskLlamaWorker("How much anime?", mode="sql")
    with patch("src.ask_llama_worker.ask_llama") as fake_ask:
        worker.run()

    fake_ask.assert_called_once_with("How much anime?", mode="sql")


def test_run_emits_failed_on_exception(qtbot):
    worker = AskLlamaWorker("How much anime?")
    with (
        patch(
            "src.ask_llama_worker.ask_llama",
            side_effect=ValueError("unknown tool"),
        ),
        qtbot.waitSignal(worker.failed, timeout=1000) as blocker,
    ):
        worker.run()

    assert blocker.args == ["unknown tool"]


def test_run_does_not_emit_answered_on_exception(qtbot):
    worker = AskLlamaWorker("How much anime?")
    received = []
    worker.answered.connect(received.append)

    with patch("src.ask_llama_worker.ask_llama", side_effect=ValueError("boom")):
        worker.run()

    assert received == []
