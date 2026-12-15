"""Immersion Log tab: a table of every stored immersion event, newest
first. The Title column tooltips the full title on hover, since long
titles get elided to fit the column.
"""

from PySide6.QtWidgets import (
    QAbstractItemView,
    QHeaderView,
    QLabel,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from src import database
from src.table_frame import TableFrame

COLUMNS = ["Date", "Title", "Medium", "Duration (min)"]
UNTITLED_PLACEHOLDER = "(untitled)"


class ImmersionLogView(QWidget):
    def __init__(self):
        super().__init__()

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(12)

        self.header_label = QLabel("Immersion Log")

        self.table = QTableWidget()
        self.table.setColumnCount(len(COLUMNS))
        self.table.setHorizontalHeaderLabels(COLUMNS)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)

        layout.addWidget(self.header_label)
        layout.addWidget(TableFrame(self.table))

        self.refresh()

    def refresh(self):
        connection = database.get_connection()
        rows = database.get_all_immersion_events(connection)
        connection.close()
        self._populate_table(rows)

    def _populate_table(self, rows):
        self.table.setRowCount(len(rows))
        for row_index, (timestamp, title, medium, duration) in enumerate(rows):
            self.table.setItem(row_index, 0, QTableWidgetItem(timestamp))

            title_item = QTableWidgetItem(title or UNTITLED_PLACEHOLDER)
            if title:
                title_item.setToolTip(title)
            self.table.setItem(row_index, 1, title_item)

            self.table.setItem(row_index, 2, QTableWidgetItem(medium.capitalize()))
            self.table.setItem(row_index, 3, QTableWidgetItem(str(duration)))
