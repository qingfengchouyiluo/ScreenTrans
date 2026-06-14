from __future__ import annotations

from pathlib import Path

from PySide6.QtGui import QAction
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QGroupBox,
    QLineEdit,
    QPushButton,
    QScrollArea,
)

from client.app.config import ClientConfig
from client.app.hotkeys import HotkeyMap
from client.app.screenshot.capture import CapturedScreenshot, ScreenRegion
from client.app.translation.client import BackendHealth
from client.app.translation.history import TranslationHistoryEntry
from client.app.ui.tray import (
    ClientMainWindow,
    create_tray_icon,
    create_tray_menu,
    load_screentrans_icon,
)
from shared.local_server_config import LocalServerConfig


def test_main_window_exposes_language_and_backend_status_controls(tmp_path):
    app = QApplication.instance() or QApplication([])
    config = ClientConfig(
        app_name="ScreenTrans",
        app_version="0.2.0-rc1",
        backend_url="http://127.0.0.1:8000",
        target_language="ja",
        settings_path=Path(tmp_path / "settings.json"),
        local_server_config_path=Path(tmp_path / "server.local.ps1"),
        local_server_config=LocalServerConfig(
            provider="openai_compatible",
            base_url="http://127.0.0.1:8317/v1",
            api_key="test-key",
            model="test-vision-model",
            text_model="test-text-model",
        ),
        help_readme_path=Path(tmp_path / "README.txt"),
    )
    window = ClientMainWindow(config)

    try:
        language_codes = [
            window.target_language_combo.itemData(index)
            for index in range(window.target_language_combo.count())
        ]

        assert language_codes == ["zh-CN", "en", "ja", "ko"]
        assert window.current_target_language() == "ja"
        mode_codes = [
            window.translation_mode_combo.itemData(index)
            for index in range(window.translation_mode_combo.count())
        ]
        assert mode_codes == ["auto", "vision", "ocr_text"]
        assert window.current_translation_mode() == "auto"
        speed_codes = [
            window.translation_speed_combo.itemData(index)
            for index in range(window.translation_speed_combo.count())
        ]
        assert speed_codes == ["balanced", "fast", "quality"]
        assert window.current_translation_speed() == "balanced"

        window.set_backend_connected("openai_compatible")
        window.set_last_request_id("openai_compatible_123")

        assert "已连接" in window.connection_label.text()
        assert "openai_compatible" in window.provider_label.text()
        assert "openai_compatible_123" in window.request_id_label.text()
        assert window.api_provider_combo.currentData() == "openai_compatible"
        assert window.api_base_url_edit.text() == "http://127.0.0.1:8317/v1"
        assert window.api_model_edit.text() == "test-vision-model"
        assert window.api_text_model_edit.text() == "test-text-model"
        assert window.api_key_edit.echoMode() == QLineEdit.EchoMode.Password
        assert window.setup_status_label.text() == "正在检查后端和 API 配置..."
    finally:
        window.close()
        app.processEvents()


def test_settings_combo_boxes_ignore_mouse_wheel(tmp_path):
    app = QApplication.instance() or QApplication([])
    config = ClientConfig(
        app_name="ScreenTrans",
        app_version="0.2.0-rc1",
        backend_url="http://127.0.0.1:8000",
        target_language="zh-CN",
        settings_path=Path(tmp_path / "settings.json"),
        local_server_config_path=Path(tmp_path / "server.local.ps1"),
        local_server_config=LocalServerConfig(),
        help_readme_path=Path(tmp_path / "README.txt"),
    )
    window = ClientMainWindow(config)

    class FakeWheelEvent:
        def __init__(self) -> None:
            self.ignored = False

        def ignore(self) -> None:
            self.ignored = True

    try:
        combo_boxes = [
            window.target_language_combo,
            window.translation_mode_combo,
            window.translation_speed_combo,
            window.capture_hotkey_combo,
            window.pin_hotkey_combo,
            window.translate_hotkey_combo,
            window.api_provider_combo,
        ]

        assert all(isinstance(combo, QComboBox) for combo in combo_boxes)

        for combo in combo_boxes:
            combo.setCurrentIndex(0)
            event = FakeWheelEvent()

            combo.wheelEvent(event)

            assert event.ignored is True
            assert combo.currentIndex() == 0
    finally:
        window.close()
        app.processEvents()


def test_main_window_emits_api_config_save_and_backend_test_signals(tmp_path):
    app = QApplication.instance() or QApplication([])
    config = ClientConfig(
        app_name="ScreenTrans",
        app_version="0.2.0-rc1",
        backend_url="http://127.0.0.1:8000",
        target_language="zh-CN",
        settings_path=Path(tmp_path / "settings.json"),
        local_server_config_path=Path(tmp_path / "server.local.ps1"),
        local_server_config=LocalServerConfig(),
        help_readme_path=Path(tmp_path / "README.txt"),
    )
    window = ClientMainWindow(config)
    saved_configs: list[LocalServerConfig] = []
    backend_tests: list[bool] = []
    provider_checks: list[bool] = []
    window.api_config_save_requested.connect(saved_configs.append)
    window.backend_test_requested.connect(lambda: backend_tests.append(True))
    window.provider_check_requested.connect(lambda: provider_checks.append(True))

    try:
        provider_index = window.api_provider_combo.findData("openai_compatible")
        window.api_provider_combo.setCurrentIndex(provider_index)
        window.api_base_url_edit.setText("http://127.0.0.1:8317/v1")
        window.api_key_edit.setText("test-key")
        window.api_model_edit.setText("test-vision-model")
        window.api_text_model_edit.setText("test-text-model")
        window.api_text_timeout_edit.setText("18.5")
        window.api_text_retry_checkbox.setChecked(True)

        window.show_api_key_checkbox.setChecked(True)
        assert window.api_key_edit.echoMode() == QLineEdit.EchoMode.Normal

        window.save_api_config_button.click()
        window.test_backend_button.click()
        window.test_provider_button.click()

        assert saved_configs == [
            LocalServerConfig(
                provider="openai_compatible",
                base_url="http://127.0.0.1:8317/v1",
                api_key="test-key",
                model="test-vision-model",
                text_model="test-text-model",
                text_timeout_seconds=18.5,
                text_retry_enabled=True,
            )
        ]
        assert backend_tests == [True]
        assert provider_checks == [True]
    finally:
        window.close()
        app.processEvents()


