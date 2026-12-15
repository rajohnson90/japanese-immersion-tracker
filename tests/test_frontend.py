"""Unit tests for the desktop app's visual frontend components (as opposed
to background/worker plumbing like ExtractionWorker, which lives in
tests/test_extraction_worker.py): the journal entry page, the extraction
correction/validation window, the statistics/ask-llama tabs, the toast/
spinner overlay widgets, and the top-level tabbed main window.
"""

from unittest.mock import MagicMock, patch

import pytest
from PySide6.QtCore import QDate, QPoint, QPointF, Qt
from PySide6.QtGui import QPaintEvent, QWheelEvent
from PySide6.QtWidgets import QAbstractItemView, QWidget

from src import database
from src.ask_llama import AskLlamaResult
from src.ask_llama_view import AskLlamaView
from src.extraction_validation_view import (
    ExtractionValidationView,
    ImmersionEntryRow,
    ScrollSafeSpinBox,
    WheelDisabledSpinBox,
)
from src.immersion_log_view import ImmersionLogView
from src.journal_window import JournalWindow
from src.main_window import MainWindow
from src.spinner_widget import SpinnerWidget
from src.statistics_view import StatisticsView
from src.toast_notification import FADE_DURATION_MS, ToastNotification

ENTRY = {
    "title": "Romelia War Chronicles",
    "medium": "anime",
    "minutes": 23,
    "date": "2026-12-05",
}


def make_wheel_event():
    return QWheelEvent(
        QPointF(0, 0),
        QPointF(0, 0),
        QPoint(0, 0),
        QPoint(0, 120),
        Qt.NoButton,
        Qt.NoModifier,
        Qt.NoScrollPhase,
        False,
    )


@pytest.fixture
def isolated_db(tmp_path, monkeypatch):
    """A real (not mocked) temp SQLite DB, for StatisticsView tests that
    exercise several database.py calls in one go (period selectors).
    """
    monkeypatch.setattr(database, "DB_PATH", tmp_path / "statistics_test.db")
    connection = database.get_connection()
    database.init_db(connection)
    connection.close()


# ============================= JournalWindow =============================

# --- initial state ---


def test_opens_with_an_empty_entry_and_save_disabled(qtbot):
    window = JournalWindow()
    qtbot.addWidget(window)

    assert window.entry_text.toPlainText() == ""
    assert window.save_button.isEnabled() is False


def test_save_enables_once_text_is_typed(qtbot):
    window = JournalWindow()
    qtbot.addWidget(window)

    window.entry_text.setPlainText("watched anime")

    assert window.save_button.isEnabled() is True


def test_save_disables_again_for_whitespace_only_text(qtbot):
    window = JournalWindow()
    qtbot.addWidget(window)

    window.entry_text.setPlainText("watched anime")
    window.entry_text.setPlainText("   ")

    assert window.save_button.isEnabled() is False


# --- on_save / extraction lifecycle ---


def test_on_save_disables_controls_and_starts_the_worker(qtbot):
    window = JournalWindow()
    qtbot.addWidget(window)
    window.entry_text.setPlainText("watched anime")

    with (
        patch("src.journal_window.SpinnerWidget") as fake_spinner_cls,
        patch("src.journal_window.ExtractionWorker") as fake_worker_cls,
    ):
        fake_worker = fake_worker_cls.return_value
        window.on_save()

    assert window.save_button.isEnabled() is False
    assert window.save_button.text() == "Extracting..."
    assert window.entry_text.isEnabled() is False
    fake_spinner_cls.assert_called_once_with(window)
    fake_worker_cls.assert_called_once_with("watched anime", window)
    fake_worker.start.assert_called_once()


def test_on_extraction_finished_restores_controls_and_opens_validation_view(qtbot):
    window = JournalWindow()
    qtbot.addWidget(window)

    window.spinner = MagicMock()
    window.extraction_worker = MagicMock(journal_text="watched anime")
    window.save_button.setEnabled(False)
    window.save_button.setText("Extracting...")
    window.entry_text.setEnabled(False)

    entries = [{"title": "A", "medium": "anime", "minutes": 1, "date": "2026-12-05"}]
    with patch("src.journal_window.ExtractionValidationView") as fake_view_cls:
        window.on_extraction_finished(entries)

    window.spinner.stop.assert_called_once()
    assert window.save_button.text() == "Save"
    assert window.save_button.isEnabled() is True
    assert window.entry_text.isEnabled() is True
    fake_view_cls.assert_called_once_with(journal_text="watched anime", entries=entries)
    fake_view_cls.return_value.show.assert_called_once()


def test_on_extraction_failed_restores_controls_without_opening_a_view(qtbot):
    window = JournalWindow()
    qtbot.addWidget(window)

    window.spinner = MagicMock()
    window.save_button.setEnabled(False)
    window.save_button.setText("Extracting...")
    window.entry_text.setEnabled(False)

    with patch("src.journal_window.ExtractionValidationView") as fake_view_cls:
        window.on_extraction_failed("model unavailable")

    window.spinner.stop.assert_called_once()
    assert window.save_button.text() == "Save"
    assert window.save_button.isEnabled() is True
    assert window.entry_text.isEnabled() is True
    fake_view_cls.assert_not_called()


# --- returning to the journal page ---


def test_on_entry_saved_clears_text_and_shows_a_toast(qtbot):
    window = JournalWindow()
    qtbot.addWidget(window)
    window.entry_text.setPlainText("watched anime")

    with patch("src.journal_window.ToastNotification") as fake_toast_cls:
        window.on_entry_saved()

    assert window.entry_text.toPlainText() == ""
    fake_toast_cls.assert_called_once_with("Immersion Saved", window)


def test_return_to_journal_entry_clears_the_text_field(qtbot):
    window = JournalWindow()
    qtbot.addWidget(window)
    window.entry_text.setPlainText("watched anime")

    window.return_to_journal_entry()

    assert window.entry_text.toPlainText() == ""


# ======================= ExtractionValidationView =========================

# --- ImmersionEntryRow fields ---


def test_row_initializes_fields_from_the_given_entry(qtbot):
    row = ImmersionEntryRow(ENTRY)
    qtbot.addWidget(row)

    assert row.title_input.text() == "Romelia War Chronicles"
    assert row.medium_combo.currentData() == "anime"
    assert row.duration_input.value() == 23
    assert row.date_edit.date().toString("yyyy-MM-dd") == "2026-12-05"


def test_medium_combo_displays_capitalized_text_but_keeps_lowercase_value(qtbot):
    row = ImmersionEntryRow(ENTRY)
    qtbot.addWidget(row)

    assert row.medium_combo.currentText() == "Anime"
    assert row.medium_combo.currentData() == "anime"


