from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from enum import Enum
from math import atan2, cos, pi, sin, sqrt
import os
import sys
from typing import Protocol

from PySide6.QtCore import QPoint, QRect, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontMetrics,
    QKeyEvent,
    QMouseEvent,
    QPainter,
    QPen,
    QPolygon,
)
from PySide6.QtWidgets import QApplication, QWidget

from client.app.screenshot.annotation import (
    DEFAULT_ANNOTATION_WIDTH,
    ScreenshotAnnotation,
)
from client.app.screenshot.capture import ScreenRegion, normalize_region
from client.app.screenshot.selection import ScreenshotSelection


MASK_COLOR = QColor(0, 0, 0, 112)
INPUT_CAPTURE_COLOR = QColor(255, 255, 255, 1)
ACCENT_COLOR = QColor(6, 201, 131)
TOOLBAR_BACKGROUND = QColor(248, 248, 248, 246)
TOOLBAR_BORDER = QColor(210, 214, 218)
TOOLBAR_BUTTON_HOVER = QColor(232, 235, 238)
CANCEL_COLOR = QColor(245, 72, 72)
LABEL_BACKGROUND = QColor(0, 0, 0, 132)
SELECTION_MIN_SIZE = 8
HANDLE_SIZE = 9
TOOLBAR_BUTTON_SIZE = 34
TOOLBAR_HEIGHT = 48
TOOLBAR_MARGIN = 12
TOOLBAR_BUTTON_GAP = 8
TOOLBAR_HORIZONTAL_PADDING = 10
ANNOTATION_TOOLS = ("rectangle", "ellipse", "arrow", "pen", "mosaic")
ANNOTATION_COLORS = {
    "color_green": (6, 201, 131),
    "color_red": (245, 72, 72),
    "color_yellow": (245, 179, 38),
    "color_blue": (38, 132, 255),
}
ANNOTATION_WIDTHS = {
    "width_thin": 2,
    "width_medium": DEFAULT_ANNOTATION_WIDTH,
    "width_thick": 7,
}
TOOLBAR_ACTIONS = (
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
)
SUGGESTION_DRAG_THRESHOLD = 4
SUGGESTION_MIN_CHILD_WIDTH = 48
SUGGESTION_MIN_CHILD_HEIGHT = 32
IGNORED_WINDOW_CLASSES = {
    "Progman",
    "WorkerW",
    "Shell_TrayWnd",
    "NotifyIconOverflowWindow",
    "Windows.UI.Core.CoreWindow",
}


class SelectionMode(Enum):
    IDLE = "idle"
    DRAGGING = "dragging"
    SELECTED = "selected"
    MOVING = "moving"
    RESIZING = "resizing"
    ANNOTATING = "annotating"


class ResizeHandle(Enum):
    TOP_LEFT = "top_left"
    TOP = "top"
    TOP_RIGHT = "top_right"
    RIGHT = "right"
    BOTTOM_RIGHT = "bottom_right"
    BOTTOM = "bottom"
    BOTTOM_LEFT = "bottom_left"
    LEFT = "left"


@dataclass(frozen=True)
class WindowSuggestionCandidate:
    native_id: int
    region: ScreenRegion
    visible: bool
    iconic: bool
    tool_window: bool
    process_id: int
    class_name: str
    title: str
    root_native_id: int | None = None
    title_required: bool = True


class SelectionSuggestionProvider(Protocol):
    def suggest_region(
        self,
        global_pos: QPoint,
        ignored_native_window_id: int | None = None,
    ) -> ScreenRegion | None: ...


class NullSuggestionProvider:
    def suggest_region(
        self,
        global_pos: QPoint,
        ignored_native_window_id: int | None = None,
    ) -> ScreenRegion | None:
        return None