def test_main_window_shows_api_config_save_feedback(tmp_path):
    app = QApplication.instance() or QApplication([])
    config = ClientConfig(
        app_name="ScreenTrans",
        app_version="0.2.0-rc1",
        backend_url="http://127.0.0.1:8000",
        target_language="zh-CN",
        settings_path=Path(tmp_path / "settings.json"),
        local_server_config_path=Path(tmp_path / "server.local.ps1"),
        local_server_config=LocalServerConfig(),
        help_readme_path=Path(tmp_path / "README.txt"),
    )
    window = ClientMainWindow(config)
    saved_configs: list[LocalServerConfig] = []
    window.api_config_save_requested.connect(saved_configs.append)

    try:
        provider_index = window.api_provider_combo.findData("openai_compatible")
        window.api_provider_combo.setCurrentIndex(provider_index)
        window.api_base_url_edit.setText("http://127.0.0.1:8317/v1")
        window.api_key_edit.setText("test-key")
        window.api_model_edit.setText("test-vision-model")

        assert "尚未保存" in window.api_config_feedback_label.text()

        window.save_api_config_button.click()

        assert saved_configs
        assert "正在保存 API 配置" in window.api_config_feedback_label.text()
        assert "正在保存 API 配置" in window.status_label.text()

        window.set_api_config_save_result(
            "API 配置已保存，并已通知后端重新加载。"
        )

        assert "API 配置已保存" in window.api_config_feedback_label.text()
        assert "API 配置已保存" in window.status_label.text()
    finally:
        window.close()
        app.processEvents()


def test_main_window_blocks_real_api_save_when_base_url_is_only_placeholder(tmp_path):
    app = QApplication.instance() or QApplication([])
    config = ClientConfig(
        app_name="ScreenTrans",
        app_version="0.2.0-rc1",
        backend_url="http://127.0.0.1:8000",
        target_language="zh-CN",
        settings_path=Path(tmp_path / "settings.json"),
        local_server_config_path=Path(tmp_path / "server.local.ps1"),
        local_server_config=LocalServerConfig(),
        help_readme_path=Path(tmp_path / "README.txt"),
    )
    window = ClientMainWindow(config)
    saved_configs: list[LocalServerConfig] = []
    window.api_config_save_requested.connect(saved_configs.append)

    try:
        provider_index = window.api_provider_combo.findData("cpamc")
        window.api_provider_combo.setCurrentIndex(provider_index)
        window.api_base_url_edit.clear()
        window.api_key_edit.setText("test-key")
        window.api_model_edit.setText("test-vision-model")

        window.save_api_config_button.click()

        assert saved_configs == []
        assert "Base URL" in window.status_label.text()
        assert "Base URL" in window.api_config_feedback_label.text()
        assert "灰色内容只是示例" in window.event_log.toPlainText()
        assert window.api_base_url_edit.placeholderText() == "例如：http://127.0.0.1:8317/v1"
    finally:
        window.close()
        app.processEvents()


def test_main_window_provider_check_button_tracks_active_state(tmp_path):
    app = QApplication.instance() or QApplication([])
    config = ClientConfig(
        app_name="ScreenTrans",
        app_version="0.2.0-rc1",
        backend_url="http://127.0.0.1:8000",
        target_language="zh-CN",
        settings_path=Path(tmp_path / "settings.json"),
        local_server_config_path=Path(tmp_path / "server.local.ps1"),
        local_server_config=LocalServerConfig(),
        help_readme_path=Path(tmp_path / "README.txt"),
    )
    window = ClientMainWindow(config)

    try:
        assert window.test_provider_button.isEnabled()

        window.set_provider_check_active(True)

        assert not window.test_provider_button.isEnabled()
        assert window.test_provider_button.text() == "测试中..."

        window.set_provider_check_active(False)

        assert window.test_provider_button.isEnabled()
        assert window.test_provider_button.text() == "测试 API"
    finally:
        window.close()
        app.processEvents()


def test_main_window_exposes_translation_mode_setting(tmp_path):
    app = QApplication.instance() or QApplication([])
    config = ClientConfig(
        app_name="ScreenTrans",
        app_version="0.2.0-rc1",
        backend_url="http://127.0.0.1:8000",
        target_language="zh-CN",
        settings_path=Path(tmp_path / "settings.json"),
        local_server_config_path=Path(tmp_path / "server.local.ps1"),
        local_server_config=LocalServerConfig(),
        help_readme_path=Path(tmp_path / "README.txt"),
        translation_mode="ocr_text",
    )
    window = ClientMainWindow(config)
    changed_modes: list[str] = []
    window.translation_mode_changed.connect(changed_modes.append)

    try:
        assert window.current_translation_mode() == "ocr_text"

        mode_index = window.translation_mode_combo.findData("vision")
        window.translation_mode_combo.setCurrentIndex(mode_index)

        assert changed_modes == ["vision"]
        assert window.current_translation_mode() == "vision"
    finally:
        window.close()
        app.processEvents()


def test_main_window_exposes_translation_speed_setting(tmp_path):
    app = QApplication.instance() or QApplication([])
    config = ClientConfig(
        app_name="ScreenTrans",
        app_version="0.2.0-rc1",
        backend_url="http://127.0.0.1:8000",
        target_language="zh-CN",
        settings_path=Path(tmp_path / "settings.json"),
        local_server_config_path=Path(tmp_path / "server.local.ps1"),
        local_server_config=LocalServerConfig(),
        help_readme_path=Path(tmp_path / "README.txt"),
        translation_speed="fast",
    )
    window = ClientMainWindow(config)
    changed_speeds: list[str] = []
    window.translation_speed_changed.connect(changed_speeds.append)

    try:
        assert window.current_translation_speed() == "fast"

        speed_index = window.translation_speed_combo.findData("quality")
        window.translation_speed_combo.setCurrentIndex(speed_index)

        assert changed_speeds == ["quality"]
        assert window.current_translation_speed() == "quality"
    finally:
        window.close()
        app.processEvents()


def test_main_window_has_typeless_sidebar_navigation_and_home_status(tmp_path):
    app = QApplication.instance() or QApplication([])
    config = ClientConfig(
        app_name="ScreenTrans",
        app_version="0.2.0-rc1",
        backend_url="http://127.0.0.1:8000",
        target_language="zh-CN",
        settings_path=Path(tmp_path / "settings.json"),
        local_server_config_path=Path(tmp_path / "server.local.ps1"),
        local_server_config=LocalServerConfig(),
        help_readme_path=Path(tmp_path / "README.txt"),
    )
    window = ClientMainWindow(config)

    try:
        assert window.home_title_label.text() == "截图翻译，贴回原处"
        assert "F1 框选截图" in window.home_shortcut_label.text()
        assert "F2 固定贴图" in window.home_shortcut_label.text()
        assert "F3 翻译当前截图" in window.home_shortcut_label.text()
        assert list(window.nav_buttons) == ["首页", "历史记录", "截图贴图", "设置"]
        assert window.page_stack.currentWidget() is window.home_page

        window.nav_buttons["设置"].click()
        assert window.page_stack.currentWidget() is window.settings_page

        window.nav_buttons["历史记录"].click()
        assert window.page_stack.currentWidget() is window.history_page

        window.nav_buttons["首页"].click()
        assert window.page_stack.currentWidget() is window.home_page
    finally:
        window.close()
        app.processEvents()