def test_to_dict_reflects_live_edits_not_the_original_entry(qtbot):
    row = ImmersionEntryRow(ENTRY)
    qtbot.addWidget(row)

    row.title_input.setText("Edited Title")
    row.duration_input.setValue(99)

    assert row.to_dict() == {
        "title": "Edited Title",
        "medium": "anime",
        "minutes": 99,
        "date": "2026-12-05",
        "time_of_day": None,
    }


def test_time_of_day_combo_defaults_to_not_specified_when_entry_has_none(qtbot):
    row = ImmersionEntryRow(ENTRY)
    qtbot.addWidget(row)

    assert row.time_of_day_combo.currentText() == "Not specified"
    assert row.time_of_day_combo.currentData() is None


def test_time_of_day_combo_offers_only_the_three_buckets_plus_not_specified(qtbot):
    row = ImmersionEntryRow(ENTRY)
    qtbot.addWidget(row)

    values = [
        row.time_of_day_combo.itemData(i) for i in range(row.time_of_day_combo.count())
    ]
    assert values == [None, "morning", "afternoon", "night"]


def test_time_of_day_combo_is_set_from_the_entry_and_edits_reach_to_dict(qtbot):
    row = ImmersionEntryRow({**ENTRY, "time_of_day": "night"})
    qtbot.addWidget(row)
    assert row.time_of_day_combo.currentText() == "Night"
    assert row.to_dict()["time_of_day"] == "night"

    row.time_of_day_combo.setCurrentIndex(row.time_of_day_combo.findData("morning"))
    assert row.to_dict()["time_of_day"] == "morning"


def test_unknown_time_of_day_from_the_model_falls_back_to_not_specified(qtbot):
    row = ImmersionEntryRow({**ENTRY, "time_of_day": "teatime"})
    qtbot.addWidget(row)

    assert row.time_of_day_combo.currentData() is None


# --- input validators: duration range is clamped by QSpinBox itself ---


def test_duration_input_clamps_values_below_minimum(qtbot):
    row = ImmersionEntryRow(ENTRY)
    qtbot.addWidget(row)

    row.duration_input.setValue(-5)

    assert row.duration_input.value() == 0


def test_duration_input_clamps_values_above_maximum(qtbot):
    row = ImmersionEntryRow(ENTRY)
    qtbot.addWidget(row)

    row.duration_input.setValue(5000)

    assert row.duration_input.value() == 1000


def test_medium_combo_only_offers_schema_mediums(qtbot):
    row = ImmersionEntryRow(ENTRY)
    qtbot.addWidget(row)

    values = [row.medium_combo.itemData(i) for i in range(row.medium_combo.count())]
    assert values == ["novel", "manga", "anime", "drama", "film", "game", "other"]


# --- scroll-wheel behavior ---

# Whether a widget actually holds real OS-level keyboard focus depends on
# which window the window manager currently considers active, which is too
# environment-sensitive to drive these tests reliably (it's affected by
# whatever other windows other tests left lingering). These tests instead
# control what hasFocus() reports directly, so they exercise the mixin's
# own branching logic rather than the window manager's focus arbitration.


def test_scroll_safe_spinbox_ignores_wheel_when_not_focused(qtbot):
    spin = ScrollSafeSpinBox()
    qtbot.addWidget(spin)
    spin.setValue(5)
    spin.hasFocus = lambda: False

    spin.wheelEvent(make_wheel_event())

    assert spin.value() == 5


def test_scroll_safe_spinbox_allows_wheel_when_focused(qtbot):
    spin = ScrollSafeSpinBox()
    qtbot.addWidget(spin)
    spin.setValue(5)
    spin.hasFocus = lambda: True

    spin.wheelEvent(make_wheel_event())

    assert spin.value() == 6


def test_duration_input_wheel_is_always_disabled_even_when_focused(qtbot):
    spin = WheelDisabledSpinBox()
    qtbot.addWidget(spin)
    spin.setValue(50)
    spin.hasFocus = lambda: True

    spin.wheelEvent(make_wheel_event())

    assert spin.value() == 50


# --- remove button ---


def test_remove_button_emits_removed_signal_with_self(qtbot):
    row = ImmersionEntryRow(ENTRY)
    qtbot.addWidget(row)

    received = []
    row.removed.connect(received.append)
    row.remove_button.click()

    assert received == [row]


def test_remove_button_is_last_in_paint_order_so_nothing_covers_it(qtbot):
    row = ImmersionEntryRow(ENTRY)
    qtbot.addWidget(row)

    assert row.children()[-1] is row.remove_button


# --- ExtractionValidationView ---


def test_view_creates_one_row_per_entry(qtbot):
    view = ExtractionValidationView("some text", [ENTRY, ENTRY])
    qtbot.addWidget(view)

    assert len(view.entry_rows) == 2


def test_view_shows_the_given_journal_text(qtbot):
    view = ExtractionValidationView("watched some anime", [ENTRY])
    qtbot.addWidget(view)

    assert view.journal_text_value.text() == "watched some anime"


def test_view_shows_empty_state_message_when_no_entries(qtbot):
    view = ExtractionValidationView("nothing detected", [])
    qtbot.addWidget(view)
    view.show()
    qtbot.waitExposed(view)

    assert view.empty_state_label.isVisible()
    assert view.save_button.isEnabled() is False


def test_view_hides_empty_state_message_when_entries_exist(qtbot):
    view = ExtractionValidationView("some text", [ENTRY])
    qtbot.addWidget(view)
    view.show()
    qtbot.waitExposed(view)

    assert not view.empty_state_label.isVisible()
    assert view.save_button.isEnabled() is True


def test_removing_the_last_entry_disables_save_and_shows_empty_state(qtbot):
    view = ExtractionValidationView("some text", [ENTRY])
    qtbot.addWidget(view)
    view.show()
    qtbot.waitExposed(view)

    view.entry_rows[0].remove_button.click()

    assert view.save_button.isEnabled() is False
    assert view.empty_state_label.isVisible()
    assert view.entry_count_label.text() == "0 Entries"


def test_removing_one_of_several_entries_keeps_save_enabled(qtbot):
    view = ExtractionValidationView("some text", [ENTRY, ENTRY])
    qtbot.addWidget(view)
    view.show()
    qtbot.waitExposed(view)

    view.entry_rows[0].remove_button.click()

    assert len(view.entry_rows) == 1
    assert view.save_button.isEnabled() is True
    assert view.entry_count_label.text() == "1 Entries"


def test_on_save_persists_live_edited_values_and_emits_saved(qtbot):
    view = ExtractionValidationView("watched anime", [ENTRY])
    qtbot.addWidget(view)
    view.entry_rows[0].title_input.setText("Corrected Title")

    fake_connection = MagicMock()
    received = []
    view.saved.connect(lambda: received.append(True))

    with (
        patch(
            "src.extraction_validation_view.database.get_connection",
            return_value=fake_connection,
        ),
        patch("src.extraction_validation_view.database.init_db"),
        patch(
            "src.extraction_validation_view.database.save_journal_entry"
        ) as fake_save,
    ):
        view.on_save()

    saved_entries = fake_save.call_args.args[3]
    assert saved_entries[0]["title"] == "Corrected Title"
    assert received == [True]
    fake_connection.close.assert_called_once()


