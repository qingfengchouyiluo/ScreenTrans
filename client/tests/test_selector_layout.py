from __future__ import annotations

from PySide6.QtCore import QEvent, QPoint, QPointF, QRect, QSize, Qt
from PySide6.QtGui import QContextMenuEvent, QImage, QKeyEvent, QMouseEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from client.app.screenshot.annotation import ScreenshotAnnotation
from client.app.screenshot.capture import ScreenRegion
from client.app.screenshot.selection import ScreenshotSelection
from client.app.screenshot.selector import (
    SelectionOverlay,
    SelectionMode,
    WindowSuggestionCandidate,
    choose_window_region_at_point,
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


def test_annotation_toolbar_exposes_basic_tools_colors_and_capture_actions():
    app = QApplication.instance() or QApplication([])
    overlay = SelectionOverlay(QRect(0, 0, 460, 260))

    try:
        selection = QRect(40, 30, 220, 90)
        overlay._set_selection_rect(selection)
        toolbar = overlay._toolbar_rect(selection)
        assert toolbar is not None

        actions = [action for action, _button in overlay._toolbar_buttons(toolbar)]

        assert actions == [
            "rectangle",
            "ellipse",
            "arrow",
            "pen",
            "mosaic",
            "color_green",
            "color_red",
            "color_yellow",
            "color_blue",
            "width_thin",
            "width_medium",
            "width_thick",
            "undo",
            "save",
            "cancel",
            "confirm",
        ]
        assert "text" not in actions
    finally:
        overlay.close()
        app.processEvents()


def test_rectangle_annotation_is_emitted_with_selected_color():
    app = QApplication.instance() or QApplication([])
    overlay = SelectionOverlay(
        QRect(0, 0, 460, 260),
        suggestion_provider=FakeSuggestionProvider(None),
    )
    selected: list[ScreenshotSelection] = []
    overlay.region_selected.connect(selected.append)

    try:
        overlay.mousePressEvent(
            _mouse_button_event(QEvent.Type.MouseButtonPress, QPoint(20, 30))
        )
        overlay.mouseMoveEvent(
            _mouse_move_event(local=QPoint(260, 150), global_pos=QPoint(260, 150))
        )
        overlay.mouseReleaseEvent(
            _mouse_button_event(QEvent.Type.MouseButtonRelease, QPoint(260, 150))
        )
        selection = overlay._selection_rect()
        assert selection == QRect(20, 30, 240, 120)
        toolbar = overlay._toolbar_rect(selection)
        assert toolbar is not None
        buttons = dict(overlay._toolbar_buttons(toolbar))

        overlay.mousePressEvent(
            _mouse_button_event(
                QEvent.Type.MouseButtonPress,
                buttons["color_red"].center(),
            )
        )
        overlay.mousePressEvent(
            _mouse_button_event(
                QEvent.Type.MouseButtonPress,
                buttons["rectangle"].center(),
            )
        )
        overlay.mousePressEvent(
            _mouse_button_event(QEvent.Type.MouseButtonPress, QPoint(50, 60))
        )
        overlay.mouseMoveEvent(
            _mouse_move_event(local=QPoint(170, 110), global_pos=QPoint(170, 110))
        )
        overlay.mouseReleaseEvent(
            _mouse_button_event(QEvent.Type.MouseButtonRelease, QPoint(170, 110))
        )
        overlay.mousePressEvent(
            _mouse_button_event(
                QEvent.Type.MouseButtonPress,
                buttons["confirm"].center(),
            )
        )
        QTest.qWait(120)

        assert selected == [
            ScreenshotSelection(
                region=ScreenRegion(x=20, y=30, width=240, height=120),
                annotations=(
                    ScreenshotAnnotation(
                        kind="rectangle",
                        points=((30, 30), (150, 80)),
                        color=(245, 72, 72),
                    ),
                ),
            )
        ]
    finally:
        overlay.close()
        app.processEvents()


def test_annotation_width_toolbar_changes_emitted_annotation_width():
    app = QApplication.instance() or QApplication([])
    overlay = SelectionOverlay(
        QRect(0, 0, 520, 280),
        suggestion_provider=FakeSuggestionProvider(None),
    )
    selected: list[ScreenshotSelection] = []
    overlay.region_selected.connect(selected.append)

    try:
        overlay.mousePressEvent(
            _mouse_button_event(QEvent.Type.MouseButtonPress, QPoint(20, 30))
        )
        overlay.mouseMoveEvent(
            _mouse_move_event(local=QPoint(260, 150), global_pos=QPoint(260, 150))
        )
        overlay.mouseReleaseEvent(
            _mouse_button_event(QEvent.Type.MouseButtonRelease, QPoint(260, 150))
        )
        selection = overlay._selection_rect()
        assert selection == QRect(20, 30, 240, 120)
        toolbar = overlay._toolbar_rect(selection)
        assert toolbar is not None
        buttons = dict(overlay._toolbar_buttons(toolbar))

        overlay.mousePressEvent(
            _mouse_button_event(
                QEvent.Type.MouseButtonPress,
                buttons["width_thick"].center(),
            )
        )
        overlay.mousePressEvent(
            _mouse_button_event(
                QEvent.Type.MouseButtonPress,
                buttons["rectangle"].center(),
            )
        )
        overlay.mousePressEvent(
            _mouse_button_event(QEvent.Type.MouseButtonPress, QPoint(50, 60))
        )
        overlay.mouseMoveEvent(
            _mouse_move_event(local=QPoint(170, 110), global_pos=QPoint(170, 110))
        )
        overlay.mouseReleaseEvent(
            _mouse_button_event(QEvent.Type.MouseButtonRelease, QPoint(170, 110))
        )
        overlay.mousePressEvent(
            _mouse_button_event(
                QEvent.Type.MouseButtonPress,
                buttons["confirm"].center(),
            )
        )
        QTest.qWait(120)

        assert selected == [
            ScreenshotSelection(
                region=ScreenRegion(x=20, y=30, width=240, height=120),
                annotations=(
                    ScreenshotAnnotation(
                        kind="rectangle",
                        points=((30, 30), (150, 80)),
                        width=7,
                    ),
                ),
            )
        ]
    finally:
        overlay.close()
        app.processEvents()


def test_mosaic_annotation_is_emitted_as_brush_stroke_from_toolbar():
    app = QApplication.instance() or QApplication([])
    overlay = SelectionOverlay(
        QRect(0, 0, 520, 280),
        suggestion_provider=FakeSuggestionProvider(None),
    )
    selected: list[ScreenshotSelection] = []
    overlay.region_selected.connect(selected.append)

    try:
        overlay.mousePressEvent(
            _mouse_button_event(QEvent.Type.MouseButtonPress, QPoint(20, 30))
        )
        overlay.mouseMoveEvent(
            _mouse_move_event(local=QPoint(260, 150), global_pos=QPoint(260, 150))
        )
        overlay.mouseReleaseEvent(
            _mouse_button_event(QEvent.Type.MouseButtonRelease, QPoint(260, 150))
        )
        selection = overlay._selection_rect()
        assert selection == QRect(20, 30, 240, 120)
        toolbar = overlay._toolbar_rect(selection)
        assert toolbar is not None
        buttons = dict(overlay._toolbar_buttons(toolbar))

        overlay.mousePressEvent(
            _mouse_button_event(
                QEvent.Type.MouseButtonPress,
                buttons["mosaic"].center(),
            )
        )
        overlay.mousePressEvent(
            _mouse_button_event(QEvent.Type.MouseButtonPress, QPoint(50, 60))
        )
        overlay.mouseMoveEvent(
            _mouse_move_event(local=QPoint(90, 75), global_pos=QPoint(90, 75))
        )
        overlay.mouseMoveEvent(
            _mouse_move_event(local=QPoint(130, 95), global_pos=QPoint(130, 95))
        )
        overlay.mouseMoveEvent(
            _mouse_move_event(local=QPoint(170, 110), global_pos=QPoint(170, 110))
        )
        overlay.mouseReleaseEvent(
            _mouse_button_event(QEvent.Type.MouseButtonRelease, QPoint(170, 110))
        )
        overlay.mousePressEvent(
            _mouse_button_event(
                QEvent.Type.MouseButtonPress,
                buttons["confirm"].center(),
            )
        )
        QTest.qWait(120)

        assert selected == [
            ScreenshotSelection(
                region=ScreenRegion(x=20, y=30, width=240, height=120),
                annotations=(
                    ScreenshotAnnotation(
                        kind="mosaic",
                        points=((30, 30), (70, 45), (110, 65), (150, 80)),
                    ),
                ),
            )
        ]
    finally:
        overlay.close()
        app.processEvents()


def test_save_toolbar_button_confirms_selection_with_save_request():
    app = QApplication.instance() or QApplication([])
    overlay = SelectionOverlay(
        QRect(0, 0, 460, 260),
        suggestion_provider=FakeSuggestionProvider(None),
    )
    selected: list[ScreenshotSelection] = []
    overlay.region_selected.connect(selected.append)

    try:
        overlay.mousePressEvent(
            _mouse_button_event(QEvent.Type.MouseButtonPress, QPoint(20, 30))
        )
        overlay.mouseMoveEvent(
            _mouse_move_event(local=QPoint(260, 150), global_pos=QPoint(260, 150))
        )
        overlay.mouseReleaseEvent(
            _mouse_button_event(QEvent.Type.MouseButtonRelease, QPoint(260, 150))
        )
        selection = overlay._selection_rect()
        assert selection == QRect(20, 30, 240, 120)
        toolbar = overlay._toolbar_rect(selection)
        assert toolbar is not None
        buttons = dict(overlay._toolbar_buttons(toolbar))

        overlay.mousePressEvent(
            _mouse_button_event(
                QEvent.Type.MouseButtonPress,
                buttons["save"].center(),
            )
        )
        QTest.qWait(120)

        assert selected == [
            ScreenshotSelection(
                region=ScreenRegion(x=20, y=30, width=240, height=120),
                save_requested=True,
            )
        ]
    finally:
        overlay.close()
        app.processEvents()


def test_right_click_undoes_latest_annotation_without_cancelling_selection():
    app = QApplication.instance() or QApplication([])
    overlay = SelectionOverlay(
        QRect(0, 0, 460, 260),
        suggestion_provider=FakeSuggestionProvider(None),
    )
    selected: list[object] = []
    cancelled: list[bool] = []
    overlay.region_selected.connect(selected.append)
    overlay.selection_cancelled.connect(lambda: cancelled.append(True))

    try:
        overlay.mousePressEvent(
            _mouse_button_event(QEvent.Type.MouseButtonPress, QPoint(20, 30))
        )
        overlay.mouseMoveEvent(
            _mouse_move_event(local=QPoint(260, 150), global_pos=QPoint(260, 150))
        )
        overlay.mouseReleaseEvent(
            _mouse_button_event(QEvent.Type.MouseButtonRelease, QPoint(260, 150))
        )
        selection = overlay._selection_rect()
        assert selection == QRect(20, 30, 240, 120)
        toolbar = overlay._toolbar_rect(selection)
        assert toolbar is not None
        buttons = dict(overlay._toolbar_buttons(toolbar))

        overlay.mousePressEvent(
            _mouse_button_event(
                QEvent.Type.MouseButtonPress,
                buttons["rectangle"].center(),
            )
        )
        overlay.mousePressEvent(
            _mouse_button_event(QEvent.Type.MouseButtonPress, QPoint(50, 60))
        )
        overlay.mouseMoveEvent(
            _mouse_move_event(local=QPoint(170, 110), global_pos=QPoint(170, 110))
        )
        overlay.mouseReleaseEvent(
            _mouse_button_event(QEvent.Type.MouseButtonRelease, QPoint(170, 110))
        )
        assert len(overlay._annotations) == 1

        overlay.mousePressEvent(
            _mouse_button_event(
                QEvent.Type.MouseButtonPress,
                QPoint(80, 80),
                button=Qt.MouseButton.RightButton,
            )
        )
        context_event = QContextMenuEvent(
            QContextMenuEvent.Reason.Mouse,
            QPoint(80, 80),
            QPoint(80, 80),
        )
        overlay.contextMenuEvent(context_event)

        assert overlay._annotations == []
        assert overlay._mode is SelectionMode.SELECTED
        assert cancelled == []
        assert context_event.isAccepted()

        overlay.mousePressEvent(
            _mouse_button_event(
                QEvent.Type.MouseButtonPress,
                buttons["confirm"].center(),
            )
        )
        QTest.qWait(120)

        assert selected == [ScreenRegion(x=20, y=30, width=240, height=120)]
    finally:
        overlay.close()
        app.processEvents()


def test_right_click_still_cancels_selected_region_when_there_is_no_annotation():
    app = QApplication.instance() or QApplication([])
    overlay = SelectionOverlay(
        QRect(0, 0, 460, 260),
        suggestion_provider=FakeSuggestionProvider(None),
    )
    cancelled: list[bool] = []
    overlay.selection_cancelled.connect(lambda: cancelled.append(True))

    try:
        overlay.mousePressEvent(
            _mouse_button_event(QEvent.Type.MouseButtonPress, QPoint(20, 30))
        )
        overlay.mouseMoveEvent(
            _mouse_move_event(local=QPoint(260, 150), global_pos=QPoint(260, 150))
        )
        overlay.mouseReleaseEvent(
            _mouse_button_event(QEvent.Type.MouseButtonRelease, QPoint(260, 150))
        )

        overlay.mousePressEvent(
            _mouse_button_event(
                QEvent.Type.MouseButtonPress,
                QPoint(80, 80),
                button=Qt.MouseButton.RightButton,
            )
        )

        assert cancelled == [True]
    finally:
        overlay.close()
        app.processEvents()


def test_undo_toolbar_button_removes_latest_annotation_only():
    app = QApplication.instance() or QApplication([])
    overlay = SelectionOverlay(
        QRect(0, 0, 460, 260),
        suggestion_provider=FakeSuggestionProvider(None),
    )
    selected: list[object] = []
    overlay.region_selected.connect(selected.append)

    try:
        overlay.mousePressEvent(
            _mouse_button_event(QEvent.Type.MouseButtonPress, QPoint(20, 30))
        )
        overlay.mouseMoveEvent(
            _mouse_move_event(local=QPoint(260, 150), global_pos=QPoint(260, 150))
        )
        overlay.mouseReleaseEvent(
            _mouse_button_event(QEvent.Type.MouseButtonRelease, QPoint(260, 150))
        )
        selection = overlay._selection_rect()
        assert selection == QRect(20, 30, 240, 120)
        toolbar = overlay._toolbar_rect(selection)
        assert toolbar is not None
        buttons = dict(overlay._toolbar_buttons(toolbar))

        overlay.mousePressEvent(
            _mouse_button_event(
                QEvent.Type.MouseButtonPress,
                buttons["rectangle"].center(),
            )
        )
        overlay.mousePressEvent(
            _mouse_button_event(QEvent.Type.MouseButtonPress, QPoint(50, 60))
        )
        overlay.mouseMoveEvent(
            _mouse_move_event(local=QPoint(150, 100), global_pos=QPoint(150, 100))
        )
        overlay.mouseReleaseEvent(
            _mouse_button_event(QEvent.Type.MouseButtonRelease, QPoint(150, 100))
        )
        overlay.mousePressEvent(
            _mouse_button_event(QEvent.Type.MouseButtonPress, QPoint(70, 80))
        )
        overlay.mouseMoveEvent(
            _mouse_move_event(local=QPoint(190, 130), global_pos=QPoint(190, 130))
        )
        overlay.mouseReleaseEvent(
            _mouse_button_event(QEvent.Type.MouseButtonRelease, QPoint(190, 130))
        )
        assert len(overlay._annotations) == 2

        overlay.mousePressEvent(
            _mouse_button_event(
                QEvent.Type.MouseButtonPress,
                buttons["undo"].center(),
            )
        )

        assert overlay._mode is SelectionMode.SELECTED
        assert overlay._annotations == [
            ScreenshotAnnotation(
                kind="rectangle",
                points=((30, 30), (130, 70)),
            )
        ]

        overlay.mousePressEvent(
            _mouse_button_event(
                QEvent.Type.MouseButtonPress,
                buttons["confirm"].center(),
            )
        )
        QTest.qWait(120)

        assert selected == [
            ScreenshotSelection(
                region=ScreenRegion(x=20, y=30, width=240, height=120),
                annotations=(
                    ScreenshotAnnotation(
                        kind="rectangle",
                        points=((30, 30), (130, 70)),
                    ),
                ),
            )
        ]
    finally:
        overlay.close()
        app.processEvents()


def test_ctrl_z_undoes_latest_annotation_without_cancelling_selection():
    app = QApplication.instance() or QApplication([])
    overlay = SelectionOverlay(
        QRect(0, 0, 460, 260),
        suggestion_provider=FakeSuggestionProvider(None),
    )
    cancelled: list[bool] = []
    overlay.selection_cancelled.connect(lambda: cancelled.append(True))

    try:
        overlay.mousePressEvent(
            _mouse_button_event(QEvent.Type.MouseButtonPress, QPoint(20, 30))
        )
        overlay.mouseMoveEvent(
            _mouse_move_event(local=QPoint(260, 150), global_pos=QPoint(260, 150))
        )
        overlay.mouseReleaseEvent(
            _mouse_button_event(QEvent.Type.MouseButtonRelease, QPoint(260, 150))
        )
        selection = overlay._selection_rect()
        assert selection == QRect(20, 30, 240, 120)
        toolbar = overlay._toolbar_rect(selection)
        assert toolbar is not None
        buttons = dict(overlay._toolbar_buttons(toolbar))

        overlay.mousePressEvent(
            _mouse_button_event(
                QEvent.Type.MouseButtonPress,
                buttons["rectangle"].center(),
            )
        )
        overlay.mousePressEvent(
            _mouse_button_event(QEvent.Type.MouseButtonPress, QPoint(50, 60))
        )
        overlay.mouseMoveEvent(
            _mouse_move_event(local=QPoint(150, 100), global_pos=QPoint(150, 100))
        )
        overlay.mouseReleaseEvent(
            _mouse_button_event(QEvent.Type.MouseButtonRelease, QPoint(150, 100))
        )
        assert len(overlay._annotations) == 1

        overlay.keyPressEvent(
            QKeyEvent(
                QEvent.Type.KeyPress,
                Qt.Key.Key_Z,
                Qt.KeyboardModifier.ControlModifier,
            )
        )

        assert overlay._annotations == []
        assert overlay._mode is SelectionMode.SELECTED
        assert cancelled == []
    finally:
        overlay.close()
        app.processEvents()


def test_choose_window_region_at_point_prefers_smallest_containing_candidate():
    region = choose_window_region_at_point(
        point=QPoint(70, 80),
        candidates=[
            WindowSuggestionCandidate(
                native_id=1,
                region=ScreenRegion(x=0, y=0, width=300, height=240),
                visible=True,
                iconic=False,
                tool_window=False,
                process_id=101,
                class_name="Chrome_WidgetWin_1",
                title="Chrome",
                root_native_id=1,
            ),
            WindowSuggestionCandidate(
                native_id=2,
                region=ScreenRegion(x=50, y=60, width=120, height=90),
                visible=True,
                iconic=False,
                tool_window=False,
                process_id=102,
                class_name="Notepad",
                title="Notepad",
                root_native_id=1,
            ),
        ],
        bounds=QRect(0, 0, 400, 300),
        ignored_native_ids=set(),
        ignored_process_ids=set(),
    )

    assert region == ScreenRegion(x=50, y=60, width=120, height=90)


def test_choose_window_region_at_point_does_not_pick_smaller_window_behind_topmost():
    region = choose_window_region_at_point(
        point=QPoint(70, 80),
        candidates=[
            WindowSuggestionCandidate(
                native_id=1,
                region=ScreenRegion(x=0, y=0, width=300, height=240),
                visible=True,
                iconic=False,
                tool_window=False,
                process_id=101,
                class_name="Chrome_WidgetWin_1",
                title="Chrome",
                root_native_id=1,
            ),
            WindowSuggestionCandidate(
                native_id=2,
                region=ScreenRegion(x=50, y=60, width=120, height=90),
                visible=True,
                iconic=False,
                tool_window=False,
                process_id=102,
                class_name="Notepad",
                title="Notepad",
                root_native_id=2,
            ),
        ],
        bounds=QRect(0, 0, 400, 300),
        ignored_native_ids=set(),
        ignored_process_ids=set(),
    )

    assert region == ScreenRegion(x=0, y=0, width=300, height=240)


def test_choose_window_region_at_point_allows_empty_title_child_candidates():
    region = choose_window_region_at_point(
        point=QPoint(80, 90),
        candidates=[
            WindowSuggestionCandidate(
                native_id=1,
                region=ScreenRegion(x=0, y=0, width=300, height=240),
                visible=True,
                iconic=False,
                tool_window=False,
                process_id=101,
                class_name="Chrome_WidgetWin_1",
                title="Chrome",
                root_native_id=1,
            ),
            WindowSuggestionCandidate(
                native_id=3,
                region=ScreenRegion(x=40, y=50, width=180, height=130),
                visible=True,
                iconic=False,
                tool_window=False,
                process_id=101,
                class_name="Chrome_RenderWidgetHostHWND",
                title="",
                root_native_id=1,
                title_required=False,
            ),
        ],
        bounds=QRect(0, 0, 400, 300),
        ignored_native_ids=set(),
        ignored_process_ids=set(),
    )

    assert region == ScreenRegion(x=40, y=50, width=180, height=130)


def test_choose_window_region_at_point_ignores_children_when_root_is_not_captureable():
    region = choose_window_region_at_point(
        point=QPoint(80, 90),
        candidates=[
            WindowSuggestionCandidate(
                native_id=1,
                region=ScreenRegion(x=0, y=0, width=300, height=240),
                visible=True,
                iconic=False,
                tool_window=False,
                process_id=101,
                class_name="TransparentOverlay",
                title="",
                root_native_id=1,
            ),
            WindowSuggestionCandidate(
                native_id=3,
                region=ScreenRegion(x=40, y=50, width=180, height=130),
                visible=True,
                iconic=False,
                tool_window=False,
                process_id=101,
                class_name="ChildOverlay",
                title="",
                root_native_id=1,
                title_required=False,
            ),
            WindowSuggestionCandidate(
                native_id=4,
                region=ScreenRegion(x=50, y=60, width=170, height=120),
                visible=True,
                iconic=False,
                tool_window=False,
                process_id=102,
                class_name="Chrome_WidgetWin_1",
                title="Chrome",
                root_native_id=4,
            ),
        ],
        bounds=QRect(0, 0, 400, 300),
        ignored_native_ids=set(),
        ignored_process_ids=set(),
    )

    assert region == ScreenRegion(x=50, y=60, width=170, height=120)


def test_overlay_hover_can_shrink_suggestion_when_pointer_moves_to_smaller_region():
    app = QApplication.instance() or QApplication([])
    provider = SequenceSuggestionProvider(
        [
            ScreenRegion(x=0, y=0, width=300, height=220),
            ScreenRegion(x=50, y=60, width=120, height=90),
        ]
    )
    overlay = SelectionOverlay(
        QRect(0, 0, 360, 260),
        suggestion_provider=provider,
    )

    try:
        overlay.mouseMoveEvent(
            _mouse_move_event(local=QPoint(20, 20), global_pos=QPoint(20, 20))
        )
        assert overlay._suggested_rect == QRect(0, 0, 300, 220)

        overlay.mouseMoveEvent(
            _mouse_move_event(local=QPoint(70, 80), global_pos=QPoint(70, 80))
        )
        assert overlay._suggested_rect == QRect(50, 60, 120, 90)
    finally:
        overlay.close()
        app.processEvents()


def test_choose_window_region_at_point_ignores_overlay_and_non_capture_windows():
    region = choose_window_region_at_point(
        point=QPoint(70, 80),
        candidates=[
            WindowSuggestionCandidate(
                native_id=10,
                region=ScreenRegion(x=0, y=0, width=400, height=300),
                visible=True,
                iconic=False,
                tool_window=False,
                process_id=1000,
                class_name="ScreenTransOverlay",
                title="Select screenshot region",
            ),
            WindowSuggestionCandidate(
                native_id=11,
                region=ScreenRegion(x=40, y=50, width=120, height=90),
                visible=False,
                iconic=False,
                tool_window=False,
                process_id=101,
                class_name="HiddenWindow",
                title="Hidden",
            ),
            WindowSuggestionCandidate(
                native_id=12,
                region=ScreenRegion(x=45, y=55, width=120, height=90),
                visible=True,
                iconic=True,
                tool_window=False,
                process_id=102,
                class_name="MinimizedWindow",
                title="Minimized",
            ),
            WindowSuggestionCandidate(
                native_id=13,
                region=ScreenRegion(x=50, y=60, width=120, height=90),
                visible=True,
                iconic=False,
                tool_window=True,
                process_id=103,
                class_name="ToolWindow",
                title="Tool",
            ),
            WindowSuggestionCandidate(
                native_id=14,
                region=ScreenRegion(x=60, y=70, width=120, height=90),
                visible=True,
                iconic=False,
                tool_window=False,
                process_id=104,
                class_name="TargetWindow",
                title="Target",
            ),
        ],
        bounds=QRect(0, 0, 400, 300),
        ignored_native_ids={10},
        ignored_process_ids=set(),
    )

    assert region == ScreenRegion(x=60, y=70, width=120, height=90)


def test_choose_window_region_at_point_clamps_candidate_to_overlay_bounds():
    region = choose_window_region_at_point(
        point=QPoint(10, 20),
        candidates=[
            WindowSuggestionCandidate(
                native_id=1,
                region=ScreenRegion(x=-20, y=10, width=160, height=120),
                visible=True,
                iconic=False,
                tool_window=False,
                process_id=101,
                class_name="Chrome_WidgetWin_1",
                title="Chrome",
            ),
        ],
        bounds=QRect(0, 0, 100, 100),
        ignored_native_ids=set(),
        ignored_process_ids=set(),
    )

    assert region == ScreenRegion(x=0, y=10, width=100, height=90)


def test_choose_window_region_at_point_ignores_current_process_and_shell_windows():
    region = choose_window_region_at_point(
        point=QPoint(70, 80),
        candidates=[
            WindowSuggestionCandidate(
                native_id=1,
                region=ScreenRegion(x=0, y=0, width=400, height=300),
                visible=True,
                iconic=False,
                tool_window=False,
                process_id=999,
                class_name="Qt5152QWindowIcon",
                title="Select screenshot region",
            ),
            WindowSuggestionCandidate(
                native_id=2,
                region=ScreenRegion(x=0, y=0, width=400, height=300),
                visible=True,
                iconic=False,
                tool_window=False,
                process_id=4,
                class_name="Progman",
                title="Program Manager",
            ),
            WindowSuggestionCandidate(
                native_id=3,
                region=ScreenRegion(x=5, y=10, width=390, height=280),
                visible=True,
                iconic=False,
                tool_window=False,
                process_id=201,
                class_name="TransparentOverlay",
                title="",
            ),
            WindowSuggestionCandidate(
                native_id=4,
                region=ScreenRegion(x=30, y=40, width=160, height=120),
                visible=True,
                iconic=False,
                tool_window=False,
                process_id=200,
                class_name="Chrome_WidgetWin_1",
                title="Chrome",
            ),
        ],
        bounds=QRect(0, 0, 400, 300),
        ignored_native_ids=set(),
        ignored_process_ids={999},
    )

    assert region == ScreenRegion(x=30, y=40, width=160, height=120)


def test_overlay_hover_sets_suggested_selection_from_provider():
    app = QApplication.instance() or QApplication([])
    provider = FakeSuggestionProvider(ScreenRegion(x=20, y=30, width=100, height=80))
    overlay = SelectionOverlay(
        QRect(0, 0, 240, 180),
        suggestion_provider=provider,
    )

    try:
        overlay.mouseMoveEvent(
            _mouse_move_event(local=QPoint(25, 35), global_pos=QPoint(25, 35))
        )

        assert provider.calls == [(QPoint(25, 35), int(overlay.winId()))]
        assert overlay._suggested_rect == QRect(20, 30, 100, 80)
        assert overlay._selection_rect() is None
    finally:
        overlay.close()
        app.processEvents()


def test_manual_drag_overrides_hover_suggestion():
    app = QApplication.instance() or QApplication([])
    provider = FakeSuggestionProvider(ScreenRegion(x=20, y=30, width=100, height=80))
    overlay = SelectionOverlay(
        QRect(0, 0, 240, 180),
        suggestion_provider=provider,
    )

    try:
        overlay.mouseMoveEvent(
            _mouse_move_event(local=QPoint(25, 35), global_pos=QPoint(25, 35))
        )
        overlay.mousePressEvent(
            _mouse_button_event(QEvent.Type.MouseButtonPress, QPoint(5, 5))
        )
        overlay.mouseMoveEvent(
            _mouse_move_event(local=QPoint(60, 45), global_pos=QPoint(60, 45))
        )
        overlay.mouseReleaseEvent(
            _mouse_button_event(QEvent.Type.MouseButtonRelease, QPoint(60, 45))
        )

        assert overlay._suggested_rect is None
        assert overlay._selection_rect() == QRect(5, 5, 55, 40)
    finally:
        overlay.close()
        app.processEvents()


def test_enter_selects_suggested_selection_then_second_enter_confirms():
    app = QApplication.instance() or QApplication([])
    provider = FakeSuggestionProvider(ScreenRegion(x=20, y=30, width=100, height=80))
    overlay = SelectionOverlay(
        QRect(0, 0, 240, 180),
        suggestion_provider=provider,
    )
    selected: list[ScreenRegion] = []
    overlay.region_selected.connect(selected.append)

    try:
        overlay.mouseMoveEvent(
            _mouse_move_event(local=QPoint(25, 35), global_pos=QPoint(25, 35))
        )
        overlay.keyPressEvent(
            QKeyEvent(
                QEvent.Type.KeyPress,
                Qt.Key.Key_Return,
                Qt.KeyboardModifier.NoModifier,
            )
        )

        assert selected == []
        assert overlay._mode is SelectionMode.SELECTED
        assert overlay._selection_rect() == QRect(20, 30, 100, 80)
        assert overlay._suggested_rect is None

        QTest.qWait(120)
        assert selected == []

        overlay.keyPressEvent(
            QKeyEvent(
                QEvent.Type.KeyPress,
                Qt.Key.Key_Return,
                Qt.KeyboardModifier.NoModifier,
            )
        )
        QTest.qWait(120)

        assert selected == [ScreenRegion(x=20, y=30, width=100, height=80)]
    finally:
        overlay.close()
        app.processEvents()


def test_single_click_inside_suggestion_selects_without_capturing_immediately():
    app = QApplication.instance() or QApplication([])
    provider = FakeSuggestionProvider(ScreenRegion(x=20, y=30, width=100, height=80))
    overlay = SelectionOverlay(
        QRect(0, 0, 240, 180),
        suggestion_provider=provider,
    )
    selected: list[ScreenRegion] = []
    overlay.region_selected.connect(selected.append)

    try:
        overlay.mouseMoveEvent(
            _mouse_move_event(local=QPoint(25, 35), global_pos=QPoint(25, 35))
        )
        overlay.mousePressEvent(
            _mouse_button_event(QEvent.Type.MouseButtonPress, QPoint(50, 60))
        )
        overlay.mouseReleaseEvent(
            _mouse_button_event(QEvent.Type.MouseButtonRelease, QPoint(50, 60))
        )

        assert selected == []
        assert overlay._mode is SelectionMode.SELECTED
        assert overlay._selection_rect() == QRect(20, 30, 100, 80)
        assert overlay._suggested_rect is None
        QTest.qWait(120)
        assert selected == []
    finally:
        overlay.close()
        app.processEvents()


def test_suggestion_interior_is_not_fully_transparent_for_window_hit_testing():
    app = QApplication.instance() or QApplication([])
    overlay = SelectionOverlay(
        QRect(0, 0, 240, 180),
        suggestion_provider=FakeSuggestionProvider(None),
    )

    try:
        overlay._suggested_rect = QRect(20, 30, 100, 80)
        image = QImage(240, 180, QImage.Format.Format_ARGB32_Premultiplied)
        image.fill(Qt.GlobalColor.transparent)

        overlay.render(image)

        center_color = image.pixelColor(QPoint(50, 60))
        assert 0 < center_color.alpha() <= 3
    finally:
        overlay.close()
        app.processEvents()


def test_drag_from_suggestion_area_still_creates_manual_selection():
    app = QApplication.instance() or QApplication([])
    provider = FakeSuggestionProvider(ScreenRegion(x=20, y=30, width=100, height=80))
    overlay = SelectionOverlay(
        QRect(0, 0, 240, 180),
        suggestion_provider=provider,
    )
    selected: list[ScreenRegion] = []
    overlay.region_selected.connect(selected.append)

    try:
        overlay.mouseMoveEvent(
            _mouse_move_event(local=QPoint(25, 35), global_pos=QPoint(25, 35))
        )
        overlay.mousePressEvent(
            _mouse_button_event(QEvent.Type.MouseButtonPress, QPoint(50, 60))
        )
        overlay.mouseMoveEvent(
            _mouse_move_event(local=QPoint(110, 130), global_pos=QPoint(110, 130))
        )
        overlay.mouseReleaseEvent(
            _mouse_button_event(QEvent.Type.MouseButtonRelease, QPoint(110, 130))
        )

        assert selected == []
        assert overlay._suggested_rect is None
        assert overlay._selection_rect() == QRect(50, 60, 60, 70)
    finally:
        overlay.close()
        app.processEvents()


def test_manual_drag_selection_waits_for_enter_before_capturing():
    app = QApplication.instance() or QApplication([])
    overlay = SelectionOverlay(
        QRect(0, 0, 240, 180),
        suggestion_provider=FakeSuggestionProvider(None),
    )
    selected: list[ScreenRegion] = []
    overlay.region_selected.connect(selected.append)

    try:
        overlay.mousePressEvent(
            _mouse_button_event(QEvent.Type.MouseButtonPress, QPoint(20, 30))
        )
        overlay.mouseMoveEvent(
            _mouse_move_event(local=QPoint(120, 90), global_pos=QPoint(120, 90))
        )
        overlay.mouseReleaseEvent(
            _mouse_button_event(QEvent.Type.MouseButtonRelease, QPoint(120, 90))
        )

        assert selected == []
        assert overlay._mode is SelectionMode.SELECTED
        assert overlay._selection_rect() == QRect(20, 30, 100, 60)

        overlay.keyPressEvent(
            QKeyEvent(
                QEvent.Type.KeyPress,
                Qt.Key.Key_Return,
                Qt.KeyboardModifier.NoModifier,
            )
        )
        QTest.qWait(120)

        assert selected == [ScreenRegion(x=20, y=30, width=100, height=60)]
    finally:
        overlay.close()
        app.processEvents()


def test_confirm_toolbar_button_captures_selected_region():
    app = QApplication.instance() or QApplication([])
    overlay = SelectionOverlay(
        QRect(0, 0, 240, 180),
        suggestion_provider=FakeSuggestionProvider(None),
    )
    selected: list[ScreenRegion] = []
    overlay.region_selected.connect(selected.append)

    try:
        overlay.mousePressEvent(
            _mouse_button_event(QEvent.Type.MouseButtonPress, QPoint(20, 30))
        )
        overlay.mouseMoveEvent(
            _mouse_move_event(local=QPoint(120, 90), global_pos=QPoint(120, 90))
        )
        overlay.mouseReleaseEvent(
            _mouse_button_event(QEvent.Type.MouseButtonRelease, QPoint(120, 90))
        )
        selection = overlay._selection_rect()
        assert selection == QRect(20, 30, 100, 60)
        toolbar = overlay._toolbar_rect(selection)
        assert toolbar is not None
        buttons = dict(overlay._toolbar_buttons(toolbar))

        overlay.mousePressEvent(
            _mouse_button_event(
                QEvent.Type.MouseButtonPress,
                buttons["confirm"].center(),
            )
        )
        QTest.qWait(120)

        assert selected == [ScreenRegion(x=20, y=30, width=100, height=60)]
    finally:
        overlay.close()
        app.processEvents()


def test_cancel_toolbar_button_cancels_selected_region_without_capture():
    app = QApplication.instance() or QApplication([])
    overlay = SelectionOverlay(
        QRect(0, 0, 240, 180),
        suggestion_provider=FakeSuggestionProvider(None),
    )
    selected: list[ScreenRegion] = []
    cancelled: list[bool] = []
    overlay.region_selected.connect(selected.append)
    overlay.selection_cancelled.connect(lambda: cancelled.append(True))

    try:
        overlay.mousePressEvent(
            _mouse_button_event(QEvent.Type.MouseButtonPress, QPoint(20, 30))
        )
        overlay.mouseMoveEvent(
            _mouse_move_event(local=QPoint(120, 90), global_pos=QPoint(120, 90))
        )
        overlay.mouseReleaseEvent(
            _mouse_button_event(QEvent.Type.MouseButtonRelease, QPoint(120, 90))
        )
        selection = overlay._selection_rect()
        assert selection == QRect(20, 30, 100, 60)
        toolbar = overlay._toolbar_rect(selection)
        assert toolbar is not None
        buttons = dict(overlay._toolbar_buttons(toolbar))

        overlay.mousePressEvent(
            _mouse_button_event(
                QEvent.Type.MouseButtonPress,
                buttons["cancel"].center(),
            )
        )
        QTest.qWait(120)

        assert selected == []
        assert cancelled == [True]
    finally:
        overlay.close()
        app.processEvents()


def test_selected_suggestion_escape_cancels_without_capturing():
    app = QApplication.instance() or QApplication([])
    provider = FakeSuggestionProvider(ScreenRegion(x=20, y=30, width=100, height=80))
    overlay = SelectionOverlay(
        QRect(0, 0, 240, 180),
        suggestion_provider=provider,
    )
    selected: list[ScreenRegion] = []
    cancelled: list[bool] = []
    overlay.region_selected.connect(selected.append)
    overlay.selection_cancelled.connect(lambda: cancelled.append(True))

    try:
        overlay.mouseMoveEvent(
            _mouse_move_event(local=QPoint(25, 35), global_pos=QPoint(25, 35))
        )
        overlay.keyPressEvent(
            QKeyEvent(
                QEvent.Type.KeyPress,
                Qt.Key.Key_Return,
                Qt.KeyboardModifier.NoModifier,
            )
        )
        overlay.keyPressEvent(
            QKeyEvent(
                QEvent.Type.KeyPress,
                Qt.Key.Key_Escape,
                Qt.KeyboardModifier.NoModifier,
            )
        )

        assert selected == []
        assert cancelled == [True]
    finally:
        overlay.close()
        app.processEvents()


def test_escape_cancels_when_suggestion_is_visible():
    app = QApplication.instance() or QApplication([])
    provider = FakeSuggestionProvider(ScreenRegion(x=20, y=30, width=100, height=80))
    overlay = SelectionOverlay(
        QRect(0, 0, 240, 180),
        suggestion_provider=provider,
    )
    cancelled: list[bool] = []
    overlay.selection_cancelled.connect(lambda: cancelled.append(True))

    try:
        overlay.mouseMoveEvent(
            _mouse_move_event(local=QPoint(25, 35), global_pos=QPoint(25, 35))
        )
        overlay.keyPressEvent(
            QKeyEvent(
                QEvent.Type.KeyPress,
                Qt.Key.Key_Escape,
                Qt.KeyboardModifier.NoModifier,
            )
        )

        assert cancelled == [True]
    finally:
        overlay.close()
        app.processEvents()


def test_right_click_cancels_when_suggestion_is_visible():
    app = QApplication.instance() or QApplication([])
    provider = FakeSuggestionProvider(ScreenRegion(x=20, y=30, width=100, height=80))
    overlay = SelectionOverlay(
        QRect(0, 0, 240, 180),
        suggestion_provider=provider,
    )
    cancelled: list[bool] = []
    overlay.selection_cancelled.connect(lambda: cancelled.append(True))

    try:
        overlay.mouseMoveEvent(
            _mouse_move_event(local=QPoint(25, 35), global_pos=QPoint(25, 35))
        )
        overlay.mousePressEvent(
            _mouse_button_event(
                QEvent.Type.MouseButtonPress,
                QPoint(50, 60),
                button=Qt.MouseButton.RightButton,
            )
        )

        assert cancelled == [True]
    finally:
        overlay.close()
        app.processEvents()


def test_context_menu_event_cancels_without_opening_native_menu():
    app = QApplication.instance() or QApplication([])
    provider = FakeSuggestionProvider(ScreenRegion(x=20, y=30, width=100, height=80))
    overlay = SelectionOverlay(
        QRect(0, 0, 240, 180),
        suggestion_provider=provider,
    )
    cancelled: list[bool] = []
    overlay.selection_cancelled.connect(lambda: cancelled.append(True))

    try:
        overlay.mouseMoveEvent(
            _mouse_move_event(local=QPoint(25, 35), global_pos=QPoint(25, 35))
        )
        event = QContextMenuEvent(
            QContextMenuEvent.Reason.Mouse,
            QPoint(50, 60),
            QPoint(50, 60),
        )
        overlay.contextMenuEvent(event)

        assert cancelled == [True]
        assert event.isAccepted()
    finally:
        overlay.close()
        app.processEvents()


class FakeSuggestionProvider:
    def __init__(self, region: ScreenRegion | None) -> None:
        self.region = region
        self.calls: list[tuple[QPoint, int | None]] = []

    def suggest_region(
        self,
        global_pos: QPoint,
        ignored_native_window_id: int | None = None,
    ) -> ScreenRegion | None:
        self.calls.append((QPoint(global_pos), ignored_native_window_id))
        return self.region


class SequenceSuggestionProvider:
    def __init__(self, regions: list[ScreenRegion | None]) -> None:
        self.regions = list(regions)

    def suggest_region(
        self,
        global_pos: QPoint,
        ignored_native_window_id: int | None = None,
    ) -> ScreenRegion | None:
        if not self.regions:
            return None
        return self.regions.pop(0)


def _mouse_move_event(local: QPoint, global_pos: QPoint) -> QMouseEvent:
    return QMouseEvent(
        QEvent.Type.MouseMove,
        QPointF(local),
        QPointF(global_pos),
        Qt.MouseButton.NoButton,
        Qt.MouseButton.NoButton,
        Qt.KeyboardModifier.NoModifier,
    )


def _mouse_button_event(
    event_type: QEvent.Type,
    local: QPoint,
    button: Qt.MouseButton = Qt.MouseButton.LeftButton,
) -> QMouseEvent:
    return QMouseEvent(
        event_type,
        QPointF(local),
        QPointF(local),
        button,
        button,
        Qt.KeyboardModifier.NoModifier,
    )
