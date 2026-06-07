from __future__ import annotations

from collections.abc import Callable
from enum import Enum

from PySide6.QtCore import QPoint, QRect, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontMetrics,
    QKeyEvent,
    QMouseEvent,
    QPainter,
    QPen,
)
from PySide6.QtWidgets import QApplication, QWidget

from client.app.screenshot.capture import ScreenRegion, normalize_region


MASK_COLOR = QColor(0, 0, 0, 112)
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


class SelectionMode(Enum):
    IDLE = "idle"
    DRAGGING = "dragging"
    SELECTED = "selected"
    MOVING = "moving"
    RESIZING = "resizing"


class ResizeHandle(Enum):
    TOP_LEFT = "top_left"
    TOP = "top"
    TOP_RIGHT = "top_right"
    RIGHT = "right"
    BOTTOM_RIGHT = "bottom_right"
    BOTTOM = "bottom"
    BOTTOM_LEFT = "bottom_left"
    LEFT = "left"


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


class SelectionOverlay(QWidget):
    region_selected = Signal(object)
    selection_cancelled = Signal()

    def __init__(self, virtual_geometry: QRect | None = None) -> None:
        super().__init__()
        self._virtual_geometry = virtual_geometry or self._get_virtual_geometry()
        self._start_pos: QPoint | None = None
        self._end_pos: QPoint | None = None
        self._mode = SelectionMode.IDLE
        self._drag_start_pos: QPoint | None = None
        self._drag_start_rect: QRect | None = None
        self._active_handle: ResizeHandle | None = None
        self._hovered_toolbar_action: str | None = None

        self.setGeometry(self._virtual_geometry)
        self.setWindowTitle("Select screenshot region")
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.RightButton:
            self._cancel()
            return

        if event.button() != Qt.MouseButton.LeftButton:
            return

        pos = event.position().toPoint()
        if self._mode is SelectionMode.SELECTED:
            action = self._toolbar_action_at(pos)
            if action == "confirm":
                self._confirm_selection()
                return
            if action == "cancel":
                self._cancel()
                return
            if self._toolbar_contains(pos):
                return

            selection = self._selection_rect()
            if selection is not None:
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

        if self._mode is SelectionMode.SELECTED:
            previous_action = self._hovered_toolbar_action
            self._hovered_toolbar_action = self._toolbar_action_at(pos)
            self._update_cursor_for_position(pos)
            if previous_action != self._hovered_toolbar_action:
                self.update()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if event.button() != Qt.MouseButton.LeftButton:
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

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() == Qt.Key.Key_Escape:
            self._cancel()
            return

        if event.key() in {Qt.Key.Key_Return, Qt.Key.Key_Enter}:
            if self._mode is SelectionMode.SELECTED:
                self._confirm_selection()
                return

        super().keyPressEvent(event)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        selection = self._selection_rect()
        if selection is None or selection.isEmpty():
            painter.fillRect(self.rect(), MASK_COLOR)
        else:
            for mask_rect in calculate_mask_rects(self.rect(), selection):
                painter.fillRect(mask_rect, MASK_COLOR)

            painter.setPen(QPen(ACCENT_COLOR, 2))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRect(selection.adjusted(0, 0, -1, -1))
            if self._mode in {
                SelectionMode.SELECTED,
                SelectionMode.MOVING,
                SelectionMode.RESIZING,
            }:
                self._draw_resize_handles(painter, selection)
            self._draw_size_label(painter, selection)

            if self._mode is SelectionMode.SELECTED:
                self._draw_toolbar(painter, selection)

        painter.end()

    def _start_drag(self, pos: QPoint) -> None:
        self._start_pos = pos
        self._end_pos = pos
        self._drag_start_pos = None
        self._drag_start_rect = None
        self._active_handle = None
        self._hovered_toolbar_action = None
        self._mode = SelectionMode.DRAGGING
        self.setCursor(Qt.CursorShape.CrossCursor)

    def _confirm_selection(self) -> None:
        region = self._selected_region()
        if region is None:
            self._cancel()
            return

        self.hide()
        QTimer.singleShot(80, lambda selected=region: self.region_selected.emit(selected))
        QTimer.singleShot(100, self.close)

    def _cancel(self) -> None:
        self.hide()
        self.selection_cancelled.emit()
        self.close()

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
            if action == self._hovered_toolbar_action:
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(TOOLBAR_BUTTON_HOVER)
                painter.drawRoundedRect(button, 5, 5)

            if action == "cancel":
                self._draw_cancel_icon(painter, button)
            elif action == "confirm":
                self._draw_confirm_icon(painter, button)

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

        width = TOOLBAR_BUTTON_SIZE * 2 + 28
        return place_toolbar_rect(
            bounds=self.rect(),
            selection=selection,
            toolbar_size=QSize(width, TOOLBAR_HEIGHT),
            margin=TOOLBAR_MARGIN,
        )

    def _toolbar_buttons(self, toolbar: QRect) -> list[tuple[str, QRect]]:
        top = toolbar.y() + (toolbar.height() - TOOLBAR_BUTTON_SIZE) // 2
        x = toolbar.x() + 10
        return [
            ("cancel", QRect(x, top, TOOLBAR_BUTTON_SIZE, TOOLBAR_BUTTON_SIZE)),
            (
                "confirm",
                QRect(
                    x + TOOLBAR_BUTTON_SIZE + 8,
                    top,
                    TOOLBAR_BUTTON_SIZE,
                    TOOLBAR_BUTTON_SIZE,
                ),
            ),
        ]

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

        handle = self._resize_handle_at(pos, selection)
        if handle is not None:
            self._set_cursor_for_handle(handle)
            return

        if selection.contains(pos):
            self.setCursor(Qt.CursorShape.SizeAllCursor)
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
        on_selected: Callable[[ScreenRegion], None],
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
