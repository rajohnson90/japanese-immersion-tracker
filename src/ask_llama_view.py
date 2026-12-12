"""Ask Llama tab: lets the model pick one of the fixed query tools in
src/ask_llama_tools.py and fill in its arguments, so it never writes
SQL itself (Decision 11 in adr/homework_11.md).
"""

from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from src.ask_llama_worker import AskLlamaWorker
from src.spinner_widget import SpinnerWidget
from src.ui_theme import FIELD_LABEL_STYLE


def _format_tool_call(tool_name, arguments):
    args_text = ", ".join(f"{key}={value}" for key, value in arguments.items())
    return f"Llama called this tool with these values: {tool_name}({args_text})"


class AskLlamaView(QWidget):
    def __init__(self):
        super().__init__()

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(12)

        self.question_label = QLabel("Ask about your immersion log:")
        self.question_input = QLineEdit()
        self.ask_button = QPushButton("Ask")
        self.answer_label = QLabel("")
        self.answer_label.setWordWrap(True)

        self.diagnostic_toggle_label = QLabel("How did Llama get this information?")
        self.diagnostic_toggle_label.setStyleSheet(FIELD_LABEL_STYLE)
        self.diagnostic_toggle_label.setVisible(False)
        self.diagnostic_button = QPushButton("See how")
        self.diagnostic_button.setVisible(False)
        self.diagnostic_label = QLabel("")
        self.diagnostic_label.setWordWrap(True)
        self.diagnostic_label.setStyleSheet(FIELD_LABEL_STYLE)
        self.diagnostic_label.setVisible(False)

        diagnostic_toggle_row = QHBoxLayout()
        diagnostic_toggle_row.addWidget(self.diagnostic_toggle_label)
        diagnostic_toggle_row.addWidget(self.diagnostic_button)
        diagnostic_toggle_row.addStretch()

        layout.addWidget(self.question_label)
        layout.addWidget(self.question_input)
        layout.addSpacing(12)
        layout.addWidget(self.ask_button)
        layout.addSpacing(12)
        layout.addWidget(self.answer_label)
        layout.addLayout(diagnostic_toggle_row)
        layout.addWidget(self.diagnostic_label)
        layout.addStretch()

        self.ask_button.clicked.connect(self.on_ask)
        self.diagnostic_button.clicked.connect(self.on_diagnostic_toggle_clicked)

    def on_ask(self):
        question = self.question_input.text().strip()
        if not question:
            return

        self.ask_button.setEnabled(False)
        self.ask_button.setText("Asking...")
        self.question_input.setEnabled(False)
        self.spinner = SpinnerWidget(self)

        self.ask_worker = AskLlamaWorker(question, self)
        self.ask_worker.answered.connect(self.on_answered)
        self.ask_worker.failed.connect(self.on_failed)
        self.ask_worker.start()

    def on_answered(self, result):
        self.spinner.stop()
        self.ask_button.setText("Ask")
        self.ask_button.setEnabled(True)
        self.question_input.setEnabled(True)
        self.answer_label.setText(result.answer)
        self.diagnostic_label.setText(
            _format_tool_call(result.tool_name, result.arguments)
        )
        self.diagnostic_label.setVisible(False)
        self.diagnostic_button.setText("See how")
        self.diagnostic_toggle_label.setVisible(True)
        self.diagnostic_button.setVisible(True)

    def on_failed(self, error_message):
        self.spinner.stop()
        self.ask_button.setText("Ask")
        self.ask_button.setEnabled(True)
        self.question_input.setEnabled(True)
        self.answer_label.setText(f"Sorry, I couldn't answer that: {error_message}")
        self.diagnostic_label.setText("")
        self.diagnostic_label.setVisible(False)
        self.diagnostic_toggle_label.setVisible(False)
        self.diagnostic_button.setVisible(False)

    def on_diagnostic_toggle_clicked(self):
        showing = not self.diagnostic_label.isVisible()
        self.diagnostic_label.setVisible(showing)
        self.diagnostic_button.setText("Hide" if showing else "See how")
