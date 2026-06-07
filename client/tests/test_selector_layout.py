from __future__ import annotations

from PySide6.QtCore import QPoint, QRect, QSize
from PySide6.QtWidgets import QApplication

from client.app.screenshot.selector import (
    SelectionOverlay,
    calculate_mask_rects,
    place_size_label_rect,
    place_toolbar_rect,
)


def test_calculate_mask_rects_only_covers_area_outside_selection():
    rects = calculate_mask_rects(QRect(0, 0, 100, 100), QRect(20, 10, 40, 30))

    assert rects == [
        QRect(0, 0, 100, 10),
        QRect(0, 40, 100, 60),
        QRect(0, 10, 20, 30),
        QRect(60, 10, 40, 30),
    ]


def test_place_toolbar_rect_prefers_below_selection_when_space_allows():
    toolbar = place_toolbar_rect(
        bounds=QRect(0, 0, 200, 160),
        selection=QRect(40, 20, 80, 50),
        toolbar_size=QSize(120, 44),
        margin=12,
    )

    assert toolbar == QRect(20, 82, 120, 44)


def test_place_toolbar_rect_moves_above_selection_when_below_would_overflow():
    toolbar = place_toolbar_rect(
        bounds=QRect(0, 0, 200, 160),
        selection=QRect(40, 100, 80, 50),
        toolbar_size=QSize(120, 44),
        margin=12,
    )

    assert toolbar == QRect(20, 44, 120, 44)


def test_place_toolbar_rect_clamps_to_screen_edges():
    toolbar = place_toolbar_rect(
        bounds=QRect(0, 0, 200, 160),
        selection=QRect(0, 20, 30, 50),
        toolbar_size=QSize(120, 44),
        margin=12,
    )

    assert toolbar == QRect(0, 82, 120, 44)


def test_place_size_label_rect_prefers_above_selection():
    label = place_size_label_rect(
        bounds=QRect(0, 0, 200, 160),
        selection=QRect(40, 30, 80, 50),
        label_size=QSize(64, 20),
        margin=6,
    )

    assert label == QRect(40, 4, 64, 20)


def test_place_size_label_rect_moves_inside_when_top_space_is_tight():
    label = place_size_label_rect(
        bounds=QRect(0, 0, 200, 160),
        selection=QRect(40, 8, 80, 50),
        label_size=QSize(64, 20),
        margin=6,
    )

    assert label == QRect(46, 14, 64, 20)


def test_toolbar_gap_is_detected_without_becoming_a_button_click():
    app = QApplication.instance() or QApplication([])
    overlay = SelectionOverlay(QRect(0, 0, 200, 160))

    try:
        selection = QRect(40, 20, 80, 50)
        overlay._set_selection_rect(selection)
        toolbar = overlay._toolbar_rect(selection)
        assert toolbar is not None

        gap = QPoint(toolbar.x() + 48, toolbar.center().y())

        assert overlay._toolbar_action_at(gap) is None
        assert overlay._toolbar_contains(gap) is True
    finally:
        overlay.close()
        app.processEvents()
