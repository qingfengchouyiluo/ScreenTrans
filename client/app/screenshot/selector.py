from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QPoint, QRect, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QKeyEvent, QMouseEvent, QPainter, QPen
from PySide6.QtWidgets import QApplication, QWidget

from client.app.screenshot.capture import ScreenRegion, normalize_region


class SelectionOverlay(QWidget):
    region_selected = Signal(object)
    selection_cancelled = Signal()

    def __init__(self, virtual_geometry: QRect | None = None) -> None:
        super().__init__()
        self._virtual_geometry = virtual_geometry or self._get_virtual_geometry()
        self._start_pos: QPoint | None = None
        self._end_pos: QPoint | None = None
        self._is_selecting = False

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

        self._start_pos = event.position().toPoint()
        self._end_pos = self._start_pos
        self._is_selecting = True
        self.update()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if not self._is_selecting:
            return

        self._end_pos = event.position().toPoint()
        self.update()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if event.button() != Qt.MouseButton.LeftButton or not self._is_selecting:
            return

        self._end_pos = event.position().toPoint()
        self._is_selecting = False
        self._finish_selection()

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() == Qt.Key.Key_Escape:
            self._cancel()
            return

        super().keyPressEvent(event)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor(0, 0, 0, 100))

        selection = self._selection_rect()
        if selection is not None:
            painter.fillRect(selection, QColor(255, 255, 255, 32))
            painter.setPen(QPen(QColor(0, 120, 215), 2))
            painter.drawRect(selection.adjusted(0, 0, -1, -1))

        painter.end()

    def _finish_selection(self) -> None:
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
            )
        except ValueError:
            return None

    def _selection_rect(self) -> QRect | None:
        if self._start_pos is None or self._end_pos is None:
            return None

        return QRect(self._start_pos, self._end_pos).normalized()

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