def test_on_cancel_does_not_touch_the_database(qtbot):
    view = ExtractionValidationView("watched anime", [ENTRY])
    qtbot.addWidget(view)

    received = []
    view.cancelled.connect(lambda: received.append(True))

    with patch("src.extraction_validation_view.database.get_connection") as fake_get:
        view.on_cancel()

    fake_get.assert_not_called()
    assert received == [True]


# ============================ ToastNotification ============================

# --- construction ---


def test_toast_shows_the_given_message(qtbot):
    parent = QWidget()
    qtbot.addWidget(parent)
    parent.resize(500, 400)
    parent.show()
    qtbot.waitExposed(parent)

    toast = ToastNotification("Immersion Saved", parent)

    assert toast.text() == "Immersion Saved"
    assert toast._opacity_effect.opacity() == 1.0


def test_toast_centers_itself_over_its_parent(qtbot):
    parent = QWidget()
    qtbot.addWidget(parent)
    parent.resize(500, 400)
    parent.show()
    qtbot.waitExposed(parent)

    toast = ToastNotification("Immersion Saved", parent)

    expected_x = (parent.width() - toast.width()) // 2
    expected_y = (parent.height() - toast.height()) // 2
    assert toast.pos().toTuple() == (expected_x, expected_y)


def test_toast_schedules_a_fade_out_after_the_display_duration(qtbot):
    parent = QWidget()
    qtbot.addWidget(parent)
    parent.show()
    qtbot.waitExposed(parent)

    with patch("src.toast_notification.QTimer.singleShot") as fake_single_shot:
        toast = ToastNotification("Immersion Saved", parent)

    delay, callback = fake_single_shot.call_args.args
    assert delay == 2000
    assert callback == toast._fade_out


# --- fade out ---


def test_toast_fade_out_animates_opacity_to_zero(qtbot):
    parent = QWidget()
    qtbot.addWidget(parent)
    parent.show()
    qtbot.waitExposed(parent)
    toast = ToastNotification("Immersion Saved", parent)

    toast._fade_out()

    assert toast._animation.duration() == FADE_DURATION_MS
    assert toast._animation.startValue() == 1.0
    assert toast._animation.endValue() == 0.0


# ============================== SpinnerWidget ==============================

# --- construction ---


def test_spinner_centers_itself_over_its_parent(qtbot):
    parent = QWidget()
    qtbot.addWidget(parent)
    parent.resize(500, 400)
    parent.show()
    qtbot.waitExposed(parent)

    spinner = SpinnerWidget(parent)

    expected_x = (parent.width() - spinner.width()) // 2
    expected_y = (parent.height() - spinner.height()) // 2
    assert spinner.pos().toTuple() == (expected_x, expected_y)


def test_spinner_is_visible_once_created(qtbot):
    parent = QWidget()
    qtbot.addWidget(parent)
    parent.show()
    qtbot.waitExposed(parent)

    spinner = SpinnerWidget(parent)

    assert spinner.isVisible()


# --- painting ---


def test_spinner_paints_without_raising(qtbot):
    parent = QWidget()
    qtbot.addWidget(parent)
    parent.resize(500, 400)
    parent.show()
    qtbot.waitExposed(parent)
    spinner = SpinnerWidget(parent)

    # repaint() is platform-dependent about actually dispatching a paint
    # event in a test environment, so call it directly instead.
    spinner.paintEvent(QPaintEvent(spinner.rect()))


# --- animation ---


def test_spinner_advance_increments_the_rotation_angle(qtbot):
    parent = QWidget()
    qtbot.addWidget(parent)
    parent.show()
    qtbot.waitExposed(parent)
    spinner = SpinnerWidget(parent)
    initial_angle = spinner._angle

    spinner._advance()

    assert spinner._angle == (initial_angle + 10) % 360


def test_spinner_angle_wraps_around_at_360_degrees(qtbot):
    parent = QWidget()
    qtbot.addWidget(parent)
    parent.show()
    qtbot.waitExposed(parent)
    spinner = SpinnerWidget(parent)
    spinner._angle = 355

    spinner._advance()

    assert spinner._angle == 5


# --- stop ---


def test_spinner_stop_hides_the_spinner(qtbot):
    parent = QWidget()
    qtbot.addWidget(parent)
    parent.show()
    qtbot.waitExposed(parent)
    spinner = SpinnerWidget(parent)

    spinner.stop()

    assert not spinner.isVisible()


def test_spinner_stop_halts_the_timer(qtbot):
    parent = QWidget()
    qtbot.addWidget(parent)
    parent.show()
    qtbot.waitExposed(parent)
    spinner = SpinnerWidget(parent)

    spinner.stop()

    assert not spinner._timer.isActive()


# ============================== StatisticsView ==============================


def test_statistics_header_text(qtbot):
    with patch("src.statistics_view.database.get_connection"):
        view = StatisticsView()
    qtbot.addWidget(view)

    assert view.header_label.text() == "Hours Immersed by Month and Medium"


def test_statistics_x_axis_uses_abbreviated_month_labels(qtbot):
    with (
        patch("src.statistics_view.database.get_connection"),
        patch(
            "src.statistics_view.database.get_minutes_by_month_and_medium",
            return_value=[("2026-01", "anime", 60), ("2026-02", "anime", 90)],
        ),
    ):
        view = StatisticsView()
    qtbot.addWidget(view)

    chart = view.chart_view.chart()
    axis_x = next(a for a in chart.axes() if hasattr(a, "categories"))
    assert list(axis_x.categories()) == ["Jan 2026", "Feb 2026"]


def test_statistics_y_axis_has_an_hours_title(qtbot):
    with (
        patch("src.statistics_view.database.get_connection"),
        patch(
            "src.statistics_view.database.get_minutes_by_month_and_medium",
            return_value=[("2026-01", "anime", 60)],
        ),
    ):
        view = StatisticsView()
    qtbot.addWidget(view)

    chart = view.chart_view.chart()
    axis_y = next(a for a in chart.axes() if not hasattr(a, "categories"))
    assert axis_y.titleText() == "Hours"


def test_statistics_y_axis_labels_show_one_decimal_for_hours(qtbot):
    # Hour totals aren't always whole numbers (e.g. a 30-minute entry is
    # 0.5 hours), so the axis should show one decimal place.
    with (
        patch("src.statistics_view.database.get_connection"),
        patch(
            "src.statistics_view.database.get_minutes_by_month_and_medium",
            return_value=[("2026-01", "anime", 60)],
        ),
    ):
        view = StatisticsView()
    qtbot.addWidget(view)

    chart = view.chart_view.chart()
    axis_y = next(a for a in chart.axes() if not hasattr(a, "categories"))
    assert axis_y.labelFormat() == "%.1f"