class WindowsWindowSuggestionProvider:
    GWL_EXSTYLE = -20
    WS_EX_TOOLWINDOW = 0x00000080
    DWMWA_EXTENDED_FRAME_BOUNDS = 9

    def suggest_region(
        self,
        global_pos: QPoint,
        ignored_native_window_id: int | None = None,
    ) -> ScreenRegion | None:
        if sys.platform != "win32":
            return None

        return choose_window_region_at_point(
            point=global_pos,
            candidates=self._window_candidates(),
            bounds=None,
            ignored_native_ids=(
                {ignored_native_window_id} if ignored_native_window_id is not None else set()
            ),
            ignored_process_ids={os.getpid()},
        )

    def _window_candidates(self) -> list[WindowSuggestionCandidate]:
        import ctypes
        from ctypes import wintypes

        user32 = ctypes.windll.user32
        candidates: list[WindowSuggestionCandidate] = []

        enum_proc_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

        @enum_proc_type
        def enum_proc(hwnd, _lparam):
            rect = self._window_region(user32, hwnd)
            if rect is not None:
                exstyle = user32.GetWindowLongW(hwnd, self.GWL_EXSTYLE)
                process_id = wintypes.DWORD()
                user32.GetWindowThreadProcessId(hwnd, ctypes.byref(process_id))
                process_id_value = int(process_id.value)
                native_id = int(hwnd)
                candidates.append(
                    WindowSuggestionCandidate(
                        native_id=native_id,
                        region=rect,
                        visible=bool(user32.IsWindowVisible(hwnd)),
                        iconic=bool(user32.IsIconic(hwnd)),
                        tool_window=bool(exstyle & self.WS_EX_TOOLWINDOW),
                        process_id=process_id_value,
                        class_name=self._window_class_name(user32, hwnd),
                        title=self._window_title(user32, hwnd),
                        root_native_id=native_id,
                    )
                )
                candidates.extend(
                    self._child_window_candidates(
                        user32=user32,
                        root_hwnd=hwnd,
                        root_native_id=native_id,
                        root_process_id=process_id_value,
                    )
                )
            return True

        user32.EnumWindows(enum_proc, 0)
        return candidates

    def _child_window_candidates(
        self,
        user32,
        root_hwnd,
        root_native_id: int,
        root_process_id: int,
    ) -> list[WindowSuggestionCandidate]:
        import ctypes
        from ctypes import wintypes

        candidates: list[WindowSuggestionCandidate] = []
        enum_proc_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

        @enum_proc_type
        def enum_proc(hwnd, _lparam):
            if int(hwnd) == root_native_id:
                return True

            rect = self._window_region(user32, hwnd)
            if rect is None:
                return True
            if (
                rect.width < SUGGESTION_MIN_CHILD_WIDTH
                or rect.height < SUGGESTION_MIN_CHILD_HEIGHT
            ):
                return True

            exstyle = user32.GetWindowLongW(hwnd, self.GWL_EXSTYLE)
            candidates.append(
                WindowSuggestionCandidate(
                    native_id=int(hwnd),
                    region=rect,
                    visible=bool(user32.IsWindowVisible(hwnd)),
                    iconic=False,
                    tool_window=bool(exstyle & self.WS_EX_TOOLWINDOW),
                    process_id=root_process_id,
                    class_name=self._window_class_name(user32, hwnd),
                    title=self._window_title(user32, hwnd),
                    root_native_id=root_native_id,
                    title_required=False,
                )
            )
            return True

        user32.EnumChildWindows(root_hwnd, enum_proc, 0)
        return candidates

    def _window_class_name(self, user32, hwnd) -> str:
        import ctypes

        buffer = ctypes.create_unicode_buffer(256)
        length = user32.GetClassNameW(hwnd, buffer, len(buffer))
        if length <= 0:
            return ""
        return buffer.value

    def _window_title(self, user32, hwnd) -> str:
        import ctypes

        length = user32.GetWindowTextLengthW(hwnd)
        if length <= 0:
            return ""

        buffer = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(hwnd, buffer, len(buffer))
        return buffer.value

    def _window_region(self, user32, hwnd) -> ScreenRegion | None:
        rect = self._extended_frame_rect(hwnd) or self._window_rect(user32, hwnd)
        if rect is None:
            return None

        left, top, right, bottom = rect
        width = right - left
        height = bottom - top
        if width < SELECTION_MIN_SIZE or height < SELECTION_MIN_SIZE:
            return None

        return ScreenRegion(x=left, y=top, width=width, height=height)

    def _window_rect(self, user32, hwnd) -> tuple[int, int, int, int] | None:
        import ctypes
        from ctypes import wintypes

        rect = wintypes.RECT()
        if not user32.GetWindowRect(hwnd, ctypes.byref(rect)):
            return None

        return rect.left, rect.top, rect.right, rect.bottom

    def _extended_frame_rect(self, hwnd) -> tuple[int, int, int, int] | None:
        import ctypes
        from ctypes import wintypes

        try:
            dwmapi = ctypes.windll.dwmapi
        except (AttributeError, OSError):
            return None

        rect = wintypes.RECT()
        result = dwmapi.DwmGetWindowAttribute(
            wintypes.HWND(hwnd),
            self.DWMWA_EXTENDED_FRAME_BOUNDS,
            ctypes.byref(rect),
            ctypes.sizeof(rect),
        )
        if result != 0:
            return None

        return rect.left, rect.top, rect.right, rect.bottom


def choose_window_region_at_point(
    point: QPoint,
    candidates: list[WindowSuggestionCandidate],
    bounds: QRect | None,
    ignored_native_ids: set[int],
    ignored_process_ids: set[int],
) -> ScreenRegion | None:
    matched_candidates: list[tuple[WindowSuggestionCandidate, QRect]] = []
    for candidate in candidates:
        if candidate.native_id in ignored_native_ids:
            continue
        if candidate.process_id in ignored_process_ids:
            continue
        if not candidate.visible or candidate.iconic or candidate.tool_window:
            continue
        if candidate.class_name in IGNORED_WINDOW_CLASSES:
            continue
        if candidate.title_required and not candidate.title.strip():
            continue

        rect = QRect(
            candidate.region.x,
            candidate.region.y,
            candidate.region.width,
            candidate.region.height,
        )
        if not rect.contains(point):
            continue

        if bounds is not None:
            rect = rect.intersected(bounds)
        if rect.width() < SELECTION_MIN_SIZE or rect.height() < SELECTION_MIN_SIZE:
            continue

        matched_candidates.append((candidate, rect))

    if not matched_candidates:
        return None

    valid_root_ids = {
        _candidate_root_id(candidate)
        for candidate, _rect in matched_candidates
        if candidate.native_id == _candidate_root_id(candidate)
    }
    matched_candidates = [
        (candidate, rect)
        for candidate, rect in matched_candidates
        if _candidate_root_id(candidate) in valid_root_ids
    ]
    if not matched_candidates:
        return None

    topmost_root_id = _candidate_root_id(matched_candidates[0][0])
    same_root_rects = [
        rect
        for candidate, rect in matched_candidates
        if _candidate_root_id(candidate) == topmost_root_id
    ]
    best_rect = min(same_root_rects, key=lambda rect: rect.width() * rect.height())
    return ScreenRegion(
        x=best_rect.x(),
        y=best_rect.y(),
        width=best_rect.width(),
        height=best_rect.height(),
    )


def _candidate_root_id(candidate: WindowSuggestionCandidate) -> int:
    return (
        candidate.root_native_id
        if candidate.root_native_id is not None
        else candidate.native_id
    )


def create_default_suggestion_provider() -> SelectionSuggestionProvider:
    if sys.platform == "win32":
        return WindowsWindowSuggestionProvider()

    return NullSuggestionProvider()


def calculate_mask_rects(bounds: QRect, selection: QRect) -> list[QRect]:
    selection = selection.normalized().intersected(bounds)
    if selection.isEmpty():
        return [QRect(bounds)]

    top = QRect(
        bounds.x(),
        bounds.y(),
        bounds.width(),
        max(0, selection.y() - bounds.y()),
    )
    bottom_y = selection.y() + selection.height()
    bottom = QRect(
        bounds.x(),
        bottom_y,
        bounds.width(),
        max(0, bounds.y() + bounds.height() - bottom_y),
    )
    left = QRect(
        bounds.x(),
        selection.y(),
        max(0, selection.x() - bounds.x()),
        selection.height(),
    )
    right_x = selection.x() + selection.width()
    right = QRect(
        right_x,
        selection.y(),
        max(0, bounds.x() + bounds.width() - right_x),
        selection.height(),
    )

    return [rect for rect in [top, bottom, left, right] if not rect.isEmpty()]


