"""Journal entry tab, the desktop UI's front page (Decisions 1, 2, and 4
in the homework 11 ADR). Embedded as a tab in MainWindow's left-aligned
Journal/Statistics/Ask Llama tab bar (src/main_window.py).
"""

from PySide6.QtWidgets import QLabel, QPushButton, QTextEdit, QVBoxLayout, QWidget

from src.extraction_validation_view import ExtractionValidationView
from src.extraction_worker import ExtractionWorker
from src.spinner_widget import SpinnerWidget
from src.toast_notification import ToastNotification


class JournalWindow(QWidget):
    def __init__(self):
        super().__init__()

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(12)

        self.entry_label = QLabel("How did you immerse:")
        self.entry_text = QTextEdit()
        self.save_button = QPushButton("Save")

        layout.addWidget(self.entry_label)
        layout.addWidget(self.entry_text)
        layout.addSpacing(12)
        layout.addWidget(self.save_button)

        self.save_button.setEnabled(False)
        self.entry_text.textChanged.connect(self.on_entry_text_changed)
        self.save_button.clicked.connect(self.on_save)

    def on_entry_text_changed(self):
        has_text = bool(self.entry_text.toPlainText().strip())
        self.save_button.setEnabled(has_text)

    def on_save(self):
        self.save_button.setEnabled(False)
        self.save_button.setText("Extracting...")
        self.entry_text.setEnabled(False)
        self.spinner = SpinnerWidget(self)

        self.extraction_worker = ExtractionWorker(self.entry_text.toPlainText(), self)
        self.extraction_worker.finished_with_entries.connect(
            self.on_extraction_finished
        )
        self.extraction_worker.failed.connect(self.on_extraction_failed)
        self.extraction_worker.start()

    def on_extraction_finished(self, entries):
        self.spinner.stop()
        self.save_button.setText("Save")
        self.save_button.setEnabled(True)
        self.entry_text.setEnabled(True)
        self.validation_view = ExtractionValidationView(
            journal_text=self.extraction_worker.journal_text,
            entries=entries,
        )
        self.validation_view.saved.connect(self.on_entry_saved)
        self.validation_view.cancelled.connect(self.return_to_journal_entry)
        self.validation_view.show()

    def on_extraction_failed(self, error_message):
        self.spinner.stop()
        self.save_button.setText("Save")
        self.save_button.setEnabled(True)
        self.entry_text.setEnabled(True)
        print(f"Extraction failed: {error_message}")

    def on_entry_saved(self):
        self.return_to_journal_entry()
        self.toast = ToastNotification("Immersion Saved", self)

    def return_to_journal_entry(self):
        self.entry_text.clear()
        # self.window() walks up to the enclosing top-level window (the
        # app's MainWindow once embedded in a tab, or just this widget
        # itself when shown standalone, e.g. in tests), so the whole app
        # window regains focus rather than this tab specifically.
        window = self.window()
        window.show()
        window.raise_()
        window.activateWindow()
