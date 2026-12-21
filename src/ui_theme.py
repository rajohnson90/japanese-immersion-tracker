"""Shared PySide6 color palette and base stylesheet for the desktop app
(Decision 2 in the homework 11 ADR). Used by every window so the app looks
like one consistent tool.
"""

from PySide6.QtWidgets import QWidget

WHITE = "#FFFFFF"
DARK_BLUE = "#10163A"
PANEL_BLUE = "#1C2352"
PURPLE = "#7C3AED"
PURPLE_HOVER = "#8B5CF6"
DISABLED_BG = "#3A3F6B"
DISABLED_TEXT = "#9999AA"
FIELD_LABEL_COLOR = "#B8B8D1"

FIELD_LABEL_STYLE = f"color: {FIELD_LABEL_COLOR}; font-size: 12px; font-weight: 500;"
VALUE_TEXT_STYLE = f"color: {WHITE}; font-size: 14px; font-weight: 400;"

# One distinguishable color per medium (src/extraction_schema.py), for the
# stacked bar chart in src/statistics_view.py.
MEDIUM_CHART_COLORS = {
    "novel": "#7C3AED",
    "manga": "#38BDF8",
    "anime": "#F472B6",
    "drama": "#34D399",
    "film": "#FBBF24",
    "game": "#F87171",
    "other": "#9999AA",
}

SECONDARY_BUTTON_STYLE = f"""
QPushButton#secondaryButton {{
    background-color: transparent;
    color: {PURPLE};
    border: 1px solid {PURPLE};
    border-radius: 6px;
    padding: 10px 24px;
    font-size: 14px;
    font-weight: 600;
}}
QPushButton#secondaryButton:hover {{
    background-color: {PANEL_BLUE};
}}
"""

REMOVE_BUTTON_STYLE = f"""
QPushButton#removeButton {{
    background-color: transparent;
    color: {FIELD_LABEL_COLOR};
    border: none;
    border-radius: 10px;
    font-size: 14px;
    font-weight: 700;
    padding: 0px;
}}
QPushButton#removeButton:hover {{
    background-color: {PANEL_BLUE};
    color: #FF6B6B;
}}
"""

TAB_STYLE_SHEET = f"""
QTabWidget::pane {{
    border: none;
    background-color: {DARK_BLUE};
}}
QTabWidget::tab-bar {{
    alignment: left;
}}
QTabBar::tab {{
    background-color: {DARK_BLUE};
    color: {FIELD_LABEL_COLOR};
    padding: 12px 20px;
    border: none;
    font-size: 14px;
    font-weight: 600;
}}
QTabBar::tab:selected {{
    color: {WHITE};
    border-bottom: 2px solid {PURPLE};
}}
QTabBar::tab:hover {{
    color: {WHITE};
}}
"""

BASE_STYLE_SHEET = f"""
QMainWindow, QWidget {{
    background-color: {DARK_BLUE};
}}
QLabel {{
    color: {WHITE};
    font-size: 18px;
    font-weight: 600;
}}
QTextEdit, QLineEdit, QComboBox, QDateEdit, QSpinBox {{
    background-color: {PANEL_BLUE};
    color: {WHITE};
    border: 1px solid {PURPLE};
    border-radius: 6px;
    padding: 8px;
    font-size: 14px;
}}
QTextEdit:disabled, QLineEdit:disabled, QComboBox:disabled,
QDateEdit:disabled, QSpinBox:disabled {{
    background-color: {DISABLED_BG};
    color: {DISABLED_TEXT};
    border: 1px solid {DISABLED_BG};
}}
QComboBox::drop-down, QDateEdit::drop-down {{
    border: none;
    width: 24px;
}}
QSpinBox::up-button, QSpinBox::down-button {{
    border: none;
    width: 16px;
}}
QDateEdit::up-button, QDateEdit::down-button {{
    border: none;
    width: 20px;
}}
QDateEdit::up-arrow {{
    width: 0;
    height: 0;
    border-left: 4px solid transparent;
    border-right: 4px solid transparent;
    border-bottom: 5px solid {WHITE};
}}
QDateEdit::down-arrow {{
    width: 0;
    height: 0;
    border-left: 4px solid transparent;
    border-right: 4px solid transparent;
    border-top: 5px solid {WHITE};
}}
QComboBox QAbstractItemView {{
    background-color: {PANEL_BLUE};
    color: {WHITE};
    selection-background-color: {PURPLE};
}}
QToolButton#qt_calendar_prevmonth, QToolButton#qt_calendar_nextmonth {{
    background-color: transparent;
    color: {WHITE};
    font-size: 18px;
    font-weight: 600;
}}
QPushButton {{
    background-color: {PURPLE};
    color: {WHITE};
    border: none;
    border-radius: 6px;
    padding: 10px 24px;
    font-size: 14px;
    font-weight: 600;
}}
QPushButton:hover {{
    background-color: {PURPLE_HOVER};
}}
QPushButton:disabled {{
    background-color: {DISABLED_BG};
    color: {DISABLED_TEXT};
}}
QScrollBar:vertical {{
    background: {DARK_BLUE};
    width: 14px;
    margin: 0px;
    border-radius: 7px;
}}
QScrollBar::handle:vertical {{
    background: {PURPLE};
    min-height: 24px;
    border-radius: 7px;
}}
QScrollBar::handle:vertical:hover {{
    background: {PURPLE_HOVER};
}}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
    height: 0px;
    background: none;
    border: none;
}}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{
    background: none;
}}
QFrame#tableFrame {{
    background-color: {PANEL_BLUE};
    border: 1px solid {PURPLE};
    border-radius: 6px;
}}
QTableWidget {{
    background-color: {PANEL_BLUE};
    color: {WHITE};
    gridline-color: {DARK_BLUE};
    border: none;
}}
QTableWidget::item:selected {{
    background-color: {PURPLE};
}}
QHeaderView::section {{
    background-color: {DARK_BLUE};
    color: {WHITE};
    padding: 6px;
    border: none;
    font-weight: 600;
}}
"""


def center_on_parent(widget: QWidget) -> None:
    """Move `widget` to the center of its parent, for overlays like
    SpinnerWidget and ToastNotification.
    """
    parent_rect = widget.parentWidget().rect()
    x = (parent_rect.width() - widget.width()) // 2
    y = (parent_rect.height() - widget.height()) // 2
    widget.move(x, y)