def place_toolbar_rect(
    bounds: QRect,
    selection: QRect,
    toolbar_size: QSize,
    margin: int = TOOLBAR_MARGIN,
) -> QRect:
    x = selection.x() + (selection.width() - toolbar_size.width()) // 2
    x = _clamp(x, bounds.x(), bounds.x() + bounds.width() - toolbar_size.width())

    below_y = selection.y() + selection.height() + margin
    above_y = selection.y() - toolbar_size.height() - margin
    if below_y + toolbar_size.height() <= bounds.y() + bounds.height():
        y = below_y
    elif above_y >= bounds.y():
        y = above_y
    else:
        y = _clamp(
            below_y,
            bounds.y(),
            bounds.y() + bounds.height() - toolbar_size.height(),
        )

    return QRect(x, y, toolbar_size.width(), toolbar_size.height())


def place_size_label_rect(
    bounds: QRect,
    selection: QRect,
    label_size: QSize,
    margin: int = 6,
) -> QRect:
    above_y = selection.y() - label_size.height() - margin
    if above_y >= bounds.y():
        x = selection.x()
        y = above_y
    else:
        x = selection.x() + margin
        y = selection.y() + margin

    x = _clamp(x, bounds.x(), bounds.x() + bounds.width() - label_size.width())
    y = _clamp(y, bounds.y(), bounds.y() + bounds.height() - label_size.height())
    return QRect(x, y, label_size.width(), label_size.height())


def _clamp(value: int, minimum: int, maximum: int) -> int:
    if maximum < minimum:
        return minimum
    return max(minimum, min(value, maximum))


def _distance_to_segment(point: QPoint, start: QPoint, end: QPoint) -> float:
    dx = end.x() - start.x()
    dy = end.y() - start.y()
    if dx == 0 and dy == 0:
        return sqrt((point.x() - start.x()) ** 2 + (point.y() - start.y()) ** 2)

    t = (
        ((point.x() - start.x()) * dx + (point.y() - start.y()) * dy)
        / (dx * dx + dy * dy)
    )
    t = max(0.0, min(1.0, t))
    projection_x = start.x() + t * dx
    projection_y = start.y() + t * dy
    return sqrt((point.x() - projection_x) ** 2 + (point.y() - projection_y) ** 2)


