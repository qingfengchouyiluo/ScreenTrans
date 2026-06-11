from __future__ import annotations

from io import BytesIO

from PIL import Image
from PySide6.QtCore import QEvent, QPoint, QPointF, Qt
from PySide6.QtGui import QKeyEvent, QMouseEvent, QWheelEvent
from PySide6.QtWidgets import QApplication

from client.app.pinboard.pin_window import PinWindow
from client.app.screenshot.capture import CapturedScreenshot, ScreenRegion


def make_png_screenshot(color: tuple[int, int, int]) -> CapturedScreenshot:
    image = Image.new("RGB", (24, 18), color=color)
    buffer = BytesIO()
    image.save(buffer, format="PNG")
    return CapturedScreenshot(
        region=ScreenRegion(x=0, y=0, width=24, height=18),
        width=24,
        height=18,
        png_bytes=buffer.getvalue(),
    )


class FakeClipboard:
    def __init__(self) -> None:
        self.copied: list[CapturedScreenshot] = []

    def copy(self, screenshot: CapturedScreenshot) -> None:
        self.copied.append(screenshot)


class FakeSaver:
    def __init__(self) -> None:
        self.saved: list[CapturedScreenshot] = []
        self.return_value = True

    def save(self, screenshot: CapturedScreenshot) -> bool:
        if self.return_value:
            self.saved.append(screenshot)
        return self.return_value


def test_pin_window_toggles_between_primary_and_alternate_image():
    app = QApplication.instance() or QApplication([])
    original = make_png_screenshot((240, 240, 240))
    translated = make_png_screenshot((20, 120, 220))
    window = PinWindow(translated, alternate_screenshot=original)

    try:
        assert window.current_screenshot is translated
        assert window.translation_source_screenshot is original

        window.toggle_image()
        assert window.current_screenshot is original
        assert window.translation_source_screenshot is original

        window.toggle_image()
        assert window.current_screenshot is translated
        assert window.translation_source_screenshot is original
    finally:
        window.close()
        app.processEvents()


def test_pin_window_wheel_scales_image_and_reset_restores_original_size():
    app = QApplication.instance() or QApplication([])
    screenshot = make_png_screenshot((240, 240, 240))
    window = PinWindow(screenshot)

    try:
        assert window.scale_factor == 1.0
        assert window.size().width() == 24
        assert window.size().height() == 18

        window.wheelEvent(
            QWheelEvent(
                QPointF(10, 10),
                QPointF(10, 10),
                QPoint(0, 0),
                QPoint(0, 120),
                Qt.MouseButton.NoButton,
                Qt.KeyboardModifier.NoModifier,
                Qt.ScrollPhase.NoScrollPhase,
                False,
            )
        )

        assert window.scale_factor > 1.0
        assert window.size().width() > 24
        assert window.size().height() > 18

        window.reset_size()

        assert window.scale_factor == 1.0
        assert window.size().width() == 24
        assert window.size().height() == 18
    finally:
        window.close()
        app.processEvents()


def test_pin_window_context_menu_exposes_image_actions():
    app = QApplication.instance() or QApplication([])
    screenshot = make_png_screenshot((240, 240, 240))
    window = PinWindow(screenshot)

    try:
        menu = window.create_context_menu()
        actions = [
            action.text()
            for action in menu.actions()
            if not action.isSeparator()
        ]

        assert actions == [
            "切换原图/译图",
            "复制图片",
            "保存图片",
            "重置大小",
            "关闭贴图",
        ]
        assert menu.actions()[0].isEnabled() is False
    finally:
        menu.close()
        window.close()
        app.processEvents()


def test_pin_window_copy_and_save_actions_use_current_image():
    app = QApplication.instance() or QApplication([])
    original = make_png_screenshot((240, 240, 240))
    translated = make_png_screenshot((20, 120, 220))
    clipboard = FakeClipboard()
    saver = FakeSaver()
    messages: list[str] = []
    window = PinWindow(
        translated,
        alternate_screenshot=original,
        clipboard=clipboard,
        screenshot_saver=saver,
        message_sink=messages.append,
    )

    try:
        window.toggle_image()
        assert window.current_screenshot is original

        window.copy_current_image()
        window.save_current_image()

        assert clipboard.copied == [original]
        assert saver.saved == [original]
        assert messages == [
            "已复制贴图到剪贴板：24 x 18 px。",
            "已保存贴图：24 x 18 px。",
        ]
    finally:
        window.close()
        app.processEvents()


def test_pin_window_context_menu_and_space_toggle_original_translation():
    app = QApplication.instance() or QApplication([])
    original = make_png_screenshot((240, 240, 240))
    translated = make_png_screenshot((20, 120, 220))
    messages: list[str] = []
    window = PinWindow(
        translated,
        alternate_screenshot=original,
        message_sink=messages.append,
    )

    try:
        menu = window.create_context_menu()
        actions = {action.text(): action for action in menu.actions()}
        assert actions["切换原图/译图"].isEnabled() is True

        actions["切换原图/译图"].trigger()
        assert window.current_screenshot is original
        assert messages[-1] == "已切换贴图显示：原图。"

        window.keyPressEvent(
            QKeyEvent(
                QEvent.Type.KeyPress,
                Qt.Key.Key_Space,
                Qt.KeyboardModifier.NoModifier,
            )
        )
        assert window.current_screenshot is translated
        assert messages[-1] == "已切换贴图显示：译图。"
    finally:
        menu.close()
        window.close()
        app.processEvents()