def test_main_window_home_status_cards_update_from_backend_health(tmp_path):
    app = QApplication.instance() or QApplication([])
    config = ClientConfig(
        app_name="ScreenTrans",
        app_version="0.2.0-rc1",
        backend_url="http://127.0.0.1:8000",
        target_language="ko",
        settings_path=Path(tmp_path / "settings.json"),
        local_server_config_path=Path(tmp_path / "server.local.ps1"),
        local_server_config=LocalServerConfig(),
        help_readme_path=Path(tmp_path / "README.txt"),
    )
    window = ClientMainWindow(config)

    try:
        window.set_backend_connected(
            provider="openai_compatible",
            real_api=True,
            base_url="http://127.0.0.1:8317/v1",
            model="test-vision-model",
            text_model="test-text-model",
            text_timeout_seconds=18.5,
            text_retry_enabled=True,
            provider_configured=True,
        )
        window.set_last_request_id("openai_compatible_123")

        assert "한국어" in window.home_language_value_label.text()
        assert window.home_page.isAncestorOf(window.home_connection_value_label)
        assert window.home_page.isAncestorOf(window.home_provider_value_label)
        assert window.home_page.isAncestorOf(window.home_real_api_value_label)
        assert window.home_page.isAncestorOf(window.home_request_id_value_label)
        assert window.home_connection_value_label.text() == "已连接"
        assert window.home_provider_value_label.text() == "OpenAI 兼容"
        assert window.home_real_api_value_label.text() == "是"
        assert window.home_request_id_value_label.text().startswith("...")
        assert window.home_request_id_value_label.text().endswith("ible_123")
        assert window.connection_label.text() == "已连接"
        assert window.provider_label.text() == "openai_compatible"
        assert window.real_api_label.text() == "是"
        assert window.request_id_label.text() == "openai_compatible_123"
        assert window.active_text_timeout_label.text() == "18.5 秒"
        assert window.active_text_retry_label.text() == "开启"
    finally:
        window.close()
        app.processEvents()


def test_main_window_home_quick_actions_are_clear_and_operable(tmp_path):
    app = QApplication.instance() or QApplication([])
    config = ClientConfig(
        app_name="ScreenTrans",
        app_version="0.2.0-rc1",
        backend_url="http://127.0.0.1:8000",
        target_language="zh-CN",
        settings_path=Path(tmp_path / "settings.json"),
        local_server_config_path=Path(tmp_path / "server.local.ps1"),
        local_server_config=LocalServerConfig(),
        help_readme_path=Path(tmp_path / "README.txt"),
    )
    window = ClientMainWindow(config)
    actions: list[str] = []
    window.capture_requested.connect(lambda: actions.append("capture"))
    window.pin_latest_requested.connect(lambda: actions.append("pin"))
    window.translate_latest_requested.connect(lambda: actions.append("translate"))
    window.cancel_translation_requested.connect(lambda: actions.append("cancel"))

    try:
        assert window.home_current_state_card.objectName() == "FeatureCard"
        assert "当前状态" in window.home_current_state_title_label.text()
        assert "检查中" in window.home_current_state_summary_label.text()
        assert window.home_quick_action_card.objectName() == "FeatureCard"
        assert window.home_capture_button.text() == "开始截图"
        assert window.home_pin_button.text() == "固定贴图"
        assert window.home_translate_button.text() == "立即翻译"
        assert window.home_copy_log_button.text() == "复制日志"
        assert window.home_clear_log_button.text() == "清空日志"
        assert window.home_cancel_translation_button.text() == "取消翻译"
        assert not window.home_cancel_translation_button.isEnabled()
        assert window.home_settings_button.text() == "配置设置"
        window.set_status_message("正在翻译测试。")
        window.record_system_message("测试日志内容。")
        window.home_copy_log_button.click()
        assert "当前状态：正在翻译测试。" in window.last_clipboard_text
        assert "测试日志内容。" in window.last_clipboard_text
        window.home_clear_log_button.click()
        assert "测试日志内容。" not in window.event_log.toPlainText()
        assert "已清空运行日志" in window.event_log.toPlainText()

        window.home_capture_button.click()
        window.home_pin_button.click()
        window.home_translate_button.click()
        window.home_settings_button.click()
        window.set_translation_active(True)
        assert not window.home_translate_button.isEnabled()
        assert window.home_cancel_translation_button.isEnabled()
        window.home_cancel_translation_button.click()
        window.set_translation_active(False)
        assert window.home_translate_button.isEnabled()
        assert not window.home_cancel_translation_button.isEnabled()

        assert actions == ["capture", "pin", "translate", "cancel"]
        assert window.page_stack.currentWidget() is window.settings_page
    finally:
        window.close()
        app.processEvents()


def test_main_window_event_log_keeps_recent_entries_only(tmp_path):
    app = QApplication.instance() or QApplication([])
    config = ClientConfig(
        app_name="ScreenTrans",
        app_version="0.2.0-rc1",
        backend_url="http://127.0.0.1:8000",
        target_language="zh-CN",
        settings_path=Path(tmp_path / "settings.json"),
        local_server_config_path=Path(tmp_path / "server.local.ps1"),
        local_server_config=LocalServerConfig(),
        help_readme_path=Path(tmp_path / "README.txt"),
    )
    window = ClientMainWindow(config)

    try:
        for index in range(360):
            window.record_system_message(f"日志 {index}")

        log_text = window.event_log.toPlainText()

        assert "日志 0" not in log_text
        assert "日志 359" in log_text
        assert window.event_log.document().blockCount() <= 300
    finally:
        window.close()
        app.processEvents()


def test_tray_menu_exposes_primary_actions(tmp_path):
    app = QApplication.instance() or QApplication([])
    config = ClientConfig(
        app_name="ScreenTrans",
        app_version="0.2.0-rc1",
        backend_url="http://127.0.0.1:8000",
        target_language="zh-CN",
        settings_path=Path(tmp_path / "settings.json"),
        local_server_config_path=Path(tmp_path / "server.local.ps1"),
        local_server_config=LocalServerConfig(),
        help_readme_path=Path(tmp_path / "README.txt"),
    )
    window = ClientMainWindow(config)
    actions: list[str] = []
    window.capture_requested.connect(lambda: actions.append("capture"))
    window.pin_latest_requested.connect(lambda: actions.append("pin"))
    window.translate_latest_requested.connect(lambda: actions.append("translate"))
    window.cancel_translation_requested.connect(lambda: actions.append("cancel"))

    try:
        menu = create_tray_menu(app, window)
        action_by_text = {
            action.text(): action
            for action in menu.actions()
            if isinstance(action, QAction) and action.text()
        }

        assert {
            "显示",
            "截图 (F1)",
            "贴图 (F2)",
            "翻译 (F3)",
            "取消翻译",
            "设置",
            "历史记录",
            "退出",
        }.issubset(action_by_text)

        action_by_text["截图 (F1)"].trigger()
        action_by_text["贴图 (F2)"].trigger()
        action_by_text["翻译 (F3)"].trigger()
        action_by_text["取消翻译"].trigger()

        assert actions == ["capture", "pin", "translate", "cancel"]

        action_by_text["设置"].trigger()
        assert window.page_stack.currentWidget() is window.settings_page

        action_by_text["历史记录"].trigger()
        assert window.page_stack.currentWidget() is window.history_page
    finally:
        window.close()
        app.processEvents()


