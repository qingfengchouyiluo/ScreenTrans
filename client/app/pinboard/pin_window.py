from __future__ import annotations

from collections.abc import Callable
from typing import Protocol

from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QContextMenuEvent, QKeyEvent, QMouseEvent, QPixmap, QWheelEvent
from PySide6.QtWidgets import QLabel, QMenu, QWidget

from client.app.screenshot.capture import CapturedScreenshot
from client.app.screenshot.clipboard import QtScreenshotClipboard
from client.app.screenshot.saver import QtScreenshotSaver


MIN_SCALE_FACTOR = 0.2
MAX_SCALE_FACTOR = 5.0
WHEEL_SCALE_STEP = 1.12


class ScreenshotClipboard(Protocol):
    def copy(self, screenshot: CapturedScreenshot) -> None: ...


class ScreenshotSaver(Protocol):
    def save(self, screenshot: CapturedScreenshot) -> bool: ...


class PinWindow(QWidget):
    def __init__(
        self,
        screenshot: CapturedScreenshot,
        alternate_screenshot: CapturedScreenshot | None = None,
        title: str = "截图贴图",
        tooltip: str = (
            "拖动移动。单击切换原图/译图。滚轮缩放。"
            "Ctrl+C 复制，Ctrl+S 保存，Ctrl+0 重置，右键打开菜单。"
        ),
        clipboard: ScreenshotClipboard | None = None,
        screenshot_saver: ScreenshotSaver | None = None,
        message_sink: Callable[[str], None] | None = None,
    ) -> None:
        super().__init__()
        self.screenshot = screenshot
        self._primary_screenshot = screenshot
        self._alternate_screenshot = alternate_screenshot
        self._current_screenshot = screenshot
        self._clipboard = clipboard
        self._screenshot_saver = screenshot_saver
        self._message_sink = message_sink
        self._drag_start: QPoint | None = None
        self._press_position: QPoint | None = None
        self._did_drag = False
        self._scale_factor = 1.0
        self._base_pixmap = self._load_pixmap(screenshot)

        self.setWindowTitle(title)
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setToolTip(tooltip)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.move(screenshot.region.x, screenshot.region.y)

        self._image_label = QLabel(self)
        self._image_label.setScaledContents(False)
        self._image_label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self._apply_scaled_pixmap()

    @property
    def current_screenshot(self) -> CapturedScreenshot:
        return self._current_screenshot

    @property
    def translation_source_screenshot(self) -> CapturedScreenshot:
        return self._alternate_screenshot or self._current_screenshot

    @property
    def scale_factor(self) -> float:
        return self._scale_factor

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

    def toggle_image_with_feedback(self) -> None:
        if self._alternate_screenshot is None:
            self._log("当前贴图没有可切换的原图/译图。")
            return

        self.toggle_image()
        self._log(f"已切换贴图显示：{self._current_image_label()}。")

    def _set_image(self, screenshot: CapturedScreenshot) -> None:
        self._current_screenshot = screenshot
        self._base_pixmap = self._load_pixmap(screenshot)
        self._apply_scaled_pixmap()

    def _load_pixmap(self, screenshot: CapturedScreenshot) -> QPixmap:
        pixmap = QPixmap()
        if not pixmap.loadFromData(screenshot.png_bytes, "PNG"):
            raise ValueError("无法加载贴图截图。")
        return pixmap

    def copy_current_image(self) -> None:
        clipboard = self._clipboard or QtScreenshotClipboard()
        try:
            clipboard.copy(self._current_screenshot)
        except Exception as exc:
            self._log(f"复制贴图到剪贴板失败：{exc}")
            return

        self._log(
            "已复制贴图到剪贴板："
            f"{self._current_screenshot.width} x {self._current_screenshot.height} px。"
        )

    def save_current_image(self) -> bool:
        saver = self._screenshot_saver or QtScreenshotSaver()
        try:
            saved = saver.save(self._current_screenshot)
        except Exception as exc:
            self._log(f"保存贴图失败：{exc}")
            return False

        if saved:
            self._log(
                "已保存贴图："
                f"{self._current_screenshot.width} x {self._current_screenshot.height} px。"
            )
        else:
            self._log("已取消保存贴图。")
        return saved

    def reset_size(self) -> None:
        self.set_scale_factor(1.0)
        self._log(
            "已重置贴图大小："
            f"{self._current_screenshot.width} x {self._current_screenshot.height} px。"
        )

    def set_scale_factor(self, scale_factor: float) -> None:
        clamped = max(MIN_SCALE_FACTOR, min(MAX_SCALE_FACTOR, scale_factor))
        self._scale_factor = clamped
        self._apply_scaled_pixmap()

    def create_context_menu(self) -> QMenu:
        menu = QMenu(self)
        toggle_action = menu.addAction("切换原图/译图")
        toggle_action.setEnabled(self._alternate_screenshot is not None)
        toggle_action.triggered.connect(
            lambda _checked=False: self.toggle_image_with_feedback()
        )
        menu.addSeparator()
        copy_action = menu.addAction("复制图片")
        copy_action.triggered.connect(lambda _checked=False: self.copy_current_image())
        save_action = menu.addAction("保存图片")
        save_action.triggered.connect(lambda _checked=False: self.save_current_image())
        reset_action = menu.addAction("重置大小")
        reset_action.triggered.connect(lambda _checked=False: self.reset_size())
        close_action = menu.addAction("关闭贴图")
        close_action.triggered.connect(lambda _checked=False: self._close_from_context_menu())
        return menu

    def _show_context_menu(self, global_pos: QPoint) -> None:
        menu = self.create_context_menu()
        menu.exec(global_pos)

    def _close_from_context_menu(self) -> None:
        self._log("已关闭贴图窗口。")
        self.close()

    def _log(self, message: str) -> None:
        if self._message_sink is not None:
            self._message_sink(message)

    def _current_image_label(self) -> str:
        if self._alternate_screenshot is None:
            return "当前图"
        if self._current_screenshot is self._alternate_screenshot:
            return "原图"
        return "译图"

    def _apply_scaled_pixmap(self) -> None:
        width = max(1, round(self._base_pixmap.width() * self._scale_factor))
        height = max(1, round(self._base_pixmap.height() * self._scale_factor))
        scaled = self._base_pixmap.scaled(
            width,
            height,
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        self._image_label.setPixmap(scaled)
        self.setFixedSize(scaled.size())
        self._image_label.setGeometry(self.rect())

    def _zoom_by_wheel_delta(self, delta_y: int) -> None:
        if delta_y == 0:
            return

        steps = max(1, abs(delta_y) // 120)
        direction = 1 if delta_y > 0 else -1
        factor = WHEEL_SCALE_STEP**steps
        if direction < 0:
            factor = 1 / factor
        self.set_scale_factor(self._scale_factor * factor)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.RightButton:
            self._show_context_menu(event.globalPosition().toPoint())
            event.accept()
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

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.close()
            event.accept()
            return

        super().mouseDoubleClickEvent(event)

    def contextMenuEvent(self, event: QContextMenuEvent) -> None:
        event.accept()
        self._show_context_menu(event.globalPos())

    def wheelEvent(self, event: QWheelEvent) -> None:
        self._zoom_by_wheel_delta(event.angleDelta().y())
        event.accept()

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() == Qt.Key.Key_Space:
            self.toggle_image_with_feedback()
            event.accept()
            return

        if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            if event.key() == Qt.Key.Key_C:
                self.copy_current_image()
                event.accept()
                return

            if event.key() == Qt.Key.Key_S:
                self.save_current_image()
                event.accept()
                return

            if event.key() == Qt.Key.Key_0:
                self.reset_size()
                event.accept()
                return

        if event.key() == Qt.Key.Key_Escape or (
            event.key() == Qt.Key.Key_W
            and event.modifiers() & Qt.KeyboardModifier.ControlModifier
        ):
            self.close()
            event.accept()
            return

        super().keyPressEvent(event)
