"""Runs the Ask Llama tool-selection + query flow on a background
QThread so the Ollama call doesn't freeze the UI (Decision 12 in
the homework 11 ADR).
"""

from PySide6.QtCore import QThread, Signal

from src import ask_settings
from src.ask_llama import ask_llama


class AskLlamaWorker(QThread):
    answered = Signal(object)  # AskLlamaResult
    failed = Signal(str)

    def __init__(self, question: str, parent=None, mode: str = ask_settings.MODE_TOOLS):
        super().__init__(parent)
        self.question = question
        self.mode = mode

    def run(self):
        try:
            result = ask_llama(self.question, mode=self.mode)
        except Exception as error:  # noqa: BLE001 - must not let an
            # unexpected exception type kill the thread silently; the UI
            # is waiting on one of these two signals either way.
            self.failed.emit(str(error))
            return
        self.answered.emit(result)