class SelectionOverlay(QWidget):
    region_selected = Signal(object)
    selection_cancelled = Signal()

    def __init__(
        self,
        virtual_geometry: QRect | None = None,
        suggestion_provider: SelectionSuggestionProvider | None = None,
    ) -> None:
        super().__init__()
        self._virtual_geometry = virtual_geometry or self._get_virtual_geometry()
        self._suggestion_provider = (
            suggestion_provider or create_default_suggestion_provider()
        )
        self._start_pos: QPoint | None = None
        self._end_pos: QPoint | None = None
        self._suggested_rect: QRect | None = None
        self._pending_suggestion_click_pos: QPoint | None = None
        self._pending_suggestion_rect: QRect | None = None
        self._mode = SelectionMode.IDLE
        self._drag_start_pos: QPoint | None = None
        self._drag_start_rect: QRect | None = None
        self._active_handle: ResizeHandle | None = None
        self._hovered_toolbar_action: str | None = None
        self._active_annotation_tool: str | None = None
        self._annotation_color = ANNOTATION_COLORS["color_green"]
        self._annotation_width = ANNOTATION_WIDTHS["width_medium"]
        self._annotations: list[ScreenshotAnnotation] = []
        self._annotation_start: QPoint | None = None
        self._annotation_points: list[QPoint] = []
        self._ignore_next_context_menu = False

        self.setGeometry(self._virtual_geometry)
        self.setWindowTitle("Select screenshot region")
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Window
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self.raise_()
        self.activateWindow()
        self.setFocus(Qt.FocusReason.ActiveWindowFocusReason)
        self.grabKeyboard()
        self.grabMouse()

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.RightButton:
            event.accept()
            if self._undo_last_annotation():
                self._ignore_next_context_menu = True
                return
            self._cancel()
            return

        if event.button() != Qt.MouseButton.LeftButton:
            return

        pos = event.position().toPoint()
        if self._mode is SelectionMode.IDLE and self._suggested_rect is not None:
            if self._suggested_rect.contains(pos):
                event.accept()
                self._pending_suggestion_click_pos = pos
                self._pending_suggestion_rect = QRect(self._suggested_rect)
                self.setCursor(Qt.CursorShape.PointingHandCursor)
                return

        if self._mode is SelectionMode.SELECTED:
            action = self._toolbar_action_at(pos)
            if action in ANNOTATION_TOOLS:
                self._set_active_annotation_tool(action)
                event.accept()
                return
            if action in ANNOTATION_COLORS:
                self._set_annotation_color(action)
                event.accept()
                return
            if action in ANNOTATION_WIDTHS:
                self._set_annotation_width(action)
                event.accept()
                return
            if action == "undo":
                self._undo_last_annotation()
                event.accept()
                return
            if action == "save":
                self._confirm_selection(save_requested=True)
                return
            if action == "confirm":
                self._confirm_selection(save_requested=False)
                return
            if action == "cancel":
                self._cancel()
                return
            if self._toolbar_contains(pos):
                return

            selection = self._selection_rect()
            if selection is not None:
                if self._active_annotation_tool is not None and selection.contains(pos):
                    event.accept()
                    self._start_annotation(pos)
                    return

                handle = self._resize_handle_at(pos, selection)
                if handle is not None:
                    self._mode = SelectionMode.RESIZING
                    self._active_handle = handle
                    self._drag_start_pos = pos
                    self._drag_start_rect = QRect(selection)
                    self._set_cursor_for_handle(handle)
                    return

                if selection.contains(pos):
                    self._mode = SelectionMode.MOVING
                    self._drag_start_pos = pos
                    self._drag_start_rect = QRect(selection)
                    self.setCursor(Qt.CursorShape.SizeAllCursor)
                    return

        self._start_drag(pos)
        self.update()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        pos = event.position().toPoint()
        if self._pending_suggestion_click_pos is not None:
            if self._is_manual_drag_from_suggestion(pos):
                start = QPoint(self._pending_suggestion_click_pos)
                self._pending_suggestion_click_pos = None
                self._pending_suggestion_rect = None
                self._start_drag(start)
                self._end_pos = pos
                self.update()
            return

        if self._mode is SelectionMode.DRAGGING:
            self._end_pos = pos
            self.update()
            return

        if self._mode is SelectionMode.MOVING:
            self._move_selection(pos)
            self.update()
            return

        if self._mode is SelectionMode.RESIZING:
            self._resize_selection(pos)
            self.update()
            return

        if self._mode is SelectionMode.ANNOTATING:
            self._update_annotation(pos)
            self.update()
            return

        if self._mode is SelectionMode.SELECTED:
            previous_action = self._hovered_toolbar_action
            self._hovered_toolbar_action = self._toolbar_action_at(pos)
            self._update_cursor_for_position(pos)
            if previous_action != self._hovered_toolbar_action:
                self.update()
            return

        if self._mode is SelectionMode.IDLE:
            global_pos = event.globalPosition().toPoint()
            changed = self._update_suggested_selection(pos, global_pos)
            self._update_idle_cursor_for_position(pos)
            if changed:
                self.update()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if event.button() != Qt.MouseButton.LeftButton:
            return

        event.accept()
        if self._pending_suggestion_click_pos is not None:
            pos = event.position().toPoint()
            suggestion = self._pending_suggestion_rect
            self._pending_suggestion_click_pos = None
            self._pending_suggestion_rect = None
            if suggestion is not None and suggestion.contains(pos):
                self._select_suggested_selection(suggestion, pos)
            else:
                self._update_idle_cursor_for_position(pos)
                self.update()
            return

        if self._mode is SelectionMode.DRAGGING:
            self._end_pos = event.position().toPoint()
            if self._selected_region() is None:
                self._cancel()
                return

            self._mode = SelectionMode.SELECTED
            self._update_cursor_for_position(event.position().toPoint())
            self.update()
            return

        if self._mode in {SelectionMode.MOVING, SelectionMode.RESIZING}:
            self._mode = SelectionMode.SELECTED
            self._drag_start_pos = None
            self._drag_start_rect = None
            self._active_handle = None
            self._update_cursor_for_position(event.position().toPoint())
            self.update()

        if self._mode is SelectionMode.ANNOTATING:
            self._finish_annotation(event.position().toPoint())
            self._mode = SelectionMode.SELECTED
            self._update_cursor_for_position(event.position().toPoint())
            self.update()

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if (
            event.key() == Qt.Key.Key_Z
            and event.modifiers() & Qt.KeyboardModifier.ControlModifier
        ):
            event.accept()
            self._undo_last_annotation()
            return

        if event.key() == Qt.Key.Key_Escape:
            event.accept()
            self._cancel()
            return

        if event.key() in {Qt.Key.Key_Return, Qt.Key.Key_Enter}:
            if self._mode is SelectionMode.SELECTED:
                event.accept()
                self._confirm_selection()
                return
            if self._mode is SelectionMode.IDLE and self._suggested_rect is not None:
                event.accept()
                self._select_suggested_selection(self._suggested_rect)
                return

        super().keyPressEvent(event)

    def contextMenuEvent(self, event) -> None:
        event.accept()
        if self._ignore_next_context_menu:
            self._ignore_next_context_menu = False
            return
        if self._undo_last_annotation():
            return
        self._cancel()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        selection = self._selection_rect()
        suggested = self._suggested_rect if self._mode is SelectionMode.IDLE else None
        visual_selection = selection or suggested
        if visual_selection is None or visual_selection.isEmpty():
            painter.fillRect(self.rect(), MASK_COLOR)
        else:
            for mask_rect in calculate_mask_rects(self.rect(), visual_selection):
                painter.fillRect(mask_rect, MASK_COLOR)

            painter.fillRect(visual_selection, INPUT_CAPTURE_COLOR)
            painter.setPen(QPen(ACCENT_COLOR, 2))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRect(visual_selection.adjusted(0, 0, -1, -1))
            if self._mode in {
                SelectionMode.SELECTED,
                SelectionMode.MOVING,
                SelectionMode.RESIZING,
                SelectionMode.ANNOTATING,
            }:
                self._draw_resize_handles(painter, visual_selection)
            self._draw_size_label(painter, visual_selection)

            if selection is not None:
                self._draw_annotations(painter, selection)

            if self._mode in {SelectionMode.SELECTED, SelectionMode.ANNOTATING}:
                self._draw_toolbar(painter, visual_selection)

        painter.end()

    def _start_drag(self, pos: QPoint) -> None:
        self._start_pos = pos
        self._end_pos = pos
        self._drag_start_pos = None
        self._drag_start_rect = None
        self._active_handle = None
        self._hovered_toolbar_action = None
        self._suggested_rect = None
        self._pending_suggestion_click_pos = None
        self._pending_suggestion_rect = None
        self._active_annotation_tool = None
        self._annotations.clear()
        self._annotation_start = None
        self._annotation_points = []
        self._ignore_next_context_menu = False
        self._mode = SelectionMode.DRAGGING
        self.setCursor(Qt.CursorShape.CrossCursor)

    def _select_suggested_selection(
        self,
        suggestion: QRect,
        cursor_pos: QPoint | None = None,
    ) -> None:
        self._set_selection_rect(suggestion)
        self._suggested_rect = None
        self._mode = SelectionMode.SELECTED
        self._hovered_toolbar_action = None
        self._active_annotation_tool = None
        self._annotations.clear()
        self._annotation_start = None
        self._annotation_points = []
        self._ignore_next_context_menu = False
        if cursor_pos is not None:
            self._update_cursor_for_position(cursor_pos)
        else:
            self.setCursor(Qt.CursorShape.CrossCursor)
        self.update()

    def _confirm_selection(self, save_requested: bool = False) -> None:
        region = self._selected_region()
        if region is None:
            self._cancel()
            return

        selected: ScreenRegion | ScreenshotSelection
        if self._annotations or save_requested:
            selected = ScreenshotSelection(
                region=region,
                annotations=tuple(self._annotations),
                save_requested=save_requested,
            )
        else:
            selected = region

        self.releaseKeyboard()
        self.releaseMouse()
        self.hide()
        QTimer.singleShot(80, lambda selected=selected: self.region_selected.emit(selected))
        QTimer.singleShot(100, self.close)

    def _cancel(self) -> None:
        self.releaseKeyboard()
        self.releaseMouse()
        self.hide()
        self.selection_cancelled.emit()
        self.close()

    def _update_suggested_selection(
        self,
        local_pos: QPoint,
        global_pos: QPoint,
    ) -> bool:
        region = self._suggestion_provider.suggest_region(
            global_pos,
            ignored_native_window_id=int(self.winId()),
        )
        suggested = self._region_to_local_rect(region)
        if suggested == self._suggested_rect:
            return False

        self._suggested_rect = suggested
        return True

    def _region_to_local_rect(self, region: ScreenRegion | None) -> QRect | None:
        if region is None:
            return None

        overlay_origin = self.geometry().topLeft()
        rect = QRect(
            region.x - overlay_origin.x(),
            region.y - overlay_origin.y(),
            region.width,
            region.height,
        ).intersected(self.rect())
        if rect.width() < SELECTION_MIN_SIZE or rect.height() < SELECTION_MIN_SIZE:
            return None

        return rect

    def _is_manual_drag_from_suggestion(self, pos: QPoint) -> bool:
        if self._pending_suggestion_click_pos is None:
            return False

        delta = pos - self._pending_suggestion_click_pos
        return (
            abs(delta.x()) >= SUGGESTION_DRAG_THRESHOLD
            or abs(delta.y()) >= SUGGESTION_DRAG_THRESHOLD
        )

    def _selected_region(self) -> ScreenRegion | None:
        if self._start_pos is None or self._end_pos is None:
            return None

        origin_x = self.geometry().x()
        origin_y = self.geometry().y()

        try:
            return normalize_region(
                origin_x + self._start_pos.x(),
                origin_y + self._start_pos.y(),
                origin_x + self._end_pos.x(),
                origin_y + self._end_pos.y(),
                min_size=SELECTION_MIN_SIZE,
            )
        except ValueError:
            return None

    def _selection_rect(self) -> QRect | None:
        if self._start_pos is None or self._end_pos is None:
            return None

        left = min(self._start_pos.x(), self._end_pos.x())
        top = min(self._start_pos.y(), self._end_pos.y())
        width = abs(self._end_pos.x() - self._start_pos.x())
        height = abs(self._end_pos.y() - self._start_pos.y())
        return QRect(left, top, width, height)

    def _set_selection_rect(self, rect: QRect) -> None:
        self._start_pos = rect.topLeft()
        self._end_pos = QPoint(rect.x() + rect.width(), rect.y() + rect.height())

    def _move_selection(self, pos: QPoint) -> None:
        if self._drag_start_pos is None or self._drag_start_rect is None:
            return

        delta = pos - self._drag_start_pos
        moved = self._drag_start_rect.translated(delta)
        self._set_selection_rect(self._clamp_rect_to_bounds(moved))

    def _resize_selection(self, pos: QPoint) -> None:
        if self._drag_start_rect is None or self._active_handle is None:
            return

        rect = self._drag_start_rect
        bounds = self.rect()
        left = rect.x()
        top = rect.y()
        right = rect.x() + rect.width()
        bottom = rect.y() + rect.height()
        handle = self._active_handle

        if handle in {
            ResizeHandle.TOP_LEFT,
            ResizeHandle.LEFT,
            ResizeHandle.BOTTOM_LEFT,
        }:
            left = _clamp(pos.x(), bounds.x(), right - SELECTION_MIN_SIZE)
        if handle in {
            ResizeHandle.TOP_RIGHT,
            ResizeHandle.RIGHT,
            ResizeHandle.BOTTOM_RIGHT,
        }:
            right = _clamp(
                pos.x(),
                left + SELECTION_MIN_SIZE,
                bounds.x() + bounds.width(),
            )
        if handle in {
            ResizeHandle.TOP_LEFT,
            ResizeHandle.TOP,
            ResizeHandle.TOP_RIGHT,
        }:
            top = _clamp(pos.y(), bounds.y(), bottom - SELECTION_MIN_SIZE)
        if handle in {
            ResizeHandle.BOTTOM_LEFT,
            ResizeHandle.BOTTOM,
            ResizeHandle.BOTTOM_RIGHT,
        }:
            bottom = _clamp(
                pos.y(),
                top + SELECTION_MIN_SIZE,
                bounds.y() + bounds.height(),
            )

        self._set_selection_rect(QRect(left, top, right - left, bottom - top))

    def _clamp_rect_to_bounds(self, rect: QRect) -> QRect:
        bounds = self.rect()
        width = min(rect.width(), bounds.width())
        height = min(rect.height(), bounds.height())
        x = _clamp(rect.x(), bounds.x(), bounds.x() + bounds.width() - width)
        y = _clamp(rect.y(), bounds.y(), bounds.y() + bounds.height() - height)
        return QRect(x, y, width, height)

    def _set_active_annotation_tool(self, action: str) -> None:
        self._active_annotation_tool = (
            None if self._active_annotation_tool == action else action
        )
        self._hovered_toolbar_action = action
        self.update()

    def _set_annotation_color(self, action: str) -> None:
        self._annotation_color = ANNOTATION_COLORS[action]
        self._hovered_toolbar_action = action
        self.update()

    def _set_annotation_width(self, action: str) -> None:
        self._annotation_width = ANNOTATION_WIDTHS[action]
        self._hovered_toolbar_action = action
        self.update()

    def _start_annotation(self, pos: QPoint) -> None:
        selection = self._selection_rect()
        if selection is None or self._active_annotation_tool is None:
            return

        clamped = self._clamp_point_to_selection(pos, selection)
        self._annotation_start = clamped
        self._annotation_points = [clamped]
        self._mode = SelectionMode.ANNOTATING
        self.setCursor(Qt.CursorShape.CrossCursor)

    def _update_annotation(self, pos: QPoint) -> None:
        selection = self._selection_rect()
        if (
            selection is None
            or self._active_annotation_tool is None
            or self._annotation_start is None
        ):
            return

        clamped = self._clamp_point_to_selection(pos, selection)
        if self._active_annotation_tool in {"pen", "mosaic"}:
            if not self._annotation_points or self._annotation_points[-1] != clamped:
                self._annotation_points.append(clamped)
        else:
            self._annotation_points = [self._annotation_start, clamped]

    def _finish_annotation(self, pos: QPoint) -> None:
        self._update_annotation(pos)
        annotation = self._draft_annotation()
        if annotation is not None:
            self._annotations.append(annotation)
        self._annotation_start = None
        self._annotation_points = []

    def _undo_last_annotation(self) -> bool:
        if self._mode is SelectionMode.ANNOTATING and self._annotation_points:
            self._annotation_start = None
            self._annotation_points = []
            self._mode = SelectionMode.SELECTED
            self.update()
            return True

        if self._annotations:
            self._annotations.pop()
            self._mode = SelectionMode.SELECTED
            self.update()
            return True

        return False

    def _draft_annotation(self) -> ScreenshotAnnotation | None:
        selection = self._selection_rect()
        if (
            selection is None
            or self._active_annotation_tool is None
            or len(self._annotation_points) < 2
        ):
            return None

        relative_points = tuple(
            self._relative_point(point, selection) for point in self._annotation_points
        )
        if not self._is_meaningful_annotation(relative_points):
            return None

        return ScreenshotAnnotation(
            kind=self._active_annotation_tool,
            points=relative_points,
            color=self._annotation_color,
            width=self._annotation_width,
        )

    def _is_meaningful_annotation(
        self,
        points: tuple[tuple[int, int], ...],
    ) -> bool:
        if len(points) < 2:
            return False

        first = points[0]
        last = points[-1]
        return abs(first[0] - last[0]) >= 2 or abs(first[1] - last[1]) >= 2

    def _relative_point(self, point: QPoint, selection: QRect) -> tuple[int, int]:
        return (
            _clamp(point.x() - selection.x(), 0, selection.width()),
            _clamp(point.y() - selection.y(), 0, selection.height()),
        )

    def _clamp_point_to_selection(self, point: QPoint, selection: QRect) -> QPoint:
        return QPoint(
            _clamp(point.x(), selection.x(), selection.x() + selection.width()),
            _clamp(point.y(), selection.y(), selection.y() + selection.height()),
        )

    def _draw_resize_handles(self, painter: QPainter, selection: QRect) -> None:
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(ACCENT_COLOR)
        for handle_rect in self._resize_handle_rects(selection).values():
            painter.drawRect(handle_rect)

    def _draw_size_label(self, painter: QPainter, selection: QRect) -> None:
        text = f"{selection.width()} x {selection.height()}"
        font = QFont("Consolas", 9)
        painter.setFont(font)
        metrics = QFontMetrics(font)
        label_size = QSize(metrics.horizontalAdvance(text) + 10, metrics.height() + 4)
        label = place_size_label_rect(self.rect(), selection, label_size)

        if label.y() >= selection.y():
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(LABEL_BACKGROUND)
            painter.drawRoundedRect(label, 4, 4)

        painter.setPen(QPen(QColor(255, 255, 255), 1))
        painter.drawText(
            label.adjusted(5, 1, -5, -2),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            text,
        )

    def _draw_annotations(self, painter: QPainter, selection: QRect) -> None:
        annotations = list(self._annotations)
        draft = self._draft_annotation()
        if draft is not None:
            annotations.append(draft)

        if not annotations:
            return

        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        for annotation in annotations:
            self._draw_annotation(painter, selection, annotation)

    def _draw_annotation(
        self,
        painter: QPainter,
        selection: QRect,
        annotation: ScreenshotAnnotation,
    ) -> None:
        points = [
            QPoint(selection.x() + x, selection.y() + y)
            for x, y in annotation.points
        ]
        if not points:
            return

        painter.setPen(QPen(QColor(*annotation.color), annotation.width))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        if annotation.kind == "rectangle" and len(points) >= 2:
            painter.drawRect(QRect(points[0], points[-1]).normalized())
        elif annotation.kind == "ellipse" and len(points) >= 2:
            painter.drawEllipse(QRect(points[0], points[-1]).normalized())
        elif annotation.kind == "arrow" and len(points) >= 2:
            self._draw_arrow_annotation(painter, points[0], points[-1], annotation)
        elif annotation.kind == "pen" and len(points) >= 2:
            for start, end in zip(points, points[1:]):
                painter.drawLine(start, end)
        elif annotation.kind == "mosaic" and len(points) >= 2:
            self._draw_mosaic_annotation(painter, points, annotation)

    def _draw_arrow_annotation(
        self,
        painter: QPainter,
        start: QPoint,
        end: QPoint,
        annotation: ScreenshotAnnotation,
    ) -> None:
        painter.drawLine(start, end)
        angle = atan2(end.y() - start.y(), end.x() - start.x())
        size = max(10, annotation.width * 4)
        left = QPoint(
            int(end.x() - size * cos(angle - pi / 6)),
            int(end.y() - size * sin(angle - pi / 6)),
        )
        right = QPoint(
            int(end.x() - size * cos(angle + pi / 6)),
            int(end.y() - size * sin(angle + pi / 6)),
        )
        painter.setBrush(QColor(*annotation.color))
        painter.drawPolygon(QPolygon([end, left, right]))
        painter.setBrush(Qt.BrushStyle.NoBrush)

    def _draw_mosaic_annotation(
        self,
        painter: QPainter,
        points: list[QPoint],
        annotation: ScreenshotAnnotation,
    ) -> None:
        if len(points) < 2:
            return

        block_size = max(6, annotation.width * 3)
        brush_size = max(4, annotation.width * 3)
        painter.setPen(QPen(QColor(255, 255, 255, 160), 1))
        painter.setBrush(QColor(80, 86, 96, 118))
        for start, end in zip(points, points[1:]):
            segment = QRect(start, end).normalized().adjusted(
                -brush_size,
                -brush_size,
                brush_size,
                brush_size,
            )
            y = segment.y()
            row = 0
            while y < segment.y() + segment.height():
                x = segment.x()
                column = 0
                while x < segment.x() + segment.width():
                    block = QRect(x, y, block_size, block_size)
                    center = block.center()
                    distance = _distance_to_segment(center, start, end)
                    if distance <= brush_size / 2 and (row + column) % 2 == 0:
                        painter.drawRect(block)
                    x += block_size
                    column += 1
                y += block_size
                row += 1

        painter.setPen(QPen(QColor(80, 86, 96, 145), brush_size))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        for start, end in zip(points, points[1:]):
            painter.drawLine(start, end)
        for point in points:
            painter.drawEllipse(
                QRect(
                    point.x() - brush_size // 2,
                    point.y() - brush_size // 2,
                    brush_size,
                    brush_size,
                )
            )
        painter.setBrush(Qt.BrushStyle.NoBrush)

    def _draw_toolbar(self, painter: QPainter, selection: QRect) -> None:
        toolbar = self._toolbar_rect(selection)
        if toolbar is None:
            return

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(0, 0, 0, 32))
        painter.drawRoundedRect(toolbar.translated(0, 3), 8, 8)
        painter.setBrush(TOOLBAR_BACKGROUND)
        painter.drawRoundedRect(toolbar, 8, 8)
        painter.setPen(QPen(TOOLBAR_BORDER, 1))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRoundedRect(toolbar.adjusted(0, 0, -1, -1), 8, 8)

        for action, button in self._toolbar_buttons(toolbar):
            if (
                action == self._hovered_toolbar_action
                or action == self._active_annotation_tool
                or (
                    action in ANNOTATION_COLORS
                    and ANNOTATION_COLORS[action] == self._annotation_color
                )
                or (
                    action in ANNOTATION_WIDTHS
                    and ANNOTATION_WIDTHS[action] == self._annotation_width
                )
            ):
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(
                    QColor(218, 248, 238)
                    if action == self._active_annotation_tool
                    or (
                        action in ANNOTATION_COLORS
                        and ANNOTATION_COLORS[action] == self._annotation_color
                    )
                    or (
                        action in ANNOTATION_WIDTHS
                        and ANNOTATION_WIDTHS[action] == self._annotation_width
                    )
                    else TOOLBAR_BUTTON_HOVER
                )
                painter.drawRoundedRect(button, 5, 5)

            if action == "rectangle":
                self._draw_rectangle_icon(painter, button)
            elif action == "ellipse":
                self._draw_ellipse_icon(painter, button)
            elif action == "arrow":
                self._draw_arrow_icon(painter, button)
            elif action == "pen":
                self._draw_pen_icon(painter, button)
            elif action == "mosaic":
                self._draw_mosaic_icon(painter, button)
            elif action in ANNOTATION_COLORS:
                self._draw_color_icon(painter, button, ANNOTATION_COLORS[action])
            elif action in ANNOTATION_WIDTHS:
                self._draw_width_icon(painter, button, ANNOTATION_WIDTHS[action])
            elif action == "undo":
                self._draw_undo_icon(painter, button)
            elif action == "save":
                self._draw_save_icon(painter, button)
            elif action == "cancel":
                self._draw_cancel_icon(painter, button)
            elif action == "confirm":
                self._draw_confirm_icon(painter, button)

    def _draw_rectangle_icon(self, painter: QPainter, button: QRect) -> None:
        painter.setPen(QPen(QColor(*self._annotation_color), 2))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRect(button.adjusted(9, 10, -9, -10))

    def _draw_ellipse_icon(self, painter: QPainter, button: QRect) -> None:
        painter.setPen(QPen(QColor(*self._annotation_color), 2))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawEllipse(button.adjusted(8, 9, -8, -9))

    def _draw_arrow_icon(self, painter: QPainter, button: QRect) -> None:
        painter.setPen(QPen(QColor(*self._annotation_color), 2))
        start = QPoint(button.x() + 9, button.y() + 24)
        end = QPoint(button.x() + 24, button.y() + 10)
        painter.drawLine(start, end)
        painter.setBrush(QColor(*self._annotation_color))
        painter.drawPolygon(
            QPolygon(
                [
                    end,
                    QPoint(end.x() - 2, end.y() + 9),
                    QPoint(end.x() - 9, end.y() + 2),
                ]
            )
        )
        painter.setBrush(Qt.BrushStyle.NoBrush)

    def _draw_pen_icon(self, painter: QPainter, button: QRect) -> None:
        painter.setPen(QPen(QColor(*self._annotation_color), 2))
        painter.drawLine(
            button.x() + 10,
            button.y() + 24,
            button.x() + 23,
            button.y() + 11,
        )
        painter.drawLine(
            button.x() + 8,
            button.y() + 27,
            button.x() + 14,
            button.y() + 25,
        )

    def _draw_mosaic_icon(self, painter: QPainter, button: QRect) -> None:
        painter.setPen(QPen(QColor(79, 88, 102), 1))
        colors = [
            QColor(96, 105, 120),
            QColor(170, 178, 190),
            QColor(124, 133, 148),
            QColor(214, 219, 226),
        ]
        size = 6
        start_x = button.x() + 8
        start_y = button.y() + 8
        index = 0
        for row in range(3):
            for column in range(3):
                painter.setBrush(colors[index % len(colors)])
                painter.drawRect(
                    QRect(
                        start_x + column * size,
                        start_y + row * size,
                        size,
                        size,
                    )
                )
                index += 1
        painter.setBrush(Qt.BrushStyle.NoBrush)

    def _draw_width_icon(
        self,
        painter: QPainter,
        button: QRect,
        width: int,
    ) -> None:
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(QColor(*self._annotation_color), width))
        painter.drawLine(
            button.x() + 8,
            button.center().y(),
            button.x() + button.width() - 8,
            button.center().y(),
        )

    def _draw_color_icon(
        self,
        painter: QPainter,
        button: QRect,
        color: tuple[int, int, int],
    ) -> None:
        painter.setPen(QPen(QColor(60, 65, 73), 1))
        painter.setBrush(QColor(*color))
        painter.drawEllipse(button.adjusted(10, 10, -10, -10))

    def _draw_undo_icon(self, painter: QPainter, button: QRect) -> None:
        painter.setPen(QPen(ACCENT_COLOR, 2))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        center = button.center()
        painter.drawArc(
            QRect(center.x() - 9, center.y() - 9, 18, 18),
            35 * 16,
            250 * 16,
        )
        painter.setBrush(ACCENT_COLOR)
        painter.drawPolygon(
            QPolygon(
                [
                    QPoint(center.x() - 11, center.y() - 1),
                    QPoint(center.x() - 4, center.y() - 8),
                    QPoint(center.x() - 3, center.y() + 2),
                ]
            )
        )
        painter.setBrush(Qt.BrushStyle.NoBrush)

    def _draw_save_icon(self, painter: QPainter, button: QRect) -> None:
        painter.setPen(QPen(ACCENT_COLOR, 2))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        body = button.adjusted(9, 8, -9, -8)
        painter.drawRect(body)
        painter.drawLine(body.x() + 4, body.y() + 5, body.right() - 4, body.y() + 5)
        painter.drawRect(body.adjusted(5, 14, -5, 0))

    def _draw_cancel_icon(self, painter: QPainter, button: QRect) -> None:
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(CANCEL_COLOR, 2))
        center = button.center()
        size = 7
        painter.drawLine(
            center.x() - size,
            center.y() - size,
            center.x() + size,
            center.y() + size,
        )
        painter.drawLine(
            center.x() + size,
            center.y() - size,
            center.x() - size,
            center.y() + size,
        )

    def _draw_confirm_icon(self, painter: QPainter, button: QRect) -> None:
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(ACCENT_COLOR, 2))
        center = button.center()
        painter.drawLine(center.x() - 9, center.y(), center.x() - 3, center.y() + 6)
        painter.drawLine(
            center.x() - 3,
            center.y() + 6,
            center.x() + 10,
            center.y() - 8,
        )

    def _toolbar_rect(self, selection: QRect) -> QRect | None:
        if selection.isEmpty():
            return None

        width = (
            TOOLBAR_BUTTON_SIZE * len(TOOLBAR_ACTIONS)
            + TOOLBAR_BUTTON_GAP * (len(TOOLBAR_ACTIONS) - 1)
            + TOOLBAR_HORIZONTAL_PADDING * 2
        )
        return place_toolbar_rect(
            bounds=self.rect(),
            selection=selection,
            toolbar_size=QSize(width, TOOLBAR_HEIGHT),
            margin=TOOLBAR_MARGIN,
        )

    def _toolbar_buttons(self, toolbar: QRect) -> list[tuple[str, QRect]]:
        top = toolbar.y() + (toolbar.height() - TOOLBAR_BUTTON_SIZE) // 2
        x = toolbar.x() + TOOLBAR_HORIZONTAL_PADDING
        buttons = []
        for action in TOOLBAR_ACTIONS:
            buttons.append(
                (action, QRect(x, top, TOOLBAR_BUTTON_SIZE, TOOLBAR_BUTTON_SIZE))
            )
            x += TOOLBAR_BUTTON_SIZE + TOOLBAR_BUTTON_GAP
        return buttons

    def _toolbar_action_at(self, pos: QPoint) -> str | None:
        selection = self._selection_rect()
        if selection is None:
            return None

        toolbar = self._toolbar_rect(selection)
        if toolbar is None or not toolbar.contains(pos):
            return None

        for action, button in self._toolbar_buttons(toolbar):
            if button.contains(pos):
                return action
        return None

    def _resize_handle_at(
        self,
        pos: QPoint,
        selection: QRect,
    ) -> ResizeHandle | None:
        for handle, handle_rect in self._resize_handle_rects(selection).items():
            if handle_rect.contains(pos):
                return handle
        return None

    def _resize_handle_rects(self, selection: QRect) -> dict[ResizeHandle, QRect]:
        half = HANDLE_SIZE // 2
        left = selection.x()
        top = selection.y()
        right = selection.x() + selection.width() - 1
        bottom = selection.y() + selection.height() - 1
        center_x = selection.x() + selection.width() // 2
        center_y = selection.y() + selection.height() // 2

        centers = {
            ResizeHandle.TOP_LEFT: QPoint(left, top),
            ResizeHandle.TOP: QPoint(center_x, top),
            ResizeHandle.TOP_RIGHT: QPoint(right, top),
            ResizeHandle.RIGHT: QPoint(right, center_y),
            ResizeHandle.BOTTOM_RIGHT: QPoint(right, bottom),
            ResizeHandle.BOTTOM: QPoint(center_x, bottom),
            ResizeHandle.BOTTOM_LEFT: QPoint(left, bottom),
            ResizeHandle.LEFT: QPoint(left, center_y),
        }
        return {
            handle: QRect(
                center.x() - half,
                center.y() - half,
                HANDLE_SIZE,
                HANDLE_SIZE,
            )
            for handle, center in centers.items()
        }

    def _update_cursor_for_position(self, pos: QPoint) -> None:
        selection = self._selection_rect()
        if selection is None:
            self.setCursor(Qt.CursorShape.CrossCursor)
            return

        if self._toolbar_action_at(pos) is not None:
            self.setCursor(Qt.CursorShape.PointingHandCursor)
            return
        if self._toolbar_contains(pos):
            self.setCursor(Qt.CursorShape.ArrowCursor)
            return

        if self._active_annotation_tool is not None and selection.contains(pos):
            self.setCursor(Qt.CursorShape.CrossCursor)
            return

        handle = self._resize_handle_at(pos, selection)
        if handle is not None:
            self._set_cursor_for_handle(handle)
            return

        if selection.contains(pos):
            self.setCursor(Qt.CursorShape.SizeAllCursor)
        else:
            self.setCursor(Qt.CursorShape.CrossCursor)

    def _update_idle_cursor_for_position(self, pos: QPoint) -> None:
        if self._suggested_rect is not None and self._suggested_rect.contains(pos):
            self.setCursor(Qt.CursorShape.PointingHandCursor)
        else:
            self.setCursor(Qt.CursorShape.CrossCursor)

    def _set_cursor_for_handle(self, handle: ResizeHandle) -> None:
        if handle in {ResizeHandle.TOP_LEFT, ResizeHandle.BOTTOM_RIGHT}:
            self.setCursor(Qt.CursorShape.SizeFDiagCursor)
        elif handle in {ResizeHandle.TOP_RIGHT, ResizeHandle.BOTTOM_LEFT}:
            self.setCursor(Qt.CursorShape.SizeBDiagCursor)
        elif handle in {ResizeHandle.TOP, ResizeHandle.BOTTOM}:
            self.setCursor(Qt.CursorShape.SizeVerCursor)
        else:
            self.setCursor(Qt.CursorShape.SizeHorCursor)

    def _toolbar_contains(self, pos: QPoint) -> bool:
        selection = self._selection_rect()
        if selection is None:
            return False

        toolbar = self._toolbar_rect(selection)
        return toolbar is not None and toolbar.contains(pos)

    @staticmethod
    def _get_virtual_geometry() -> QRect:
        app = QApplication.instance()
        if app is None:
            raise RuntimeError("QApplication is required before creating selection overlay.")

        screens = app.screens()
        if not screens:
            raise RuntimeError("No screens are available for screenshot selection.")

        geometry = screens[0].geometry()
        for screen in screens[1:]:
            geometry = geometry.united(screen.geometry())
        return geometry


class QtManualSelectionSession:
    def __init__(self) -> None:
        self._overlay: SelectionOverlay | None = None

    def start(
        self,
        on_selected: Callable[[ScreenRegion | ScreenshotSelection], None],
        on_cancelled: Callable[[], None],
    ) -> None:
        overlay = SelectionOverlay()
        overlay.region_selected.connect(on_selected)
        overlay.selection_cancelled.connect(on_cancelled)
        overlay.destroyed.connect(self._release_overlay)
        self._overlay = overlay
        overlay.show()
        overlay.raise_()
        overlay.activateWindow()
        overlay.setFocus(Qt.FocusReason.ActiveWindowFocusReason)

    def _release_overlay(self, *args) -> None:
        self._overlay = None