def test_statistics_y_axis_labels_are_integers_for_minutes_based_visualizations(qtbot):
    # Daily Breakdown stays in minutes, which are always whole numbers.
    with (
        patch("src.statistics_view.database.get_connection"),
        patch(
            "src.statistics_view.database.get_latest_entry_date",
            return_value="2026-12-05",
        ),
        patch(
            "src.statistics_view.database.get_minutes_by_day_and_medium",
            return_value=[("2026-12-05", "anime", 60)],
        ),
    ):
        view = StatisticsView()
        view.visualization_dropdown.setCurrentText("Daily Breakdown")
    qtbot.addWidget(view)

    chart = view.chart_view.chart()
    axis_y = next(a for a in chart.axes() if not hasattr(a, "categories"))
    assert axis_y.labelFormat() == "%d"


def test_statistics_renders_one_bar_set_per_medium_stacked_by_month(qtbot):
    with (
        patch("src.statistics_view.database.get_connection"),
        patch(
            "src.statistics_view.database.get_minutes_by_month_and_medium",
            return_value=[
                ("2026-11", "anime", 60),
                ("2026-12", "anime", 90),
                ("2026-12", "novel", 30),
            ],
        ),
    ):
        view = StatisticsView()
    qtbot.addWidget(view)

    bar_sets = {
        bar_set.label(): [bar_set.at(i) for i in range(bar_set.count())]
        for bar_set in view.chart_view.chart().series()[0].barSets()
    }
    assert bar_sets == {
        "Anime": [1.0, 1.5],
        "Novel": [0.0, 0.5],
    }


def test_statistics_handles_no_data_without_raising(qtbot):
    with (
        patch("src.statistics_view.database.get_connection"),
        patch(
            "src.statistics_view.database.get_minutes_by_month_and_medium",
            return_value=[],
        ),
    ):
        view = StatisticsView()
    qtbot.addWidget(view)

    assert view.chart_view.chart().series()[0].barSets() == []


def test_statistics_bar_hover_shows_tooltip_with_hours(qtbot):
    with (
        patch("src.statistics_view.database.get_connection"),
        patch(
            "src.statistics_view.database.get_minutes_by_month_and_medium",
            return_value=[("2026-11", "anime", 60), ("2026-12", "novel", 30)],
        ),
    ):
        view = StatisticsView()
    qtbot.addWidget(view)

    bar_set = next(
        b for b in view.chart_view.chart().series()[0].barSets() if b.label() == "Novel"
    )

    with patch("src.statistics_view.QToolTip.showText") as fake_show_text:
        view._on_bar_hovered(True, 1, bar_set)

    _position, text = fake_show_text.call_args.args
    assert text == "Novel: 0.5 hours"


def test_statistics_bar_hover_shows_tooltip_with_minutes_for_daily_breakdown(qtbot):
    with (
        patch("src.statistics_view.database.get_connection"),
        patch(
            "src.statistics_view.database.get_latest_entry_date",
            return_value="2026-12-05",
        ),
        patch(
            "src.statistics_view.database.get_minutes_by_day_and_medium",
            return_value=[("2026-12-05", "anime", 30)],
        ),
    ):
        view = StatisticsView()
        view.visualization_dropdown.setCurrentText("Daily Breakdown")
    qtbot.addWidget(view)

    bar_set = view.chart_view.chart().series()[0].barSets()[0]

    with patch("src.statistics_view.QToolTip.showText") as fake_show_text:
        view._on_bar_hovered(True, 0, bar_set)

    _position, text = fake_show_text.call_args.args
    assert text == "Anime: 30 min"


def test_statistics_bar_unhover_hides_tooltip(qtbot):
    with patch("src.statistics_view.database.get_connection"):
        view = StatisticsView()
    qtbot.addWidget(view)

    with patch("src.statistics_view.QToolTip.hideText") as fake_hide_text:
        view._on_bar_hovered(False, 0, MagicMock())

    fake_hide_text.assert_called_once()


# --- Year Breakdown pie chart ---


def test_year_breakdown_renders_a_pie_series(qtbot):
    with patch("src.statistics_view.database.get_connection"):
        view = StatisticsView()
    qtbot.addWidget(view)

    with (
        patch("src.statistics_view.database.get_connection"),
        patch(
            "src.statistics_view.database.get_latest_entry_date",
            return_value="2026-12-05",
        ),
        patch(
            "src.statistics_view.database.get_minutes_by_month_and_medium",
            return_value=[("2026-12", "anime", 90), ("2026-12", "novel", 30)],
        ),
    ):
        view.visualization_dropdown.setCurrentText("Year Breakdown")

    assert view.header_label.text() == "Hours Immersed by Medium"
    chart = view.chart_view.chart()
    series = chart.series()[0]
    slices = {s.label(): s.value() for s in series.slices()}
    assert slices == {
        "Anime (1.5 hours)": 1.5,
        "Novel (0.5 hours)": 0.5,
    }


def test_year_breakdown_pie_slice_hover_shows_tooltip(qtbot):
    with patch("src.statistics_view.database.get_connection"):
        view = StatisticsView()
    qtbot.addWidget(view)

    fake_slice = MagicMock()
    fake_slice.label.return_value = "Anime (90 min)"

    with patch("src.statistics_view.QToolTip.showText") as fake_show_text:
        view._on_pie_slice_hovered(fake_slice, True)

    _position, text = fake_show_text.call_args.args
    assert text == "Anime (90 min)"


def test_year_breakdown_pie_slice_unhover_hides_tooltip(qtbot):
    with patch("src.statistics_view.database.get_connection"):
        view = StatisticsView()
    qtbot.addWidget(view)

    with patch("src.statistics_view.QToolTip.hideText") as fake_hide_text:
        view._on_pie_slice_hovered(MagicMock(), False)

    fake_hide_text.assert_called_once()


# --- visualization dropdown ---


def test_visualization_dropdown_lists_all_visualizations_in_adr_order(qtbot):
    with patch("src.statistics_view.database.get_connection"):
        view = StatisticsView()
    qtbot.addWidget(view)

    items = [
        view.visualization_dropdown.itemText(i)
        for i in range(view.visualization_dropdown.count())
    ]
    assert items == [
        "Month-to-Month",
        "Year Breakdown",
        "Month Breakdown",
        "Weekly Breakdown",
        "Daily Breakdown",
        "Year-by-Year",
    ]


def test_visualization_dropdown_defaults_to_month_to_month(qtbot):
    with patch("src.statistics_view.database.get_connection"):
        view = StatisticsView()
    qtbot.addWidget(view)

    assert view.visualization_dropdown.currentText() == "Month-to-Month"
    assert view.header_label.text() == "Hours Immersed by Month and Medium"


