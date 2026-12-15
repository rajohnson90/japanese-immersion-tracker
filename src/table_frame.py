"""A rounded, bordered frame around a QTableWidget.

Giving the table itself `border-radius` does not work: Qt paints a table's
border on the frame and then paints the square table viewport and header
on top of it, so the rounded corners get cut off. Drawing the border on a
plain frame around the table, with a little padding so the square corners
sit inside the curve, avoids that. The look is set in src/ui_theme.py
(`QFrame#tableFrame`).
"""

from PySide6.QtWidgets import QFrame, QTableWidget, QVBoxLayout

# Enough that the table's square corners stay inside a 6px curve.
FRAME_PADDING = 4


class TableFrame(QFrame):
    def __init__(self, table: QTableWidget):
        super().__init__()
        self.setObjectName("tableFrame")
        self.table = table

        layout = QVBoxLayout(self)
        layout.setContentsMargins(FRAME_PADDING, FRAME_PADDING, FRAME_PADDING, FRAME_PADDING)
        layout.setSpacing(0)
        layout.addWidget(table)