def test_main_window_home_uses_modern_workspace_layout(tmp_path):
    app = QApplication.instance() or QApplication([])
    config = ClientConfig(
        app_name="ScreenTrans",
        app_version="0.2.0-rc1",
        backend_url="http://127.0.0.1:8000",
        target_language="zh-CN",
        settings_path=Path(tmp_path / "settings.json"),
        local_server_config_path=Path(tmp_path / "server.local.ps1"),
        local_server_config=LocalServerConfig(),
        help_readme_path=Path(tmp_path / "README.txt"),
    )
    window = ClientMainWindow(config)

    try:
        assert window.home_workspace_surface.objectName() == "WorkspaceSurface"
        assert window.home_hero_panel.objectName() == "HeroPanel"
        assert window.home_status_pill_label.objectName() == "HomeStatusPill"
        assert window.home_status_pill_label.text() == "后端检查中"
        assert window.home_status_grid.count() == 5
        assert window.home_page_layout.contentsMargins().top() >= 40
        assert window.home_workspace_surface.graphicsEffect() is not None
        assert len(window.home_status_cards) == 5
        for status_card in window.home_status_cards:
            assert status_card.minimumWidth() == 136
            assert status_card.minimumHeight() == 112
            assert status_card.maximumWidth() == 136
            assert status_card.maximumHeight() == 112
        assert window.home_page.isAncestorOf(window.home_shortcut_label) is False
        assert window.home_page.isAncestorOf(window.home_current_state_card) is False
        assert window.home_page.isAncestorOf(window.setup_status_label) is False
        assert window.home_page.isAncestorOf(window.home_language_value_label)
        assert window.home_page.isAncestorOf(window.home_connection_value_label)
        assert window.home_page.isAncestorOf(window.home_request_id_value_label)
        assert window.home_command_strip.objectName() == "CommandStrip"
        assert window.home_command_cards_layout.count() == 3
        assert window.home_capture_action_card.objectName() == "CommandCardCapture"
        assert window.home_pin_action_card.objectName() == "CommandCardPin"
        assert window.home_translate_action_card.objectName() == "CommandCardTranslate"
        assert window.home_capture_action_card.property("tone") == "blue"
        assert window.home_pin_action_card.property("tone") == "blueMuted"
        assert window.home_translate_action_card.property("tone") == "peach"
        assert [label.property("iconName") for label in window.home_command_icon_labels] == [
            "capture",
            "pin",
            "translate",
        ]
        assert all(not label.pixmap().isNull() for label in window.home_command_icon_labels)
        assert window.home_hero_description_label.objectName() == "HeroDescription"
        assert window.home_bottom_layout.count() == 2
        assert window.home_hero_panel.isAncestorOf(window.setup_status_label) is False
        assert window.home_capture_button.property("commandButton") is True
        assert window.home_pin_button.property("commandButton") is True
        assert window.home_translate_button.property("commandButton") is True
        assert window.home_cancel_translation_button.property("commandButton") is True
        assert window.pinboard_cancel_translation_button.property("commandButton") is True
        assert not window.pinboard_cancel_translation_button.isEnabled()
        window.set_translation_active(True)
        assert window.pinboard_cancel_translation_button.isEnabled()
        window.set_translation_active(False)
        assert window.home_capture_action_card.minimumHeight() <= 140
        assert window.home_pin_action_card.minimumHeight() <= 140
        assert window.home_translate_action_card.minimumHeight() <= 140
    finally:
        window.close()
        app.processEvents()


def test_main_window_exposes_hotkey_settings_and_emits_save_signal(tmp_path):
    app = QApplication.instance() or QApplication([])
    config = ClientConfig(
        app_name="ScreenTrans",
        app_version="0.2.0-rc1",
        backend_url="http://127.0.0.1:8000",
        target_language="zh-CN",
        settings_path=Path(tmp_path / "settings.json"),
        local_server_config_path=Path(tmp_path / "server.local.ps1"),
        local_server_config=LocalServerConfig(),
        help_readme_path=Path(tmp_path / "README.txt"),
        hotkeys=HotkeyMap(capture="F5", pin="F6", translate="F7"),
    )
    window = ClientMainWindow(config)
    saved_hotkeys: list[HotkeyMap] = []
    window.hotkeys_save_requested.connect(saved_hotkeys.append)

    try:
        assert window.current_hotkeys() == HotkeyMap(
            capture="F5",
            pin="F6",
            translate="F7",
        )

        capture_index = window.capture_hotkey_combo.findData("F8")
        pin_index = window.pin_hotkey_combo.findData("F9")
        translate_index = window.translate_hotkey_combo.findData("F10")
        window.capture_hotkey_combo.setCurrentIndex(capture_index)
        window.pin_hotkey_combo.setCurrentIndex(pin_index)
        window.translate_hotkey_combo.setCurrentIndex(translate_index)
        window.save_hotkeys_button.click()

        assert saved_hotkeys == [
            HotkeyMap(capture="F8", pin="F9", translate="F10")
        ]
        assert "F8 框选截图" in window.home_shortcut_label.text()
        assert "F9 固定贴图" in window.home_shortcut_label.text()
        assert "F10 翻译当前截图" in window.home_shortcut_label.text()
    finally:
        window.close()
        app.processEvents()


def test_main_window_restores_default_hotkeys_and_emits_save_signal(tmp_path):
    app = QApplication.instance() or QApplication([])
    config = ClientConfig(
        app_name="ScreenTrans",
        app_version="0.2.0-rc1",
        backend_url="http://127.0.0.1:8000",
        target_language="zh-CN",
        settings_path=Path(tmp_path / "settings.json"),
        local_server_config_path=Path(tmp_path / "server.local.ps1"),
        local_server_config=LocalServerConfig(),
        help_readme_path=Path(tmp_path / "README.txt"),
        hotkeys=HotkeyMap(capture="F8", pin="F9", translate="F10"),
    )
    window = ClientMainWindow(config)
    saved_hotkeys: list[HotkeyMap] = []
    window.hotkeys_save_requested.connect(saved_hotkeys.append)

    try:
        window.restore_default_hotkeys_button.click()

        assert window.current_hotkeys() == HotkeyMap()
        assert saved_hotkeys == [HotkeyMap()]
        assert "F1 框选截图" in window.home_shortcut_label.text()
        assert "F2 固定贴图" in window.home_shortcut_label.text()
        assert "F3 翻译当前截图" in window.home_shortcut_label.text()
    finally:
        window.close()
        app.processEvents()


