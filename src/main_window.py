"""Main application window: a left-aligned Journal / Statistics /
Ask Llama / Immersion Log tab bar hosting each tab's content widget
(Decisions 1, 2, 4, 7, and 11 in the homework 11 ADR).
"""

import sys

from PySide6.QtWidgets import QApplication, QMainWindow, QTabWidget

from src import database
from src.ask_llama_view import AskLlamaView
from src.immersion_log_view import ImmersionLogView
from src.journal_window import JournalWindow
from src.ollama_manager import OllamaManager
from src.prompt_optimization import ensure_ollama_lm_configured
from src.statistics_view import StatisticsView
from src.ui_theme import BASE_STYLE_SHEET, TAB_STYLE_SHEET


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Immersion Journal")
        self.setStyleSheet(BASE_STYLE_SHEET + TAB_STYLE_SHEET)

        self.tabs = QTabWidget()
        self.tabs.tabBar().setExpanding(False)
        self.tabs.addTab(JournalWindow(), "Journal")
        self.tabs.addTab(StatisticsView(), "Statistics")
        self.tabs.addTab(AskLlamaView(), "Ask Llama")
        self.tabs.addTab(ImmersionLogView(), "Immersion Log")
        self.tabs.currentChanged.connect(self.on_tab_changed)

        self.setCentralWidget(self.tabs)
        self.resize(500, 400)

    def on_tab_changed(self, index):
        widget = self.tabs.widget(index)
        if hasattr(widget, "refresh"):
            widget.refresh()


def main():
    app = QApplication(sys.argv)

    # Create the tables before any tab queries them. On a fresh checkout
    # data/journal.db doesn't exist yet, and the Statistics, Ask Llama and
    # Immersion Log tabs all read from it as soon as they're built.
    connection = database.get_connection()
    try:
        database.init_db(connection)
    finally:
        connection.close()

    ollama_manager = OllamaManager()
    try:
        ollama_manager.ensure_running()
    except (RuntimeError, OSError) as error:
        print(f"Could not start Ollama: {error}")
    app.aboutToQuit.connect(ollama_manager.shutdown)

    # Configure DSPy here, on the main thread, before extraction or Ask
    # Llama can lazily configure it from their own worker QThread - DSPy
    # only allows the thread that first configured it to change it again.
    ensure_ollama_lm_configured()

    window = MainWindow()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