def test_pin_window_save_cancel_logs_message():
    app = QApplication.instance() or QApplication([])
    screenshot = make_png_screenshot((240, 240, 240))
    saver = FakeSaver()
    saver.return_value = False
    messages: list[str] = []
    window = PinWindow(
        screenshot,
        screenshot_saver=saver,
        message_sink=messages.append,
    )

    try:
        assert window.save_current_image() is False

        assert saver.saved == []
        assert messages == ["已取消保存贴图。"]
    finally:
        window.close()
        app.processEvents()


def test_pin_window_context_menu_actions_trigger_copy_save_reset_and_close():
    app = QApplication.instance() or QApplication([])
    screenshot = make_png_screenshot((240, 240, 240))
    clipboard = FakeClipboard()
    saver = FakeSaver()
    messages: list[str] = []
    window = PinWindow(
        screenshot,
        clipboard=clipboard,
        screenshot_saver=saver,
        message_sink=messages.append,
    )
    destroyed: list[bool] = []
    window.destroyed.connect(lambda: destroyed.append(True))
    window.show()
    menu = None

    try:
        window.set_scale_factor(1.5)
        menu = window.create_context_menu()
        actions = {action.text(): action for action in menu.actions()}

        actions["复制图片"].trigger()
        actions["保存图片"].trigger()
        actions["重置大小"].trigger()

        assert clipboard.copied == [screenshot]
        assert saver.saved == [screenshot]
        assert window.scale_factor == 1.0
        assert messages == [
            "已复制贴图到剪贴板：24 x 18 px。",
            "已保存贴图：24 x 18 px。",
            "已重置贴图大小：24 x 18 px。",
        ]

        actions["关闭贴图"].trigger()
        app.processEvents()

        assert destroyed == [True]
        assert messages[-1] == "已关闭贴图窗口。"
    finally:
        if menu is not None and not destroyed:
            menu.close()
        if not destroyed:
            window.close()
        app.processEvents()


def test_pin_window_keyboard_shortcuts_copy_save_and_reset():
    app = QApplication.instance() or QApplication([])
    screenshot = make_png_screenshot((240, 240, 240))
    clipboard = FakeClipboard()
    saver = FakeSaver()
    messages: list[str] = []
    window = PinWindow(
        screenshot,
        clipboard=clipboard,
        screenshot_saver=saver,
        message_sink=messages.append,
    )

    try:
        window.set_scale_factor(1.5)

        window.keyPressEvent(
            QKeyEvent(
                QEvent.Type.KeyPress,
                Qt.Key.Key_C,
                Qt.KeyboardModifier.ControlModifier,
            )
        )
        window.keyPressEvent(
            QKeyEvent(
                QEvent.Type.KeyPress,
                Qt.Key.Key_S,
                Qt.KeyboardModifier.ControlModifier,
            )
        )
        window.keyPressEvent(
            QKeyEvent(
                QEvent.Type.KeyPress,
                Qt.Key.Key_0,
                Qt.KeyboardModifier.ControlModifier,
            )
        )

        assert clipboard.copied == [screenshot]
        assert saver.saved == [screenshot]
        assert window.scale_factor == 1.0
        assert messages == [
            "已复制贴图到剪贴板：24 x 18 px。",
            "已保存贴图：24 x 18 px。",
            "已重置贴图大小：24 x 18 px。",
        ]
    finally:
        window.close()
        app.processEvents()


def test_pin_window_double_click_and_ctrl_w_close_window():
    app = QApplication.instance() or QApplication([])
    screenshot = make_png_screenshot((240, 240, 240))
    window = PinWindow(screenshot)
    destroyed: list[bool] = []
    window.destroyed.connect(lambda: destroyed.append(True))
    window.show()

    try:
        window.mouseDoubleClickEvent(
            QMouseEvent(
                QEvent.Type.MouseButtonDblClick,
                QPointF(5, 5),
                QPointF(5, 5),
                Qt.MouseButton.LeftButton,
                Qt.MouseButton.LeftButton,
                Qt.KeyboardModifier.NoModifier,
            )
        )
        app.processEvents()

        assert destroyed == [True]
    finally:
        if not destroyed:
            window.close()
        app.processEvents()

    second_window = PinWindow(screenshot)
    second_destroyed: list[bool] = []
    second_window.destroyed.connect(lambda: second_destroyed.append(True))
    second_window.show()
    try:
        second_window.keyPressEvent(
            QKeyEvent(
                QEvent.Type.KeyPress,
                Qt.Key.Key_W,
                Qt.KeyboardModifier.ControlModifier,
            )
        )
        app.processEvents()

        assert second_destroyed == [True]
    finally:
        if not second_destroyed:
            second_window.close()
        app.processEvents()


def test_pin_window_updates_images_and_keeps_toggle_behavior():
    app = QApplication.instance() or QApplication([])
    first = make_png_screenshot((240, 240, 240))
    original = make_png_screenshot((20, 120, 220))
    translated = make_png_screenshot((220, 80, 20))
    window = PinWindow(first)

    try:
        assert window.current_screenshot is first

        window.set_images(translated, alternate_screenshot=original)
        assert window.screenshot is translated
        assert window.current_screenshot is translated

        window.toggle_image()
        assert window.current_screenshot is original

        window.toggle_image()
        assert window.current_screenshot is translated
    finally:
        window.close()
        app.processEvents()