def test_main_window_shows_recent_translation_history_and_copies_latest_summary(
    tmp_path,
):
    app = QApplication.instance() or QApplication([])
    config = ClientConfig(
        app_name="ScreenTrans",
        app_version="0.2.0-rc1",
        backend_url="http://127.0.0.1:8000",
        target_language="zh-CN",
        settings_path=Path(tmp_path / "settings.json"),
        local_server_config_path=Path(tmp_path / "server.local.ps1"),
        local_server_config=LocalServerConfig(),
        help_readme_path=Path(tmp_path / "README.txt"),
        translation_history=[
            TranslationHistoryEntry(
                created_at="2026-06-08T09:30:00+00:00",
                target_language="zh-CN",
                request_id="request_latest",
                image_width=120,
                image_height=80,
                block_count=2,
                summary="最新译文摘要",
                provider="openai_compatible",
                translation_mode="ocr_text",
                model="local-text-model",
                total_ms=1234,
            ),
            TranslationHistoryEntry(
                created_at="2026-06-08T09:00:00+00:00",
                target_language="ja",
                request_id="request_old",
                image_width=90,
                image_height=40,
                block_count=1,
                summary="旧译文摘要",
            ),
        ],
    )
    window = ClientMainWindow(config)

    try:
        history_text = window.translation_history_view.toPlainText()

        assert "request_latest" in history_text
        assert "120 x 80" in history_text
        assert "最新译文摘要" in history_text
        assert "模式=OCR 快速模式" in history_text
        assert "provider=openai_compatible" in history_text
        assert "模型=local-text-model" in history_text
        assert "耗时=1.2 s" in history_text
        assert "request_old" in history_text

        window.copy_latest_translation_button.click()

        assert window.last_clipboard_text == "最新译文摘要"
        assert "已复制最近译文摘要" in window.event_log.toPlainText()
    finally:
        window.close()
        app.processEvents()


def test_main_window_history_copy_feedback_is_visible(tmp_path):
    app = QApplication.instance() or QApplication([])
    config = ClientConfig(
        app_name="ScreenTrans",
        app_version="0.2.0-rc1",
        backend_url="http://127.0.0.1:8000",
        target_language="zh-CN",
        settings_path=Path(tmp_path / "settings.json"),
        local_server_config_path=Path(tmp_path / "server.local.ps1"),
        local_server_config=LocalServerConfig(),
        help_readme_path=Path(tmp_path / "README.txt"),
        translation_history=[
            TranslationHistoryEntry(
                created_at="2026-06-08T10:30:00+00:00",
                target_language="zh-CN",
                request_id="request_feedback",
                image_width=300,
                image_height=180,
                block_count=4,
                summary="复制反馈译文摘要",
            )
        ],
    )
    window = ClientMainWindow(config)

    try:
        assert "暂无复制操作" in window.history_copy_feedback_label.text()

        window.copy_latest_translation_button.click()

        assert window.last_clipboard_text == "复制反馈译文摘要"
        assert "已复制最近译文摘要" in window.history_copy_feedback_label.text()

        window.history_copy_buttons[0].click()

        assert "request_feedback" in window.history_copy_feedback_label.text()
    finally:
        window.close()
        app.processEvents()


def test_main_window_history_clear_button_emits_signal_and_tracks_empty_state(tmp_path):
    app = QApplication.instance() or QApplication([])
    config = ClientConfig(
        app_name="ScreenTrans",
        app_version="0.2.0-rc1",
        backend_url="http://127.0.0.1:8000",
        target_language="zh-CN",
        settings_path=Path(tmp_path / "settings.json"),
        local_server_config_path=Path(tmp_path / "server.local.ps1"),
        local_server_config=LocalServerConfig(),
        help_readme_path=Path(tmp_path / "README.txt"),
        translation_history=[
            TranslationHistoryEntry(
                created_at="2026-06-08T10:30:00+00:00",
                target_language="zh-CN",
                request_id="request_clear",
                image_width=300,
                image_height=180,
                block_count=4,
                summary="待清理译文摘要",
            )
        ],
    )
    window = ClientMainWindow(config)
    clear_requests: list[bool] = []
    window.clear_translation_history_requested.connect(
        lambda: clear_requests.append(True)
    )

    try:
        assert window.clear_translation_history_button.isEnabled()

        window.clear_translation_history_button.click()

        assert clear_requests == [True]

        window.set_translation_history([])

        assert not window.clear_translation_history_button.isEnabled()
        assert not window.copy_latest_translation_button.isEnabled()
        assert "暂无翻译记录" in window.translation_history_view.toPlainText()
    finally:
        window.close()
        app.processEvents()


def test_main_window_history_cards_can_copy_diagnostic_details(tmp_path):
    app = QApplication.instance() or QApplication([])
    config = ClientConfig(
        app_name="ScreenTrans",
        app_version="0.2.0-rc1",
        backend_url="http://127.0.0.1:8000",
        target_language="zh-CN",
        settings_path=Path(tmp_path / "settings.json"),
        local_server_config_path=Path(tmp_path / "server.local.ps1"),
        local_server_config=LocalServerConfig(),
        help_readme_path=Path(tmp_path / "README.txt"),
        translation_history=[
            TranslationHistoryEntry(
                created_at="2026-06-08T10:30:00+00:00",
                target_language="zh-CN",
                request_id="request_details",
                image_width=300,
                image_height=180,
                block_count=4,
                summary="详情译文摘要",
                provider="openai_compatible",
                translation_mode="ocr_text",
                model="local-text-model",
                total_ms=4321,
            )
        ],
    )
    window = ClientMainWindow(config)

    try:
        assert len(window.history_copy_detail_buttons) == 1

        window.history_copy_detail_buttons[0].click()

        copied = window.last_clipboard_text
        assert "request_details" in copied
        assert "详情译文摘要" in copied
        assert "OCR 快速模式" in copied
        assert "local-text-model" in copied
        assert "4.3 s" in copied
        assert "已复制记录详情" in window.history_copy_feedback_label.text()
    finally:
        window.close()
        app.processEvents()


def test_main_window_history_page_uses_persisted_summary_records(tmp_path):
    app = QApplication.instance() or QApplication([])
    config = ClientConfig(
        app_name="ScreenTrans",
        app_version="0.2.0-rc1",
        backend_url="http://127.0.0.1:8000",
        target_language="zh-CN",
        settings_path=Path(tmp_path / "settings.json"),
        local_server_config_path=Path(tmp_path / "server.local.ps1"),
        local_server_config=LocalServerConfig(),
        help_readme_path=Path(tmp_path / "README.txt"),
        translation_history=[
            TranslationHistoryEntry(
                created_at="2026-06-08T09:30:00+00:00",
                target_language="zh-CN",
                request_id="request_latest",
                image_width=120,
                image_height=80,
                block_count=2,
                summary="最新译文摘要",
            )
        ],
    )
    window = ClientMainWindow(config)

    try:
        assert "request_latest" in window.home_recent_summary_label.text()
        assert "最新译文摘要" in window.home_recent_summary_label.text()
        assert window.home_recent_summary_label.text().count("译文摘要：") == 1

        window.nav_buttons["历史记录"].click()

        assert window.page_stack.currentWidget() is window.history_page
        assert window.history_empty_label.isVisible() is False
        assert len(window.history_result_labels) == 1
        assert len(window.history_copy_buttons) == 1
        summary = window.history_result_labels[0].text()
        assert "request_latest" in summary
        assert "120 x 80" in summary
        assert "2 个文本块" in summary
        assert "最新译文摘要" in summary

        window.history_copy_buttons[0].click()
        app.processEvents()

        assert window.last_clipboard_text == "最新译文摘要"
        assert "已复制译文" in window.event_log.toPlainText()
    finally:
        window.close()
        app.processEvents()


