from __future__ import annotations

from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QKeyEvent, QMouseEvent, QPixmap
from PySide6.QtWidgets import QLabel, QWidget

from client.app.screenshot.capture import CapturedScreenshot


class PinWindow(QWidget):
    def __init__(
        self,
        screenshot: CapturedScreenshot,
        alternate_screenshot: CapturedScreenshot | None = None,
        title: str = "截图贴图",
        tooltip: str = "Drag to move. Click to toggle image if available. Right-click or press Esc to close.",
    ) -> None:
        super().__init__()
        self.screenshot = screenshot
        self._primary_screenshot = screenshot
        self._alternate_screenshot = alternate_screenshot
        self._current_screenshot = screenshot
        self._drag_start: QPoint | None = None
        self._press_position: QPoint | None = None
        self._did_drag = False

        pixmap = self._load_pixmap(screenshot)

        self.setWindowTitle(title)
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setToolTip(tooltip)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setFixedSize(pixmap.size())
        self.move(screenshot.region.x, screenshot.region.y)

        self._image_label = QLabel(self)
        self._image_label.setPixmap(pixmap)
        self._image_label.setGeometry(self.rect())
        self._image_label.setScaledContents(False)
        self._image_label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

    @property
    def current_screenshot(self) -> CapturedScreenshot:
        return self._current_screenshot

    def set_images(
        self,
        screenshot: CapturedScreenshot,
        alternate_screenshot: CapturedScreenshot | None = None,
    ) -> None:
        self.screenshot = screenshot
        self._primary_screenshot = screenshot
        self._alternate_screenshot = alternate_screenshot
        self._set_image(screenshot)

    def toggle_image(self) -> None:
        if self._alternate_screenshot is None:
            return

        if self._current_screenshot is self._primary_screenshot:
            self._set_image(self._alternate_screenshot)
        else:
            self._set_image(self._primary_screenshot)

    def _set_image(self, screenshot: CapturedScreenshot) -> None:
        pixmap = self._load_pixmap(screenshot)
        self._current_screenshot = screenshot
        self._image_label.setPixmap(pixmap)
        self.setFixedSize(pixmap.size())
        self._image_label.setGeometry(self.rect())

    def _load_pixmap(self, screenshot: CapturedScreenshot) -> QPixmap:
        pixmap = QPixmap()
        if not pixmap.loadFromData(screenshot.png_bytes, "PNG"):
            raise ValueError("无法加载贴图截图。")
        return pixmap

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.RightButton:
            self.close()
            return

        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_start = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            self._press_position = event.globalPosition().toPoint()
            self._did_drag = False
            event.accept()
            return

        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._drag_start is None or not event.buttons() & Qt.MouseButton.LeftButton:
            super().mouseMoveEvent(event)
            return

        if self._press_position is not None:
            distance = (
                event.globalPosition().toPoint() - self._press_position
            ).manhattanLength()
            if distance > 3:
                self._did_drag = True

        if self._did_drag:
            self.move(event.globalPosition().toPoint() - self._drag_start)
        event.accept()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            if not self._did_drag:
                self.toggle_image()
            self._drag_start = None
            self._press_position = None
            self._did_drag = False
            event.accept()
            return

        super().mouseReleaseEvent(event)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() == Qt.Key.Key_Escape:
            self.close()
            return

        super().keyPressEvent(event)
