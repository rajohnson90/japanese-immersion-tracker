"""Correction/validation window shown after extraction, where the user
confirms or fixes each detected entry before it's stored (Decisions 5, 9,
10, and 13 in the homework 11 ADR). Save persists the (possibly corrected)
entries to SQLite; Cancel discards them. Both return to the journal page.
"""

from datetime import datetime

from PySide6.QtCore import QDate, Qt, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QDateEdit,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from src import database
from src.extraction_schema import (
    MEDIUM_OPTIONS,
    TIME_OF_DAY_OPTIONS,
    clean_time_of_day,
)
from src.ui_theme import (
    BASE_STYLE_SHEET,
    FIELD_LABEL_STYLE,
    PANEL_BLUE,
    PURPLE,
    REMOVE_BUTTON_STYLE,
    SECONDARY_BUTTON_STYLE,
    VALUE_TEXT_STYLE,
)

REMOVE_BUTTON_SIZE = 20
REMOVE_BUTTON_MARGIN = 6


class ScrollWheelIgnoredUnlessFocusedMixin:
    """Qt gives QSpinBox/QComboBox/QDateEdit WheelFocus by default, so just
    hovering and scrolling both grabs focus and changes the value - bad UX
    when these sit inside a scrollable list. Ignoring the wheel event unless
    the widget is already focused (i.e. actually clicked into) lets the
    scroll pass through to the QScrollArea instead.
    """

    def wheelEvent(self, event):
        if self.hasFocus():
            super().wheelEvent(event)
        else:
            event.ignore()


class ScrollSafeComboBox(ScrollWheelIgnoredUnlessFocusedMixin, QComboBox):
    pass


class ScrollSafeDateEdit(ScrollWheelIgnoredUnlessFocusedMixin, QDateEdit):
    pass


class ScrollSafeSpinBox(ScrollWheelIgnoredUnlessFocusedMixin, QSpinBox):
    pass


class WheelDisabledSpinBox(QSpinBox):
    """Duration is easy to bump by accident while scrolling the list, even
    when focused, so the wheel is ignored outright - only typing or the
    up/down buttons change the value.
    """

    def wheelEvent(self, event):
        event.ignore()


def _labeled_field(label_text: str, field_widget) -> QVBoxLayout:
    column = QVBoxLayout()
    column.setContentsMargins(0, 0, 0, 0)
    column.setSpacing(4)

    label = QLabel(label_text)
    label.setStyleSheet(FIELD_LABEL_STYLE)

    column.addWidget(label)
    column.addWidget(field_widget)
    return column


class ImmersionEntryRow(QWidget):
    removed = Signal(QWidget)

    def __init__(self, entry: dict):
        super().__init__()
        self.setObjectName("entryRow")
        self.setStyleSheet(f"""
            QWidget#entryRow {{
                background-color: {PANEL_BLUE};
                border: 1px solid {PURPLE};
                border-radius: 6px;
            }}
        """)

        self.remove_button = QPushButton("×", self)
        self.remove_button.setObjectName("removeButton")
        self.remove_button.setStyleSheet(REMOVE_BUTTON_STYLE)
        self.remove_button.setFixedSize(REMOVE_BUTTON_SIZE, REMOVE_BUTTON_SIZE)
        self.remove_button.clicked.connect(lambda: self.removed.emit(self))

        self.medium_combo = ScrollSafeComboBox()
        for medium in MEDIUM_OPTIONS:
            self.medium_combo.addItem(medium.capitalize(), medium)
        current_index = self.medium_combo.findData(entry["medium"])
        self.medium_combo.setCurrentIndex(current_index)
        self.medium_combo.setMinimumWidth(110)
        self.medium_combo.view().setMinimumWidth(110)

        self.title_input = QLineEdit(entry["title"])

        self.date_edit = ScrollSafeDateEdit()
        self.date_edit.setCalendarPopup(True)
        self.date_edit.setDate(QDate.fromString(entry["date"], "yyyy-MM-dd"))

        self.time_of_day_combo = ScrollSafeComboBox()
        self.time_of_day_combo.addItem("Not specified", None)
        for bucket in TIME_OF_DAY_OPTIONS:
            self.time_of_day_combo.addItem(bucket.capitalize(), bucket)
        self.time_of_day_combo.setCurrentIndex(
            max(0, self.time_of_day_combo.findData(clean_time_of_day(entry.get("time_of_day"))))
        )
        self.time_of_day_combo.setMinimumWidth(110)
        self.time_of_day_combo.view().setMinimumWidth(110)

        self.duration_input = WheelDisabledSpinBox()
        self.duration_input.setRange(0, 1000)
        self.duration_input.setSuffix(" min")
        self.duration_input.setValue(entry["minutes"])

        top_row = QHBoxLayout()
        top_row.setContentsMargins(0, 0, 0, 0)
        top_row.setSpacing(8)
        top_row.addLayout(_labeled_field("Medium", self.medium_combo))
        top_row.addLayout(_labeled_field("Title", self.title_input))

        bottom_row = QHBoxLayout()
        bottom_row.setContentsMargins(0, 0, 0, 0)
        bottom_row.setSpacing(8)
        bottom_row.addLayout(_labeled_field("Date", self.date_edit))
        bottom_row.addLayout(_labeled_field("Time of day", self.time_of_day_combo))
        bottom_row.addLayout(_labeled_field("Duration", self.duration_input))

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 12, 12, 12)
        layout.setSpacing(8)
        layout.addLayout(top_row)
        layout.addLayout(bottom_row)

        self.remove_button.raise_()

    def to_dict(self) -> dict:
        return {
            "title": self.title_input.text(),
            "medium": self.medium_combo.currentData(),
            "minutes": self.duration_input.value(),
            "date": self.date_edit.date().toString("yyyy-MM-dd"),
            "time_of_day": self.time_of_day_combo.currentData(),
        }

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.remove_button.move(
            self.width() - REMOVE_BUTTON_SIZE - REMOVE_BUTTON_MARGIN,
            REMOVE_BUTTON_MARGIN,
        )