def test_selecting_a_visualization_updates_the_header_and_chart(qtbot):
    with patch("src.statistics_view.database.get_connection"):
        view = StatisticsView()
    qtbot.addWidget(view)

    with (
        patch("src.statistics_view.database.get_connection"),
        patch(
            "src.statistics_view.database.get_minutes_by_year_and_medium",
            return_value=[("2025", "anime", 60), ("2026", "novel", 30)],
        ),
    ):
        view.visualization_dropdown.setCurrentText("Year-by-Year")

    assert view.header_label.text() == "Hours Immersed by Year and Medium"
    chart = view.chart_view.chart()
    axis_x = next(a for a in chart.axes() if hasattr(a, "categories"))
    assert list(axis_x.categories()) == ["2025", "2026"]


# --- period selectors (Month/Day/Year breakdowns) ---


def _seed_two_months(connection):
    database.save_journal_entry(
        connection,
        "test",
        "2026-01-10",
        [{"title": "A", "medium": "anime", "minutes": 30, "date": "2026-01-10"}],
    )
    database.save_journal_entry(
        connection,
        "test",
        "2026-02-15",
        [{"title": "B", "medium": "novel", "minutes": 60, "date": "2026-02-15"}],
    )


@pytest.mark.parametrize(
    ("visualization", "visible_selectors"),
    [
        ("Month-to-Month", set()),
        ("Year Breakdown", {"year_selector"}),
        ("Month Breakdown", {"month_selector", "year_selector"}),
        ("Weekly Breakdown", {"week_selector"}),
        ("Daily Breakdown", {"day_selector"}),
        ("Year-by-Year", set()),
    ],
)
def test_only_the_matching_period_selectors_are_visible(
    qtbot, isolated_db, visualization, visible_selectors
):
    view = StatisticsView()
    qtbot.addWidget(view)
    view.show()
    qtbot.waitExposed(view)

    view.visualization_dropdown.setCurrentText(visualization)

    for name in ("month_selector", "year_selector", "day_selector", "week_selector"):
        selector = getattr(view, name)
        assert selector.isVisible() == (name in visible_selectors)


def test_month_selector_always_lists_all_twelve_months(qtbot, isolated_db):
    view = StatisticsView()
    qtbot.addWidget(view)

    items = [
        view.month_selector.itemText(i) for i in range(view.month_selector.count())
    ]
    assert items == [
        "Jan",
        "Feb",
        "Mar",
        "Apr",
        "May",
        "Jun",
        "Jul",
        "Aug",
        "Sep",
        "Oct",
        "Nov",
        "Dec",
    ]


def test_month_and_year_selectors_default_to_the_latest_entrys_month(
    qtbot, isolated_db
):
    connection = database.get_connection()
    _seed_two_months(connection)
    connection.close()

    view = StatisticsView()
    qtbot.addWidget(view)
    view.visualization_dropdown.setCurrentText("Month Breakdown")

    assert view.month_selector.currentText() == "Feb"
    assert view.year_selector.currentText() == "2026"


def test_changing_the_month_selector_updates_the_chart(qtbot, isolated_db):
    connection = database.get_connection()
    _seed_two_months(connection)
    connection.close()

    view = StatisticsView()
    qtbot.addWidget(view)
    view.visualization_dropdown.setCurrentText("Month Breakdown")

    view.month_selector.setCurrentText("Jan")

    chart = view.chart_view.chart()
    axis_x = next(a for a in chart.axes() if hasattr(a, "categories"))
    assert list(axis_x.categories()) == ["10"]


def test_changing_the_year_selector_updates_the_month_breakdown_chart(
    qtbot, isolated_db
):
    connection = database.get_connection()
    database.save_journal_entry(
        connection,
        "test",
        "2025-01-10",
        [{"title": "A", "medium": "anime", "minutes": 30, "date": "2025-01-10"}],
    )
    database.save_journal_entry(
        connection,
        "test",
        "2026-01-20",
        [{"title": "B", "medium": "novel", "minutes": 60, "date": "2026-01-20"}],
    )
    connection.close()

    view = StatisticsView()
    qtbot.addWidget(view)
    view.visualization_dropdown.setCurrentText("Month Breakdown")

    view.year_selector.setCurrentText("2025")

    chart = view.chart_view.chart()
    axis_x = next(a for a in chart.axes() if hasattr(a, "categories"))
    assert list(axis_x.categories()) == ["10"]


def test_year_selector_lists_available_years_and_defaults_to_latest(qtbot, isolated_db):
    connection = database.get_connection()
    database.save_journal_entry(
        connection,
        "test",
        "2025-01-01",
        [{"title": "A", "medium": "anime", "minutes": 30, "date": "2025-01-01"}],
    )
    database.save_journal_entry(
        connection,
        "test",
        "2026-01-01",
        [{"title": "B", "medium": "novel", "minutes": 60, "date": "2026-01-01"}],
    )
    connection.close()

    view = StatisticsView()
    qtbot.addWidget(view)
    view.visualization_dropdown.setCurrentText("Year Breakdown")

    items = [view.year_selector.itemText(i) for i in range(view.year_selector.count())]
    assert items == ["2025", "2026"]
    assert view.year_selector.currentText() == "2026"


def test_changing_the_year_selector_updates_the_pie_chart(qtbot, isolated_db):
    connection = database.get_connection()
    database.save_journal_entry(
        connection,
        "test",
        "2025-01-01",
        [{"title": "A", "medium": "anime", "minutes": 30, "date": "2025-01-01"}],
    )
    database.save_journal_entry(
        connection,
        "test",
        "2026-01-01",
        [{"title": "B", "medium": "novel", "minutes": 60, "date": "2026-01-01"}],
    )
    connection.close()

    view = StatisticsView()
    qtbot.addWidget(view)
    view.visualization_dropdown.setCurrentText("Year Breakdown")

    view.year_selector.setCurrentText("2025")

    chart = view.chart_view.chart()
    series = chart.series()[0]
    slices = {s.label(): s.value() for s in series.slices()}
    assert slices == {"Anime (0.5 hours)": 0.5}


def test_day_selector_defaults_to_the_latest_entry_date(qtbot, isolated_db):
    connection = database.get_connection()
    database.save_journal_entry(
        connection,
        "test",
        "2026-12-05",
        [{"title": "A", "medium": "anime", "minutes": 30, "date": "2026-12-05"}],
    )
    connection.close()

    view = StatisticsView()
    qtbot.addWidget(view)
    view.visualization_dropdown.setCurrentText("Daily Breakdown")

    assert view.day_selector.date().toString("yyyy-MM-dd") == "2026-12-05"


