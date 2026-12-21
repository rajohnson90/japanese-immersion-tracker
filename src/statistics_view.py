"""Statistics tab: lets you switch between the data visualization types
from Decision 7 in the homework 11 ADR via a dropdown in the upper right.
Most are stacked bars (the full bar still shows the period's total,
with segments showing the medium split); Year Breakdown is a pie, since
it's a single period's medium composition rather than a trend.

Month Breakdown, Daily Breakdown, Year Breakdown, and Weekly Breakdown
each get a period selector in the upper left (month name + year
dropdowns, calendar, year dropdown, week calendar respectively) so you
aren't stuck looking at only the most recent period. Month Breakdown's
month dropdown is a fixed Jan-Dec list rather than growing by one entry
every month that passes; the year dropdown next to it narrows it down.

Qt has no built-in way to restrict a calendar popup to only certain
weekdays, so the week selector instead snaps whatever date you pick to
that week's Sunday (Decision 7's week definition is Sun-Sat).
"""

import json
from datetime import date

from PySide6.QtCharts import (
    QBarCategoryAxis,
    QBarSet,
    QChart,
    QChartView,
    QPieSeries,
    QStackedBarSeries,
    QValueAxis,
)
from PySide6.QtCore import QDate, Qt
from PySide6.QtGui import QColor, QCursor, QIcon, QPainter
from PySide6.QtWidgets import (
    QComboBox,
    QDateEdit,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QToolButton,
    QToolTip,
    QVBoxLayout,
    QWidget,
)

from src import database, visualization_data
from src.import_sessions import import_sessions
from src.ui_theme import (
    DARK_BLUE,
    FIELD_LABEL_STYLE,
    MEDIUM_CHART_COLORS,
    PURPLE,
    WHITE,
)

UNIT_AXIS_TITLES = {"minutes": "Minutes", "hours": "Hours"}
UNIT_LABEL_FORMATS = {"minutes": "%d", "hours": "%.1f"}


def _format_value(value: float, unit: str) -> str:
    if unit == "hours":
        return f"{value:.1f} hours"
    return f"{int(value)} min"


def _new_themed_chart() -> QChart:
    chart = QChart()
    chart.setBackgroundBrush(QColor(DARK_BLUE))
    chart.legend().setVisible(True)
    chart.legend().setLabelColor(QColor(WHITE))
    return chart


def _qdate_to_date(qdate: QDate) -> date:
    return date(qdate.year(), qdate.month(), qdate.day())


def _date_to_qdate(value: date) -> QDate:
    return QDate(value.year, value.month, value.day)


def _whiten_calendar_nav_arrows(date_edit: QDateEdit) -> None:
    """The calendar popup's prev/next month buttons use a native black
    icon that QSS can't recolor, so swap it for a text arrow instead.
    """
    calendar = date_edit.calendarWidget()
    for object_name, arrow in (
        ("qt_calendar_prevmonth", "‹"),
        ("qt_calendar_nextmonth", "›"),
    ):
        button = calendar.findChild(QToolButton, object_name)
        if button:
            button.setIcon(QIcon())
            button.setText(arrow)


