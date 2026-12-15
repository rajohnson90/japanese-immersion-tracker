"""Runs journal extraction on a background QThread so the Ollama call
doesn't freeze the UI (Decision 12 in the homework 11 ADR).
"""

from PySide6.QtCore import QThread, Signal

from src.extraction import extract_journal_entries


class ExtractionWorker(QThread):
    finished_with_entries = Signal(list)
    failed = Signal(str)

    def __init__(self, journal_text: str, parent=None):
        super().__init__(parent)
        self.journal_text = journal_text

    def run(self):
        try:
            entries = extract_journal_entries(self.journal_text)
        except Exception as error:  # noqa: BLE001 - must not let an
            # unexpected exception type kill the thread silently; the UI
            # is waiting on one of these two signals either way.
            self.failed.emit(str(error))
            return
        self.finished_with_entries.emit(entries)