def test_main_window_pinboard_page_displays_state_and_emits_actions(tmp_path):
    app = QApplication.instance() or QApplication([])
    config = ClientConfig(
        app_name="ScreenTrans",
        app_version="0.2.0-rc1",
        backend_url="http://127.0.0.1:8000",
        target_language="zh-CN",
        settings_path=Path(tmp_path / "settings.json"),
        local_server_config_path=Path(tmp_path / "server.local.ps1"),
        local_server_config=LocalServerConfig(),
        help_readme_path=Path(tmp_path / "README.txt"),
    )
    screenshot = CapturedScreenshot(
        region=ScreenRegion(x=0, y=0, width=320, height=180),
        width=320,
        height=180,
        png_bytes=b"png",
    )
    translated = CapturedScreenshot(
        region=ScreenRegion(x=0, y=0, width=320, height=180),
        width=320,
        height=180,
        png_bytes=b"translated",
    )
    window = ClientMainWindow(config)
    actions: list[str] = []
    window.pin_latest_requested.connect(lambda: actions.append("pin"))
    window.translate_latest_requested.connect(lambda: actions.append("translate"))
    window.clear_translation_cache_requested.connect(lambda: actions.append("clear_cache"))
    window.close_all_pins_requested.connect(lambda: actions.append("close_all"))

    try:
        window.update_pinboard_status(
            screenshot=screenshot,
            translated_screenshot=translated,
            request_id="req_123",
            pin_count=3,
            cache_count=2,
        )
        window.nav_buttons["截图贴图"].click()

        assert window.page_stack.currentWidget() is window.pinboard_page
        assert window.pinboard_screenshot_value_label.text() == "320 x 180 px"
        assert window.pinboard_translated_value_label.text() == "已有译图"
        assert window.pinboard_request_id_value_label.text() == "req_123"
        assert window.pinboard_pin_count_value_label.text() == "3"
        assert window.pinboard_cache_value_label.text() == "2"

        window.pinboard_repin_button.click()
        window.pinboard_translate_button.click()
        window.pinboard_clear_cache_button.click()
        window.pinboard_close_all_button.click()

        assert actions == ["pin", "translate", "clear_cache", "close_all"]
    finally:
        window.close()
        app.processEvents()


def test_main_window_pinboard_metrics_make_state_scannable(tmp_path):
    app = QApplication.instance() or QApplication([])
    config = ClientConfig(
        app_name="ScreenTrans",
        app_version="0.2.0-rc1",
        backend_url="http://127.0.0.1:8000",
        target_language="zh-CN",
        settings_path=Path(tmp_path / "settings.json"),
        local_server_config_path=Path(tmp_path / "server.local.ps1"),
        local_server_config=LocalServerConfig(),
        help_readme_path=Path(tmp_path / "README.txt"),
    )
    screenshot = CapturedScreenshot(
        region=ScreenRegion(x=0, y=0, width=640, height=360),
        width=640,
        height=360,
        png_bytes=b"png",
    )
    translated = CapturedScreenshot(
        region=ScreenRegion(x=0, y=0, width=640, height=360),
        width=640,
        height=360,
        png_bytes=b"translated",
    )
    window = ClientMainWindow(config)

    try:
        assert window.pinboard_metrics_card.objectName() == "FeatureCard"
        assert window.pinboard_screenshot_metric_label.text() == "暂无截图"
        assert window.pinboard_translated_metric_label.text() == "暂无译图"
        assert window.pinboard_pin_count_metric_label.text() == "0"

        window.update_pinboard_status(
            screenshot=screenshot,
            translated_screenshot=translated,
            request_id="req_metric",
            pin_count=2,
            cache_count=4,
        )

        assert window.pinboard_screenshot_metric_label.text() == "640 x 360 px"
        assert window.pinboard_translated_metric_label.text() == "已有译图"
        assert window.pinboard_request_metric_label.text() == "req_metric"
        assert window.pinboard_pin_count_metric_label.text() == "2"
        assert window.pinboard_cache_value_label.text() == "4"
    finally:
        window.close()
        app.processEvents()


def test_main_window_visual_hierarchy_uses_polished_card_surfaces(tmp_path):
    app = QApplication.instance() or QApplication([])
    config = ClientConfig(
        app_name="ScreenTrans",
        app_version="0.2.0-rc1",
        backend_url="http://127.0.0.1:8000",
        target_language="zh-CN",
        settings_path=Path(tmp_path / "settings.json"),
        local_server_config_path=Path(tmp_path / "server.local.ps1"),
        local_server_config=LocalServerConfig(),
        help_readme_path=Path(tmp_path / "README.txt"),
    )
    window = ClientMainWindow(config)

    try:
        assert window.home_recent_card.objectName() == "FeatureCard"
        assert window.pinboard_status_group.objectName() == "SectionGroup"
        assert window.api_group.objectName() == "SectionGroup"
        assert window.history_items_layout.spacing() >= 12
        assert window.pinboard_actions_layout.spacing() >= 10
        assert isinstance(window.settings_scroll_area, QScrollArea)
        assert window.settings_scroll_area.widgetResizable() is True
    finally:
        window.close()
        app.processEvents()


def test_main_window_secondary_pages_share_polished_typeless_surfaces(tmp_path):
    app = QApplication.instance() or QApplication([])
    config = ClientConfig(
        app_name="ScreenTrans",
        app_version="0.2.0-rc1",
        backend_url="http://127.0.0.1:8000",
        target_language="zh-CN",
        settings_path=Path(tmp_path / "settings.json"),
        local_server_config_path=Path(tmp_path / "server.local.ps1"),
        local_server_config=LocalServerConfig(),
        help_readme_path=Path(tmp_path / "README.txt"),
    )
    window = ClientMainWindow(config)
    actions: list[str] = []
    window.pin_latest_requested.connect(lambda: actions.append("pin"))

    try:
        assert window.history_surface.objectName() == "PageSurface"
        assert window.history_surface.graphicsEffect() is not None
        assert window.history_empty_card.objectName() == "EmptyStateCard"
        assert "暂无记录" in window.history_empty_title_label.text()
        assert window.history_repin_latest_button.text() == "重新贴图"
        assert window.history_repin_latest_button.property("commandButton") is True
        window.history_repin_latest_button.click()
        assert actions == ["pin"]

        assert window.pinboard_surface.objectName() == "PageSurface"
        assert window.pinboard_surface.graphicsEffect() is not None
        assert window.pinboard_actions_card.objectName() == "PinboardActionCard"
        assert window.pinboard_repin_button.property("commandButton") is True
        assert window.pinboard_translate_button.property("commandButton") is True
        assert window.pinboard_close_all_button.property("commandButton") is True
        assert window.pinboard_clear_cache_button.property("commandButton") is True
        assert len(window.pinboard_metric_blocks) == 4
        assert all(block.objectName() == "MetricBlock" for block in window.pinboard_metric_blocks)

        assert window.settings_surface.objectName() == "PageSurface"
        assert window.settings_surface.graphicsEffect() is not None
        assert window.settings_scroll_area.widgetResizable() is True
        assert window.settings_helper_card.objectName() == "SettingsHelperCard"
        for group in (
            window.translation_group,
            window.hotkey_group,
            window.api_group,
            window.backend_group,
        ):
            assert group.property("settingSection") is True
    finally:
        window.close()
        app.processEvents()