class StatisticsView(QWidget):
    def __init__(self):
        super().__init__()

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(12)

        self.header_label = QLabel("")
        self.import_button = QPushButton("Import Data")
        self.visualization_dropdown = QComboBox()
        self.visualization_dropdown.addItems(visualization_data.VISUALIZATIONS.keys())
        self.status_label = QLabel("")
        self.status_label.setStyleSheet(FIELD_LABEL_STYLE)

        header_row = QHBoxLayout()
        header_row.addWidget(self.header_label)
        header_row.addStretch()
        header_row.addWidget(self.import_button)
        header_row.addSpacing(12)
        header_row.addWidget(self.visualization_dropdown)

        self.month_selector = QComboBox()
        for month_number, abbreviation in enumerate(
            visualization_data.MONTH_ABBREVIATIONS, start=1
        ):
            self.month_selector.addItem(abbreviation, f"{month_number:02d}")
        self.year_selector = QComboBox()
        self.day_selector = QDateEdit()
        self.day_selector.setCalendarPopup(True)
        _whiten_calendar_nav_arrows(self.day_selector)
        self.week_selector = QDateEdit()
        self.week_selector.setCalendarPopup(True)
        _whiten_calendar_nav_arrows(self.week_selector)

        selector_row = QHBoxLayout()
        selector_row.addWidget(self.month_selector)
        selector_row.addWidget(self.year_selector)
        selector_row.addWidget(self.day_selector)
        selector_row.addWidget(self.week_selector)
        selector_row.addStretch()

        self.chart_view = QChartView()
        self.chart_view.setRenderHint(QPainter.Antialiasing)

        layout.addLayout(header_row)
        layout.addLayout(selector_row)
        layout.addWidget(self.status_label)
        layout.addWidget(self.chart_view)

        self.import_button.clicked.connect(self.on_import_clicked)
        self.visualization_dropdown.currentTextChanged.connect(
            self.on_visualization_changed
        )
        self.month_selector.currentIndexChanged.connect(self.refresh)
        self.year_selector.currentIndexChanged.connect(self.refresh)
        self.day_selector.dateChanged.connect(self.refresh)
        self.week_selector.dateChanged.connect(self.on_week_selector_changed)

        self.on_visualization_changed()

    def on_import_clicked(self):
        path, _filter = QFileDialog.getOpenFileName(
            self, "Import Immersion Sessions", "", "JSON Files (*.json)"
        )
        if not path:
            return

        connection = database.get_connection()
        try:
            count = import_sessions(path, connection)
        except (OSError, json.JSONDecodeError, KeyError) as error:
            self.status_label.setText(f"Import failed: {error}")
            return
        finally:
            connection.close()

        self.status_label.setText(f"Imported {count} sessions.")
        self.refresh()

    def on_visualization_changed(self):
        visualization = self.visualization_dropdown.currentText()
        selector_kind = visualization_data.PERIOD_SELECTOR_KINDS.get(visualization)

        self.month_selector.setVisible(selector_kind == "month_and_year")
        self.year_selector.setVisible(selector_kind in ("year", "month_and_year"))
        self.day_selector.setVisible(selector_kind == "day")
        self.week_selector.setVisible(selector_kind == "week")

        connection = database.get_connection()
        try:
            latest = database.get_latest_entry_date(connection)
            if selector_kind == "month_and_year":
                self._populate_year_selector(connection, latest)
                if latest:
                    index = self.month_selector.findData(latest[5:7])
                    if index >= 0:
                        self.month_selector.blockSignals(True)
                        self.month_selector.setCurrentIndex(index)
                        self.month_selector.blockSignals(False)
            elif selector_kind == "year":
                self._populate_year_selector(connection, latest)
            elif selector_kind == "day" and latest:
                self.day_selector.blockSignals(True)
                self.day_selector.setDate(QDate.fromString(latest, "yyyy-MM-dd"))
                self.day_selector.blockSignals(False)
            elif selector_kind == "week" and latest:
                week_start, _week_end = visualization_data.week_range(
                    date.fromisoformat(latest)
                )
                self.week_selector.blockSignals(True)
                self.week_selector.setDate(_date_to_qdate(week_start))
                self.week_selector.blockSignals(False)

            self._render(connection)
        finally:
            connection.close()

    def on_week_selector_changed(self):
        selected = _qdate_to_date(self.week_selector.date())
        week_start, _week_end = visualization_data.week_range(selected)
        if week_start != selected:
            self.week_selector.blockSignals(True)
            self.week_selector.setDate(_date_to_qdate(week_start))
            self.week_selector.blockSignals(False)
        self.refresh()

    def _populate_year_selector(self, connection, latest):
        years = database.get_distinct_years(connection)
        self.year_selector.blockSignals(True)
        self.year_selector.clear()
        self.year_selector.addItems(years)
        if latest:
            index = self.year_selector.findText(latest[:4])
            if index >= 0:
                self.year_selector.setCurrentIndex(index)
        self.year_selector.blockSignals(False)

    def refresh(self):
        connection = database.get_connection()
        try:
            self._render(connection)
        finally:
            connection.close()

    def _render(self, connection):
        visualization = self.visualization_dropdown.currentText()
        self.header_label.setText(
            visualization_data.VISUALIZATION_TITLES[visualization]
        )
        loader = visualization_data.VISUALIZATIONS[visualization]
        chart_kind = visualization_data.CHART_KINDS[visualization]
        unit = visualization_data.VISUALIZATION_UNITS[visualization]
        selector_kind = visualization_data.PERIOD_SELECTOR_KINDS.get(visualization)

        if selector_kind == "month_and_year":
            month = self.month_selector.currentData()
            year = self.year_selector.currentText()
            reference = f"{year}-{month}" if year and month else None
            data = loader(connection, reference) if reference else loader(connection)
        elif selector_kind == "year":
            reference = self.year_selector.currentText() or None
            data = loader(connection, reference) if reference else loader(connection)
        elif selector_kind == "day":
            reference = self.day_selector.date().toString("yyyy-MM-dd")
            data = loader(connection, reference)
        elif selector_kind == "week":
            reference = self.week_selector.date().toString("yyyy-MM-dd")
            data = loader(connection, reference)
        else:
            data = loader(connection)

        if chart_kind == "pie":
            self._render_pie_chart(data, unit)
        else:
            rows, label_formatter, periods = data
            self._render_bar_chart(rows, label_formatter, periods, unit)

    def _render_pie_chart(self, slices, unit):
        series = QPieSeries()
        for medium, value in slices:
            pie_slice = series.append(
                f"{medium.capitalize()} ({_format_value(value, unit)})", value
            )
            pie_slice.setBrush(QColor(MEDIUM_CHART_COLORS.get(medium, PURPLE)))
            pie_slice.setLabelVisible(True)
            pie_slice.setLabelColor(QColor(WHITE))
        series.hovered.connect(self._on_pie_slice_hovered)

        chart = _new_themed_chart()
        chart.addSeries(series)

        self.chart_view.setChart(chart)

    def _on_pie_slice_hovered(self, pie_slice, state):
        if state:
            QToolTip.showText(QCursor.pos(), pie_slice.label())
        else:
            QToolTip.hideText()

    def _render_bar_chart(self, rows, label_formatter, periods, unit):
        self._bar_chart_unit = unit
        mediums = sorted({medium for _period, medium, _value in rows})
        values_by_period = {period: {} for period in periods}
        for period, medium, value in rows:
            values_by_period[period][medium] = value

        series = QStackedBarSeries()
        for medium in mediums:
            bar_set = QBarSet(medium.capitalize())
            bar_set.append(
                [values_by_period[period].get(medium, 0) for period in periods]
            )
            bar_set.setColor(QColor(MEDIUM_CHART_COLORS.get(medium, PURPLE)))
            series.append(bar_set)
        series.hovered.connect(self._on_bar_hovered)

        chart = _new_themed_chart()
        chart.addSeries(series)

        axis_x = QBarCategoryAxis()
        axis_x.append([label_formatter(period) for period in periods])
        axis_x.setLabelsColor(QColor(WHITE))
        chart.addAxis(axis_x, Qt.AlignBottom)
        series.attachAxis(axis_x)

        axis_y = QValueAxis()
        axis_y.setLabelFormat(UNIT_LABEL_FORMATS[unit])
        axis_y.setLabelsColor(QColor(WHITE))
        axis_y.setTitleText(UNIT_AXIS_TITLES[unit])
        axis_y.setTitleBrush(QColor(WHITE))
        chart.addAxis(axis_y, Qt.AlignLeft)
        series.attachAxis(axis_y)

        self.chart_view.setChart(chart)

    def _on_bar_hovered(self, status, index, bar_set):
        if status:
            value = _format_value(bar_set.at(index), self._bar_chart_unit)
            QToolTip.showText(QCursor.pos(), f"{bar_set.label()}: {value}")
        else:
            QToolTip.hideText()