class ExtractionValidationView(QMainWindow):
    saved = Signal()
    cancelled = Signal()

    def __init__(self, journal_text: str, entries: list[dict]):
        super().__init__()
        self.journal_text = journal_text
        self.setWindowTitle("Review Immersion Entries")
        self.setStyleSheet(BASE_STYLE_SHEET)

        central_widget = QWidget()
        layout = QVBoxLayout(central_widget)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(0)

        self.journal_text_header = QLabel("Immersion Entry:")

        self.journal_text_value = QLabel(journal_text)
        self.journal_text_value.setWordWrap(True)
        self.journal_text_value.setStyleSheet(VALUE_TEXT_STYLE)

        self.subheader_label = QLabel("Detected Immersion Entries")

        self.entry_count_label = QLabel()
        self.entry_count_label.setStyleSheet(FIELD_LABEL_STYLE)

        subheader_row = QHBoxLayout()
        subheader_row.setContentsMargins(0, 0, 0, 0)
        subheader_row.addWidget(self.subheader_label)
        subheader_row.addStretch()
        subheader_row.addWidget(self.entry_count_label)

        layout.addWidget(self.journal_text_header)
        layout.addSpacing(4)
        layout.addWidget(self.journal_text_value)
        layout.addSpacing(12)
        layout.addLayout(subheader_row)
        layout.addSpacing(8)

        entries_container = QWidget()
        entries_layout = QVBoxLayout(entries_container)
        entries_layout.setContentsMargins(0, 0, 0, 0)
        entries_layout.setSpacing(12)

        self.entries_layout = entries_layout

        self.empty_state_label = QLabel("No immersion entries detected")
        self.empty_state_label.setStyleSheet(VALUE_TEXT_STYLE)
        self.empty_state_label.setAlignment(Qt.AlignCenter)
        entries_layout.addWidget(self.empty_state_label)

        self.entry_rows = []
        for entry in entries:
            row = ImmersionEntryRow(entry)
            row.removed.connect(self.on_entry_removed)
            self.entry_rows.append(row)
            entries_layout.addWidget(row)
        entries_layout.addStretch()
        self._update_entry_count_label()

        scroll_area = QScrollArea()
        scroll_area.setWidgetResizable(True)
        scroll_area.setStyleSheet("QScrollArea { border: none; }")
        scroll_area.setWidget(entries_container)

        layout.addWidget(scroll_area)
        layout.addSpacing(12)

        self.cancel_button = QPushButton("Cancel")
        self.cancel_button.setObjectName("secondaryButton")
        self.cancel_button.setStyleSheet(SECONDARY_BUTTON_STYLE)

        self.save_button = QPushButton("Save")
        self.save_button.setEnabled(len(self.entry_rows) > 0)

        button_row = QHBoxLayout()
        button_row.setSpacing(12)
        button_row.addWidget(self.save_button)
        button_row.addWidget(self.cancel_button)
        layout.addLayout(button_row)

        self.cancel_button.clicked.connect(self.on_cancel)
        self.save_button.clicked.connect(self.on_save)

        self.setCentralWidget(central_widget)
        self.resize(500, 400)

    def on_save(self):
        entries = [row.to_dict() for row in self.entry_rows]
        timestamp = datetime.now().astimezone().isoformat()
        connection = database.get_connection()
        database.init_db(connection)
        database.save_journal_entry(connection, self.journal_text, timestamp, entries)
        connection.close()
        self.saved.emit()
        self.close()

    def on_cancel(self):
        self.cancelled.emit()
        self.close()

    def on_entry_removed(self, row):
        self.entry_rows.remove(row)
        self.entries_layout.removeWidget(row)
        row.deleteLater()
        self.save_button.setEnabled(len(self.entry_rows) > 0)
        self._update_entry_count_label()

    def _update_entry_count_label(self):
        self.entry_count_label.setText(f"{len(self.entry_rows)} Entries")
        self.empty_state_label.setVisible(len(self.entry_rows) == 0)