def test_main_window_history_cards_use_refined_actions_and_feedback(tmp_path):
    app = QApplication.instance() or QApplication([])
    config = ClientConfig(
        app_name="ScreenTrans",
        app_version="0.2.0-rc1",
        backend_url="http://127.0.0.1:8000",
        target_language="zh-CN",
        settings_path=Path(tmp_path / "settings.json"),
        local_server_config_path=Path(tmp_path / "server.local.ps1"),
        local_server_config=LocalServerConfig(),
        help_readme_path=Path(tmp_path / "README.txt"),
        translation_history=[
            TranslationHistoryEntry(
                created_at="2026-06-08T09:30:00+00:00",
                target_language="zh-CN",
                request_id="request_latest",
                image_width=120,
                image_height=80,
                block_count=2,
                summary="最新译文摘要",
            )
        ],
    )
    window = ClientMainWindow(config)

    try:
        assert window.history_empty_card.isVisible() is False
        assert len(window.history_row_cards) == 1
        assert window.history_row_cards[0].objectName() == "HistoryCard"
        assert window.history_copy_buttons[0].property("commandButton") is True
        assert window.copy_latest_translation_button.property("commandButton") is True

        window.history_copy_buttons[0].click()

        assert window.last_clipboard_text == "最新译文摘要"
        assert "request_latest" in window.history_copy_feedback_label.text()
    finally:
        window.close()
        app.processEvents()


def test_main_window_settings_page_has_clear_section_intro_and_spacing(tmp_path):
    app = QApplication.instance() or QApplication([])
    config = ClientConfig(
        app_name="ScreenTrans",
        app_version="0.2.0-rc1",
        backend_url="http://127.0.0.1:8000",
        target_language="zh-CN",
        settings_path=Path(tmp_path / "settings.json"),
        local_server_config_path=Path(tmp_path / "server.local.ps1"),
        local_server_config=LocalServerConfig(),
        help_readme_path=Path(tmp_path / "README.txt"),
    )
    window = ClientMainWindow(config)

    try:
        assert window.settings_title_label.text() == "设置"
        assert "语言、热键、API 和后端状态" in window.settings_description_label.text()
        assert window.settings_content_layout.spacing() >= 16
        assert window.translation_group.objectName() == "SectionGroup"
        assert window.hotkey_group.objectName() == "SectionGroup"
        assert window.backend_group.objectName() == "SectionGroup"
        assert window.settings_scroll_area.widgetResizable() is True
    finally:
        window.close()
        app.processEvents()


def test_main_window_uses_chinese_interface_text(tmp_path):
    app = QApplication.instance() or QApplication([])
    config = ClientConfig(
        app_name="ScreenTrans",
        app_version="0.2.0-rc1",
        backend_url="http://127.0.0.1:8000",
        target_language="zh-CN",
        settings_path=Path(tmp_path / "settings.json"),
        local_server_config_path=Path(tmp_path / "server.local.ps1"),
        local_server_config=LocalServerConfig(),
        help_readme_path=Path(tmp_path / "README.txt"),
    )
    window = ClientMainWindow(config)

    try:
        group_titles = {group.title() for group in window.findChildren(QGroupBox)}
        button_texts = {button.text() for button in window.findChildren(QPushButton)}
        checkbox_texts = {
            checkbox.text() for checkbox in window.findChildren(QCheckBox)
        }

        assert window.status_label.text() == "就绪。"
        assert window.windowTitle() == "ScreenTrans"
        assert "API 配置" in group_titles
        assert "热键设置" in group_titles
        assert "最近翻译记录" in group_titles
        assert "首次使用提示" in group_titles
        assert "关于 ScreenTrans" in group_titles
        assert {
            "保存热键",
            "恢复默认热键",
            "复制最近译文",
            "保存 API 配置",
            "测试后端",
            "复制配置路径",
            "复制版本信息",
            "打开软件目录",
            "复制日志",
            "打开使用说明",
            "隐藏",
        }.issubset(button_texts)
        assert "显示 API Key" in checkbox_texts
        assert "Base URL" in window.first_use_help_label.text()
        assert "API Key" in window.first_use_help_label.text()
        assert "视觉模型" in window.first_use_help_label.text()
        assert "文本翻译模型" in window.first_use_help_label.text()
        assert "文本超时秒数" in window.first_use_help_label.text()

        window.set_backend_connected(
            provider="openai_compatible",
            real_api=True,
            base_url="http://127.0.0.1:8317/v1",
            model="test-vision-model",
            text_model="test-text-model",
            text_timeout_seconds=18.5,
            text_retry_enabled=True,
            provider_configured=True,
        )
        window.set_last_request_id("openai_compatible_123")

        assert window.connection_label.text() == "已连接"
        assert window.provider_label.text() == "openai_compatible"
        assert window.real_api_label.text() == "是"
        assert window.active_base_url_label.text() == "http://127.0.0.1:8317/v1"
        assert window.active_model_label.text() == "test-vision-model"
        assert window.active_text_model_label.text() == "test-text-model"
        assert window.active_text_timeout_label.text() == "18.5 秒"
        assert window.active_text_retry_label.text() == "开启"
        assert window.provider_configured_label.text() == "完整"
        assert window.request_id_label.text() == "openai_compatible_123"
        assert "已连接真实 API" in window.setup_status_label.text()

        duplicated_prefixes = [
            "后端地址：",
            "连接状态：",
            "服务类型：",
            "真实 API：",
            "当前 Base URL：",
            "当前模型：",
            "当前视觉模型：",
            "当前文本模型：",
            "文本超时：",
            "文本重试：",
            "服务配置：",
            "请求 ID：",
        ]
        value_labels = [
            window.backend_label,
            window.connection_label,
            window.provider_label,
            window.real_api_label,
            window.active_base_url_label,
            window.active_model_label,
            window.active_text_model_label,
            window.active_text_timeout_label,
            window.active_text_retry_label,
            window.provider_configured_label,
            window.request_id_label,
        ]
        assert not any(
            label.text().startswith(prefix)
            for label in value_labels
            for prefix in duplicated_prefixes
        )

        tray = create_tray_icon(app, window)
        if tray is not None:
            action_texts = {
                action.text()
                for action in tray.contextMenu().actions()
                if isinstance(action, QAction)
            }
            assert {"显示", "退出"}.issubset(action_texts)
            assert tray.toolTip() == "ScreenTrans"
    finally:
        window.close()
        app.processEvents()


def test_screentrans_icon_asset_is_available():
    app = QApplication.instance() or QApplication([])

    icon = load_screentrans_icon()

    assert not icon.isNull()


def test_main_window_shows_first_use_guidance_for_mock_provider(tmp_path):
    app = QApplication.instance() or QApplication([])
    config = ClientConfig(
        app_name="ScreenTrans",
        app_version="0.2.0-rc1",
        backend_url="http://127.0.0.1:8000",
        target_language="zh-CN",
        settings_path=Path(tmp_path / "settings.json"),
        local_server_config_path=Path(tmp_path / "scripts" / "server.local.ps1"),
        local_server_config=LocalServerConfig(),
        help_readme_path=Path(tmp_path / "README.txt"),
    )
    window = ClientMainWindow(config)

    try:
        window.set_backend_health(
            BackendHealth(
                status="ok",
                app="ScreenTrans API",
                version="0.2.0-rc1",
                provider="mock",
                real_api=False,
                provider_configured=True,
            )
        )

        assert "正在使用模拟翻译" in window.setup_status_label.text()
        assert "配置 API" in window.setup_status_label.text()
        assert "保存 API 配置" in window.setup_status_label.text()
        assert "重启后端" not in window.setup_status_label.text()
    finally:
        window.close()
        app.processEvents()