def test_changing_the_day_selector_updates_the_chart(qtbot, isolated_db):
    connection = database.get_connection()
    database.save_journal_entry(
        connection,
        "test",
        "2026-12-01",
        [{"title": "A", "medium": "anime", "minutes": 30, "date": "2026-12-01"}],
    )
    database.save_journal_entry(
        connection,
        "test",
        "2026-12-05",
        [{"title": "B", "medium": "novel", "minutes": 60, "date": "2026-12-05"}],
    )
    connection.close()

    view = StatisticsView()
    qtbot.addWidget(view)
    view.visualization_dropdown.setCurrentText("Daily Breakdown")

    view.day_selector.setDate(QDate(2026, 12, 1))

    bar_sets = {
        bar_set.label(): [bar_set.at(i) for i in range(bar_set.count())]
        for bar_set in view.chart_view.chart().series()[0].barSets()
    }
    assert bar_sets == {"Anime": [30.0]}


# --- weekly breakdown shows every day ---


def test_weekly_breakdown_shows_all_seven_days_even_with_sparse_data(
    qtbot, isolated_db
):
    connection = database.get_connection()
    database.save_journal_entry(
        connection,
        "test",
        "2026-12-05",
        [{"title": "A", "medium": "anime", "minutes": 30, "date": "2026-12-05"}],
    )
    connection.close()

    view = StatisticsView()
    qtbot.addWidget(view)
    view.visualization_dropdown.setCurrentText("Weekly Breakdown")

    chart = view.chart_view.chart()
    axis_x = next(a for a in chart.axes() if hasattr(a, "categories"))
    assert list(axis_x.categories()) == [
        "Sun",
        "Mon",
        "Tue",
        "Wed",
        "Thu",
        "Fri",
        "Sat",
    ]


# --- week selector (Weekly Breakdown) ---


def test_week_selector_defaults_to_the_sunday_of_the_most_recent_week(
    qtbot, isolated_db
):
    connection = database.get_connection()
    # 2026-12-05 is a Saturday; its Sun-Sat week starts 2026-11-29.
    database.save_journal_entry(
        connection,
        "test",
        "2026-12-05",
        [{"title": "A", "medium": "anime", "minutes": 30, "date": "2026-12-05"}],
    )
    connection.close()

    view = StatisticsView()
    qtbot.addWidget(view)
    view.visualization_dropdown.setCurrentText("Weekly Breakdown")

    assert view.week_selector.date().toString("yyyy-MM-dd") == "2026-11-29"


def test_picking_a_non_sunday_snaps_the_week_selector_to_that_weeks_sunday(
    qtbot, isolated_db
):
    connection = database.get_connection()
    database.save_journal_entry(
        connection,
        "test",
        "2026-12-05",
        [{"title": "A", "medium": "anime", "minutes": 30, "date": "2026-12-05"}],
    )
    connection.close()

    view = StatisticsView()
    qtbot.addWidget(view)
    view.visualization_dropdown.setCurrentText("Weekly Breakdown")

    # 2026-12-02 is a Wednesday in the same Sun-Sat week as above.
    view.week_selector.setDate(QDate(2026, 12, 2))

    assert view.week_selector.date().toString("yyyy-MM-dd") == "2026-11-29"


def test_changing_the_week_selector_updates_the_chart(qtbot, isolated_db):
    connection = database.get_connection()
    database.save_journal_entry(
        connection,
        "test",
        "2026-12-05",
        [{"title": "A", "medium": "anime", "minutes": 30, "date": "2026-12-05"}],
    )
    database.save_journal_entry(
        connection,
        "test",
        "2026-11-20",
        [{"title": "B", "medium": "novel", "minutes": 60, "date": "2026-11-20"}],
    )
    connection.close()

    view = StatisticsView()
    qtbot.addWidget(view)
    view.visualization_dropdown.setCurrentText("Weekly Breakdown")

    # 2026-11-20 is a Friday in the Sun-Sat week starting 2026-11-15.
    view.week_selector.setDate(QDate(2026, 11, 15))

    bar_sets = {
        bar_set.label(): [bar_set.at(i) for i in range(bar_set.count())]
        for bar_set in view.chart_view.chart().series()[0].barSets()
    }
    assert bar_sets == {"Novel": [0.0, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0]}


# --- Import Data button ---


def test_import_button_does_nothing_when_dialog_is_cancelled(qtbot):
    with patch("src.statistics_view.database.get_connection"):
        view = StatisticsView()
    qtbot.addWidget(view)

    with (
        patch("src.statistics_view.QFileDialog.getOpenFileName", return_value=("", "")),
        patch("src.statistics_view.import_sessions") as fake_import,
    ):
        view.on_import_clicked()

    fake_import.assert_not_called()
    assert view.status_label.text() == ""


def test_import_button_imports_and_refreshes_on_success(qtbot):
    with patch("src.statistics_view.database.get_connection"):
        view = StatisticsView()
    qtbot.addWidget(view)

    with (
        patch(
            "src.statistics_view.QFileDialog.getOpenFileName",
            return_value=("/some/path.json", "JSON Files (*.json)"),
        ),
        patch("src.statistics_view.database.get_connection"),
        patch("src.statistics_view.import_sessions", return_value=220) as fake_import,
        patch.object(view, "refresh") as fake_refresh,
    ):
        view.on_import_clicked()

    fake_import.assert_called_once_with(
        "/some/path.json", fake_import.call_args.args[1]
    )
    assert view.status_label.text() == "Imported 220 sessions."
    fake_refresh.assert_called_once()


def test_import_button_shows_error_message_on_failure(qtbot):
    with patch("src.statistics_view.database.get_connection"):
        view = StatisticsView()
    qtbot.addWidget(view)

    with (
        patch(
            "src.statistics_view.QFileDialog.getOpenFileName",
            return_value=("/some/path.json", "JSON Files (*.json)"),
        ),
        patch("src.statistics_view.database.get_connection"),
        patch(
            "src.statistics_view.import_sessions",
            side_effect=KeyError("date"),
        ),
        patch.object(view, "refresh") as fake_refresh,
    ):
        view.on_import_clicked()

    assert "Import failed" in view.status_label.text()
    fake_refresh.assert_not_called()


# ================================ AskLlamaView ===============================


def test_ask_llama_on_ask_does_nothing_for_an_empty_question(qtbot):
    view = AskLlamaView()
    qtbot.addWidget(view)

    with patch("src.ask_llama_view.AskLlamaWorker") as fake_worker_cls:
        view.on_ask()

    fake_worker_cls.assert_not_called()


def test_ask_llama_on_ask_disables_controls_and_starts_the_worker(qtbot):
    view = AskLlamaView()
    qtbot.addWidget(view)
    view.question_input.setText("How much anime?")

    with (
        patch("src.ask_llama_view.SpinnerWidget") as fake_spinner_cls,
        patch("src.ask_llama_view.AskLlamaWorker") as fake_worker_cls,
    ):
        fake_worker = fake_worker_cls.return_value
        view.on_ask()

    assert view.ask_button.isEnabled() is False
    assert view.ask_button.text() == "Asking..."
    assert view.question_input.isEnabled() is False
    fake_spinner_cls.assert_called_once_with(view)
    fake_worker_cls.assert_called_once_with("How much anime?", view, mode="tools")
    fake_worker.start.assert_called_once()
    assert view.mode_combo.isEnabled() is False


