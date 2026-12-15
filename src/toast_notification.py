"""Ephemeral toast shown over a window to confirm an action succeeded, e.g.
'Immersion Saved' after the correction/validation flow finishes a Save
(see the homework 11 ADR).
"""

from PySide6.QtCore import QPropertyAnimation, Qt, QTimer
from PySide6.QtWidgets import QGraphicsOpacityEffect, QLabel, QWidget

from src.ui_theme import PANEL_BLUE, PURPLE

DISPLAY_DURATION_MS = 2000
FADE_DURATION_MS = 500


class ToastNotification(QLabel):
    def __init__(self, message: str, parent: QWidget):
        super().__init__(message, parent)
        self.setStyleSheet(f"""
            QLabel {{
                background-color: {PANEL_BLUE};
                color: #FFFFFF;
                border: 1px solid {PURPLE};
                border-radius: 8px;
                padding: 12px 24px;
                font-size: 14px;
                font-weight: 600;
            }}
        """)
        self.setAlignment(Qt.AlignCenter)

        self._opacity_effect = QGraphicsOpacityEffect(self)
        self._opacity_effect.setOpacity(1.0)
        self.setGraphicsEffect(self._opacity_effect)

        self.adjustSize()
        self._center_on_parent()
        self.show()
        self.raise_()

        QTimer.singleShot(DISPLAY_DURATION_MS, self._fade_out)

    def _center_on_parent(self):
        parent_rect = self.parentWidget().rect()
        x = (parent_rect.width() - self.width()) // 2
        y = (parent_rect.height() - self.height()) // 2
        self.move(x, y)

    def _fade_out(self):
        self._animation = QPropertyAnimation(self._opacity_effect, b"opacity")
        self._animation.setDuration(FADE_DURATION_MS)
        self._animation.setStartValue(1.0)
        self._animation.setEndValue(0.0)
        self._animation.finished.connect(self.deleteLater)
        self._animation.start()
