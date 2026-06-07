from __future__ import annotations

from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QKeyEvent, QMouseEvent, QPixmap
from PySide6.QtWidgets import QLabel, QWidget

from client.app.screenshot.capture import CapturedScreenshot


class PinWindow(QWidget):
    def __init__(
        self,
        screenshot: CapturedScreenshot,
        title: str = "Pinned Screenshot",
        tooltip: str = "Drag to move. Right-click or press Esc to close.",
    ) -> None:
        super().__init__()
        self.screenshot = screenshot
        self._drag_start: QPoint | None = None

        pixmap = QPixmap()
        if not pixmap.loadFromData(screenshot.png_bytes, "PNG"):
            raise ValueError("Unable to load pinned screenshot image.")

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

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.RightButton:
            self.close()
            return

        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_start = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            event.accept()
            return

        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._drag_start is None or not event.buttons() & Qt.MouseButton.LeftButton:
            super().mouseMoveEvent(event)
            return

        self.move(event.globalPosition().toPoint() - self._drag_start)
        event.accept()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_start = None
            event.accept()
            return

        super().mouseReleaseEvent(event)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() == Qt.Key.Key_Escape:
            self.close()
            return

        super().keyPressEvent(event)