def test_ask_llama_on_answered_restores_controls_and_shows_the_answer(qtbot):
    view = AskLlamaView()
    qtbot.addWidget(view)
    view.show()
    qtbot.waitExposed(view)

    view.spinner = MagicMock()
    view.ask_button.setEnabled(False)
    view.ask_button.setText("Asking...")
    view.question_input.setEnabled(False)

    result = AskLlamaResult(
        answer="You've logged 1.0 hours of anime.",
        tool_name="hours_by_medium",
        arguments={"start": "2026-01-01", "end": "2026-12-31", "medium": "anime"},
    )
    view.on_answered(result)

    view.spinner.stop.assert_called_once()
    assert view.ask_button.text() == "Ask"
    assert view.ask_button.isEnabled() is True
    assert view.question_input.isEnabled() is True
    assert view.answer_label.text() == "You've logged 1.0 hours of anime."
    assert view.diagnostic_label.text() == (
        "Llama called this tool with these values: "
        "hours_by_medium(start=2026-01-01, end=2026-12-31, medium=anime)"
    )
    assert view.diagnostic_label.isVisible() is False
    assert view.diagnostic_toggle_label.isVisible() is True
    assert view.diagnostic_button.isVisible() is True
    assert view.diagnostic_button.text() == "See how"


def test_ask_llama_on_failed_restores_controls_and_shows_an_error_message(qtbot):
    view = AskLlamaView()
    qtbot.addWidget(view)
    view.show()
    qtbot.waitExposed(view)

    view.spinner = MagicMock()
    view.ask_button.setEnabled(False)
    view.ask_button.setText("Asking...")
    view.question_input.setEnabled(False)

    view.on_failed("model unavailable")

    view.spinner.stop.assert_called_once()
    assert view.ask_button.text() == "Ask"
    assert view.ask_button.isEnabled() is True
    assert view.question_input.isEnabled() is True
    assert "model unavailable" in view.answer_label.text()
    assert view.diagnostic_label.text() == ""
    assert view.diagnostic_label.isVisible() is False
    assert view.diagnostic_toggle_label.isVisible() is False
    assert view.diagnostic_button.isVisible() is False


def test_ask_llama_diagnostic_toggle_shows_and_hides_the_tool_call(qtbot):
    view = AskLlamaView()
    qtbot.addWidget(view)
    view.show()
    qtbot.waitExposed(view)

    result = AskLlamaResult(
        answer="You've logged 1.0 hours of anime.",
        tool_name="hours_by_medium",
        arguments={"start": "2026-01-01", "end": "2026-12-31", "medium": "anime"},
    )
    view.spinner = MagicMock()
    view.on_answered(result)

    view.on_diagnostic_toggle_clicked()
    assert view.diagnostic_label.isVisible() is True
    assert view.diagnostic_button.text() == "Hide"

    view.on_diagnostic_toggle_clicked()
    assert view.diagnostic_label.isVisible() is False
    assert view.diagnostic_button.text() == "See how"


def test_ask_llama_mode_defaults_to_fixed_tools(qtbot):
    view = AskLlamaView()
    qtbot.addWidget(view)

    assert view.mode_combo.currentData() == "tools"
    assert view.mode_combo.currentText() == "Fixed tools"


def test_ask_llama_changing_the_mode_is_remembered_and_used(qtbot):
    from src import ask_settings

    view = AskLlamaView()
    qtbot.addWidget(view)
    view.mode_combo.setCurrentIndex(view.mode_combo.findData("sql"))

    assert ask_settings.get_mode() == "sql"
    reopened = AskLlamaView()
    qtbot.addWidget(reopened)
    assert reopened.mode_combo.currentData() == "sql"

    reopened.question_input.setText("How much anime?")
    with (
        patch("src.ask_llama_view.SpinnerWidget"),
        patch("src.ask_llama_view.AskLlamaWorker") as fake_worker_cls,
    ):
        reopened.on_ask()
    fake_worker_cls.assert_called_once_with("How much anime?", reopened, mode="sql")


def test_ask_llama_sql_answer_with_several_rows_shows_a_table_and_the_sql(qtbot):
    view = AskLlamaView()
    qtbot.addWidget(view)
    view.show()
    qtbot.waitExposed(view)
    view.spinner = MagicMock()

    view.on_answered(
        AskLlamaResult(
            answer="2 rows:",
            tool_name="sql",
            arguments={},
            sql="SELECT medium, SUM(duration) FROM immersion_event GROUP BY medium",
            columns=["medium", "SUM(duration)"],
            rows=[("novel", 90), ("anime", 75)],
        )
    )

    assert view.result_table.isVisible() is True
    assert view.result_table.rowCount() == 2
    assert view.result_table.columnCount() == 2
    assert view.result_table.horizontalHeaderItem(0).text() == "Medium"
    assert view.result_table.item(1, 1).text() == "75"
    assert view.diagnostic_label.text().startswith("Llama wrote this SQL:\n")
    assert "GROUP BY medium" in view.diagnostic_label.text()
    assert view.mode_combo.isEnabled() is True


def test_ask_llama_sql_answer_with_one_value_shows_no_table(qtbot):
    view = AskLlamaView()
    qtbot.addWidget(view)
    view.show()
    qtbot.waitExposed(view)
    view.spinner = MagicMock()

    view.on_answered(
        AskLlamaResult(
            answer="Result: 165",
            tool_name="sql",
            arguments={},
            sql="SELECT SUM(duration) FROM immersion_event",
            columns=["SUM(duration)"],
            rows=[(165,)],
        )
    )

    assert view.result_table.isVisible() is False
    assert view.answer_label.text() == "Result: 165"


def test_ask_llama_unanswerable_sql_reply_says_no_sql_was_written(qtbot):
    view = AskLlamaView()
    qtbot.addWidget(view)
    view.show()
    qtbot.waitExposed(view)
    view.spinner = MagicMock()

    view.on_answered(
        AskLlamaResult(
            answer="I can't answer that from your log.",
            tool_name="sql",
            arguments={},
            sql=None,
            columns=[],
            rows=[],
        )
    )

    assert view.result_table.isVisible() is False
    assert "wrote no SQL" in view.diagnostic_label.text()


