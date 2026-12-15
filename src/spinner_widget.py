"""Spinning progress indicator shown over a window while a slow background
call (e.g. LLM extraction) runs, so the user can tell the app hasn't frozen
(Decision 12 in the homework 11 ADR).
"""

from PySide6.QtCore import QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QWidget

from src.ui_theme import PURPLE

SPINNER_SIZE = 48
LINE_WIDTH = 5
ROTATION_STEP_DEGREES = 10
TIMER_INTERVAL_MS = 30
ARC_SPAN_DEGREES = 270


class SpinnerWidget(QWidget):
    def __init__(self, parent: QWidget):
        super().__init__(parent)
        self.setFixedSize(SPINNER_SIZE, SPINNER_SIZE)
        self._angle = 0

        self._timer = QTimer(self)
        self._timer.timeout.connect(self._advance)
        self._timer.start(TIMER_INTERVAL_MS)

        self._center_on_parent()
        self.show()
        self.raise_()

    def _advance(self):
        self._angle = (self._angle + ROTATION_STEP_DEGREES) % 360
        self.update()

    def _center_on_parent(self):
        parent_rect = self.parentWidget().rect()
        x = (parent_rect.width() - self.width()) // 2
        y = (parent_rect.height() - self.height()) // 2
        self.move(x, y)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        pen = QPen(QColor(PURPLE))
        pen.setWidth(LINE_WIDTH)
        pen.setCapStyle(Qt.RoundCap)
        painter.setPen(pen)
        margin = LINE_WIDTH
        rect = QRectF(
            margin, margin, self.width() - 2 * margin, self.height() - 2 * margin
        )
        painter.drawArc(rect, -self._angle * 16, ARC_SPAN_DEGREES * 16)

    def stop(self):
        self._timer.stop()
        self.hide()
        self.deleteLater()