def test_main_window_shows_first_use_guidance_for_incomplete_real_api(tmp_path):
    app = QApplication.instance() or QApplication([])
    config = ClientConfig(
        app_name="ScreenTrans",
        app_version="0.2.0-rc1",
        backend_url="http://127.0.0.1:8000",
        target_language="zh-CN",
        settings_path=Path(tmp_path / "settings.json"),
        local_server_config_path=Path(tmp_path / "scripts" / "server.local.ps1"),
        local_server_config=LocalServerConfig(),
        help_readme_path=Path(tmp_path / "README.txt"),
    )
    window = ClientMainWindow(config)

    try:
        window.set_backend_health(
            BackendHealth(
                status="ok",
                app="ScreenTrans API",
                version="0.2.0-rc1",
                provider="openai_compatible",
                real_api=True,
                provider_configured=False,
            )
        )

        assert "真实 API 配置不完整" in window.setup_status_label.text()
        assert "Base URL" in window.setup_status_label.text()
        assert "API Key" in window.setup_status_label.text()
        assert "视觉模型" in window.setup_status_label.text()
        assert "自动重新加载配置" in window.setup_status_label.text()
        assert "重启后端" not in window.setup_status_label.text()
    finally:
        window.close()
        app.processEvents()


def test_main_window_can_copy_config_path_and_request_readme(tmp_path):
    app = QApplication.instance() or QApplication([])
    readme_path = Path(tmp_path / "README.txt")
    config_path = Path(tmp_path / "scripts" / "server.local.ps1")
    config = ClientConfig(
        app_name="ScreenTrans",
        app_version="0.2.0-rc1",
        backend_url="http://127.0.0.1:8000",
        target_language="zh-CN",
        settings_path=Path(tmp_path / "settings.json"),
        local_server_config_path=config_path,
        local_server_config=LocalServerConfig(),
        help_readme_path=readme_path,
    )
    window = ClientMainWindow(config)
    opened_readmes: list[Path] = []
    window.readme_open_requested.connect(opened_readmes.append)

    try:
        window.copy_config_path_button.click()
        window.open_readme_button.click()

        assert window.last_clipboard_text == str(config_path)
        assert opened_readmes == [readme_path]
        assert "配置路径已复制" in window.event_log.toPlainText()
    finally:
        window.close()
        app.processEvents()


def test_main_window_can_copy_about_info_and_request_app_folder(tmp_path):
    app = QApplication.instance() or QApplication([])
    app_folder_path = Path(tmp_path / "portable")
    config_path = app_folder_path / "scripts" / "server.local.ps1"
    config = ClientConfig(
        app_name="ScreenTrans",
        app_version="0.2.0-rc1",
        backend_url="http://127.0.0.1:8000",
        target_language="zh-CN",
        settings_path=Path(tmp_path / "settings.json"),
        local_server_config_path=config_path,
        local_server_config=LocalServerConfig(
            provider="openai_compatible",
            base_url="http://127.0.0.1:8317/v1",
            api_key="secret-api-key",
            model="vision-model",
            text_model="text-model",
        ),
        help_readme_path=Path(tmp_path / "README.txt"),
        app_folder_path=app_folder_path,
    )
    window = ClientMainWindow(config)
    opened_folders: list[Path] = []
    window.app_folder_open_requested.connect(opened_folders.append)

    try:
        assert window.about_group.title() == "关于 ScreenTrans"
        assert "ScreenTrans 0.2.0-rc1" in window.about_summary_label.text()
        assert str(app_folder_path) in window.about_summary_label.text()

        window.copy_about_button.click()
        window.open_app_folder_button.click()

        copied = window.last_clipboard_text
        assert "ScreenTrans 版本信息" in copied
        assert "版本：0.2.0-rc1" in copied
        assert "Base URL：http://127.0.0.1:8317/v1" in copied
        assert "视觉模型：vision-model" in copied
        assert "文本模型：text-model" in copied
        assert "secret-api-key" not in copied
        assert opened_folders == [app_folder_path]
        assert "已复制版本信息" in window.event_log.toPlainText()
    finally:
        window.close()
        app.processEvents()


def test_main_window_can_copy_safe_support_diagnostics(tmp_path):
    app = QApplication.instance() or QApplication([])
    readme_path = Path(tmp_path / "README.txt")
    config_path = Path(tmp_path / "scripts" / "server.local.ps1")
    config = ClientConfig(
        app_name="ScreenTrans",
        app_version="0.2.0-rc1",
        backend_url="http://127.0.0.1:8000",
        target_language="zh-CN",
        settings_path=Path(tmp_path / "settings.json"),
        local_server_config_path=config_path,
        local_server_config=LocalServerConfig(
            provider="openai_compatible",
            base_url="http://127.0.0.1:8317/v1",
            api_key="secret-api-key",
            model="vision-model",
            text_model="text-model",
        ),
        help_readme_path=readme_path,
        translation_history=[
            TranslationHistoryEntry(
                created_at="2026-06-08T09:30:00+00:00",
                target_language="zh-CN",
                request_id="request_latest",
                image_width=120,
                image_height=80,
                block_count=2,
                summary="最近译文摘要",
                provider="openai_compatible",
                translation_mode="ocr_text",
                model="text-model",
                total_ms=1234,
            )
        ],
    )
    window = ClientMainWindow(config)

    try:
        window.set_backend_connected(
            provider="openai_compatible",
            real_api=True,
            base_url="http://127.0.0.1:8317/v1",
            model="vision-model",
            text_model="text-model",
            text_timeout_seconds=30.0,
            text_retry_enabled=False,
            provider_configured=True,
        )
        window.set_last_request_id("request_latest")
        window.record_system_message("诊断测试日志")
        window.record_system_message("误粘贴的 Key：secret-api-key")

        window.copy_diagnostics_button.click()

        copied = window.last_clipboard_text
        assert "ScreenTrans 诊断信息" in copied
        assert "版本：0.2.0-rc1" in copied
        assert "后端地址：http://127.0.0.1:8000" in copied
        assert "服务类型：openai_compatible" in copied
        assert "Base URL：http://127.0.0.1:8317/v1" in copied
        assert "视觉模型：vision-model" in copied
        assert "文本模型：text-model" in copied
        assert "API Key：已隐藏" in copied
        assert "最近请求：request_latest" in copied
        assert "最近译文摘要" in copied
        assert "诊断测试日志" in copied
        assert "secret-api-key" not in copied
        assert "误粘贴的 Key：[已隐藏]" in copied
        assert "已复制诊断信息" in window.event_log.toPlainText()
    finally:
        window.close()
        app.processEvents()