def test_ask_llama_table_column_titles_are_capitalized(qtbot):
    from src.ask_llama_view import _header_label

    assert _header_label("medium") == "Medium"
    assert _header_label("time_of_day") == "Time of day"
    assert _header_label("title") == "Title"
    assert _header_label("SUM(duration)") == "SUM(duration)"
    assert _header_label("count(*)") == "Count(*)"

    view = AskLlamaView()
    qtbot.addWidget(view)
    view.spinner = MagicMock()
    view.on_answered(
        AskLlamaResult(
            answer="2 rows:", tool_name="sql", arguments={}, sql="SELECT 1",
            columns=["time_of_day", "SUM(duration)"], rows=[("night", 90), ("morning", 30)],
        )
    )
    assert view.result_table.horizontalHeaderItem(0).text() == "Time of day"
    assert view.result_table.horizontalHeaderItem(1).text() == "SUM(duration)"


def test_tables_sit_inside_a_styled_frame_so_rounded_corners_are_not_cut_off(qtbot):
    from src.table_frame import TableFrame

    view = AskLlamaView()
    qtbot.addWidget(view)

    assert isinstance(view.table_frame, TableFrame)
    assert view.table_frame.objectName() == "tableFrame"
    assert view.result_table.parent() is view.table_frame
    assert view.result_table.verticalHeader().isVisible() is False
    assert view.table_frame.isVisible() is False  # hidden until there is a table


def test_ask_llama_a_failure_hides_the_previous_table(qtbot):
    view = AskLlamaView()
    qtbot.addWidget(view)
    view.show()
    qtbot.waitExposed(view)
    view.spinner = MagicMock()
    view.on_answered(
        AskLlamaResult(
            answer="2 rows:", tool_name="sql", arguments={}, sql="SELECT 1",
            columns=["a"], rows=[(1,), (2,)],
        )
    )
    assert view.result_table.isVisible() is True

    view.on_failed("The query the model wrote was blocked (not a SELECT statement).")

    assert view.result_table.isVisible() is False
    assert "blocked" in view.answer_label.text()
    assert view.mode_combo.isEnabled() is True


# ============================== ImmersionLogView ==============================


def test_immersion_log_header_text(qtbot, isolated_db):
    view = ImmersionLogView()
    qtbot.addWidget(view)

    assert view.header_label.text() == "Immersion Log"


def test_immersion_log_column_headers(qtbot, isolated_db):
    view = ImmersionLogView()
    qtbot.addWidget(view)

    headers = [
        view.table.horizontalHeaderItem(i).text()
        for i in range(view.table.columnCount())
    ]
    assert headers == ["Date", "Title", "Medium", "Duration (min)"]


def test_immersion_log_shows_rows_newest_first(qtbot, isolated_db):
    connection = database.get_connection()
    database.save_journal_entry(
        connection,
        "test",
        "2026-01-01",
        [{"title": "Old", "medium": "anime", "minutes": 30, "date": "2026-01-01"}],
    )
    database.save_journal_entry(
        connection,
        "test",
        "2026-06-01",
        [{"title": "New", "medium": "novel", "minutes": 60, "date": "2026-06-01"}],
    )
    connection.close()

    view = ImmersionLogView()
    qtbot.addWidget(view)

    assert view.table.rowCount() == 2
    assert view.table.item(0, 1).text() == "New"
    assert view.table.item(1, 1).text() == "Old"
    assert [view.table.item(0, c).text() for c in range(4)] == [
        "2026-06-01",
        "New",
        "Novel",
        "60",
    ]


def test_immersion_log_shows_untitled_placeholder_for_null_title(qtbot, isolated_db):
    connection = database.get_connection()
    database.save_journal_entry(
        connection,
        "test",
        "2026-01-01",
        [{"title": None, "medium": "anime", "minutes": 30, "date": "2026-01-01"}],
    )
    connection.close()

    view = ImmersionLogView()
    qtbot.addWidget(view)

    assert view.table.item(0, 1).text() == "(untitled)"


def test_immersion_log_title_tooltip_shows_the_full_title(qtbot, isolated_db):
    connection = database.get_connection()
    database.save_journal_entry(
        connection,
        "test",
        "2026-01-01",
        [
            {
                "title": "A Very Long Title That Might Get Cut Off",
                "medium": "anime",
                "minutes": 30,
                "date": "2026-01-01",
            }
        ],
    )
    connection.close()

    view = ImmersionLogView()
    qtbot.addWidget(view)

    assert view.table.item(0, 1).toolTip() == "A Very Long Title That Might Get Cut Off"


def test_immersion_log_null_title_has_no_tooltip(qtbot, isolated_db):
    connection = database.get_connection()
    database.save_journal_entry(
        connection,
        "test",
        "2026-01-01",
        [{"title": None, "medium": "anime", "minutes": 30, "date": "2026-01-01"}],
    )
    connection.close()

    view = ImmersionLogView()
    qtbot.addWidget(view)

    assert view.table.item(0, 1).toolTip() == ""


def test_immersion_log_table_is_not_editable(qtbot, isolated_db):
    view = ImmersionLogView()
    qtbot.addWidget(view)

    assert view.table.editTriggers() == QAbstractItemView.NoEditTriggers


def test_immersion_log_refresh_picks_up_new_entries(qtbot, isolated_db):
    view = ImmersionLogView()
    qtbot.addWidget(view)
    assert view.table.rowCount() == 0

    connection = database.get_connection()
    database.save_journal_entry(
        connection,
        "test",
        "2026-01-01",
        [{"title": "A", "medium": "anime", "minutes": 30, "date": "2026-01-01"}],
    )
    connection.close()

    view.refresh()

    assert view.table.rowCount() == 1


# ================================= MainWindow =================================


def test_main_window_has_tabs_in_order(qtbot):
    with (
        patch("src.statistics_view.database.get_connection"),
        patch("src.immersion_log_view.database.get_connection"),
    ):
        window = MainWindow()
    qtbot.addWidget(window)

    labels = [window.tabs.tabText(i) for i in range(window.tabs.count())]
    assert labels == ["Journal", "Statistics", "Ask Llama", "Immersion Log"]


def test_main_window_tab_bar_does_not_expand_so_tabs_stay_left_aligned(qtbot):
    with (
        patch("src.statistics_view.database.get_connection"),
        patch("src.immersion_log_view.database.get_connection"),
    ):
        window = MainWindow()
    qtbot.addWidget(window)

    assert window.tabs.tabBar().expanding() is False


def test_switching_to_a_tab_with_refresh_calls_it(qtbot):
    with (
        patch("src.statistics_view.database.get_connection"),
        patch("src.immersion_log_view.database.get_connection"),
    ):
        window = MainWindow()
    qtbot.addWidget(window)

    log_tab = window.tabs.widget(3)
    log_tab.refresh = MagicMock()

    window.tabs.setCurrentIndex(3)

    log_tab.refresh.assert_called_once()


def test_switching_to_a_tab_without_refresh_does_not_raise(qtbot):
    with (
        patch("src.statistics_view.database.get_connection"),
        patch("src.immersion_log_view.database.get_connection"),
    ):
        window = MainWindow()
    qtbot.addWidget(window)

    window.tabs.setCurrentIndex(0)  # Journal has no refresh() method
