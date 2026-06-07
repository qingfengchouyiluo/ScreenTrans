from __future__ import annotations

from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

from PySide6.QtGui import QAction
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QGroupBox,
    QLineEdit,
    QPushButton,
    QScrollArea,
)

from client.app.config import ClientConfig
from client.app.screenshot.capture import CapturedScreenshot, ScreenRegion
from client.app.translation.client import BackendHealth
from client.app.ui.tray import ClientMainWindow, create_tray_icon, load_screentrans_icon
from shared.local_server_config import LocalServerConfig


def test_main_window_exposes_language_and_backend_status_controls(tmp_path):
    app = QApplication.instance() or QApplication([])
    config = ClientConfig(
        app_name="ScreenTrans",
        app_version="0.1.0",
        backend_url="http://127.0.0.1:8000",
        target_language="ja",
        settings_path=Path(tmp_path / "settings.json"),
        local_server_config_path=Path(tmp_path / "server.local.ps1"),
        local_server_config=LocalServerConfig(
            provider="openai_compatible",
            base_url="http://127.0.0.1:8317/v1",
            api_key="test-key",
            model="test-vision-model",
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

        window.set_backend_connected("openai_compatible")
        window.set_last_request_id("openai_compatible_123")

        assert "已连接" in window.connection_label.text()
        assert "openai_compatible" in window.provider_label.text()
        assert "openai_compatible_123" in window.request_id_label.text()
        assert window.api_provider_combo.currentData() == "openai_compatible"
        assert window.api_base_url_edit.text() == "http://127.0.0.1:8317/v1"
        assert window.api_model_edit.text() == "test-vision-model"
        assert window.api_key_edit.echoMode() == QLineEdit.EchoMode.Password
        assert window.setup_status_label.text() == "正在检查后端和 API 配置..."
    finally:
        window.close()
        app.processEvents()


def test_main_window_has_sidebar_navigation_and_home_skeleton(tmp_path):
    app = QApplication.instance() or QApplication([])
    config = ClientConfig(
        app_name="ScreenTrans",
        app_version="0.1.0",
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

        window.nav_buttons["首页"].click()
        assert window.page_stack.currentWidget() is window.home_page
    finally:
        window.close()
        app.processEvents()


def test_main_window_home_status_cards_update_from_backend_health(tmp_path):
    app = QApplication.instance() or QApplication([])
    config = ClientConfig(
        app_name="ScreenTrans",
        app_version="0.1.0",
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
            provider_configured=True,
        )
        window.set_last_request_id("openai_compatible_123")

        assert "한국어" in window.home_language_value_label.text()
        assert window.home_page.isAncestorOf(window.home_connection_value_label)
        assert window.home_page.isAncestorOf(window.home_provider_value_label)
        assert window.home_page.isAncestorOf(window.home_real_api_value_label)
        assert window.home_page.isAncestorOf(window.home_request_id_value_label)
        assert window.home_connection_value_label.text() == "已连接"
        assert window.home_provider_value_label.text() == "openai_compatible"
        assert window.home_real_api_value_label.text() == "是"
        assert window.home_request_id_value_label.text() == "openai_compatible_123"
        assert window.connection_label.text() == "已连接"
        assert window.provider_label.text() == "openai_compatible"
        assert window.real_api_label.text() == "是"
        assert window.request_id_label.text() == "openai_compatible_123"
    finally:
        window.close()
        app.processEvents()


def test_main_window_home_recent_translation_summary_updates_from_history(tmp_path):
    app = QApplication.instance() or QApplication([])
    config = ClientConfig(
        app_name="ScreenTrans",
        app_version="0.1.0",
        backend_url="http://127.0.0.1:8000",
        target_language="zh-CN",
        settings_path=Path(tmp_path / "settings.json"),
        local_server_config_path=Path(tmp_path / "server.local.ps1"),
        local_server_config=LocalServerConfig(),
        help_readme_path=Path(tmp_path / "README.txt"),
    )
    original = CapturedScreenshot(
        region=ScreenRegion(x=0, y=0, width=260, height=140),
        width=260,
        height=140,
        png_bytes=b"original",
    )
    translated = CapturedScreenshot(
        region=ScreenRegion(x=0, y=0, width=260, height=140),
        width=260,
        height=140,
        png_bytes=b"translated",
    )
    entry = SimpleNamespace(
        timestamp=datetime(2026, 6, 8, 9, 15),
        target_language="zh-CN",
        provider="openai_compatible",
        request_id="req_home_123",
        screenshot_width=260,
        screenshot_height=140,
        block_count=3,
        translated_text="首页摘要译文",
        original_screenshot=original,
        translated_screenshot=translated,
    )
    window = ClientMainWindow(config)

    try:
        assert "还没有翻译结果" in window.home_recent_summary_label.text()
        assert window.home_recent_card.objectName() == "FeatureCard"
        assert window.home_recent_card.minimumHeight() >= 118

        window.set_translation_history([entry])

        summary = window.home_recent_summary_label.text()
        assert "req_home_123" in summary
        assert "openai_compatible" in summary
        assert "260 x 140" in summary
        assert "3 个文本块" in summary

        window.home_recent_open_history_button.click()
        assert window.page_stack.currentWidget() is window.history_page
    finally:
        window.close()
        app.processEvents()


def test_main_window_keeps_settings_status_labels_after_home_cards(tmp_path):
    app = QApplication.instance() or QApplication([])
    config = ClientConfig(
        app_name="ScreenTrans",
        app_version="0.1.0",
        backend_url="http://127.0.0.1:8000",
        target_language="zh-CN",
        settings_path=Path(tmp_path / "settings.json"),
        local_server_config_path=Path(tmp_path / "server.local.ps1"),
        local_server_config=LocalServerConfig(),
        help_readme_path=Path(tmp_path / "README.txt"),
    )
    window = ClientMainWindow(config)

    try:
        window.nav_buttons["设置"].click()

        assert window.settings_page.isAncestorOf(window.connection_label)
        assert window.settings_page.isAncestorOf(window.provider_label)
        assert window.settings_page.isAncestorOf(window.real_api_label)
        assert window.settings_page.isAncestorOf(window.request_id_label)
    finally:
        window.close()
        app.processEvents()


def test_main_window_history_page_displays_recent_result_and_actions(tmp_path):
    app = QApplication.instance() or QApplication([])
    config = ClientConfig(
        app_name="ScreenTrans",
        app_version="0.1.0",
        backend_url="http://127.0.0.1:8000",
        target_language="zh-CN",
        settings_path=Path(tmp_path / "settings.json"),
        local_server_config_path=Path(tmp_path / "server.local.ps1"),
        local_server_config=LocalServerConfig(),
        help_readme_path=Path(tmp_path / "README.txt"),
    )
    original = CapturedScreenshot(
        region=ScreenRegion(x=0, y=0, width=240, height=120),
        width=240,
        height=120,
        png_bytes=b"original",
    )
    translated = CapturedScreenshot(
        region=ScreenRegion(x=0, y=0, width=240, height=120),
        width=240,
        height=120,
        png_bytes=b"translated",
    )
    entry = SimpleNamespace(
        timestamp=datetime(2026, 6, 7, 21, 30),
        target_language="zh-CN",
        provider="openai_compatible",
        request_id="req_123",
        screenshot_width=240,
        screenshot_height=120,
        block_count=2,
        translated_text="第一行译文\n第二行译文",
        original_screenshot=original,
        translated_screenshot=translated,
    )
    window = ClientMainWindow(config)
    repinned: list[object] = []
    window.repin_translation_requested.connect(repinned.append)

    try:
        window.set_translation_history([entry])
        window.nav_buttons["历史记录"].click()

        assert window.page_stack.currentWidget() is window.history_page
        assert window.history_empty_label.isVisible() is False
        assert len(window.history_result_labels) == 1
        summary = window.history_result_labels[0].text()
        assert "req_123" in summary
        assert "openai_compatible" in summary
        assert "240 x 120" in summary
        assert "2 个文本块" in summary

        window.history_copy_buttons[0].click()
        assert QApplication.clipboard().text() == "第一行译文\n第二行译文"

        window.history_repin_buttons[0].click()
        assert repinned == [entry]
    finally:
        window.close()
        app.processEvents()


def test_main_window_pinboard_page_displays_state_and_emits_actions(tmp_path):
    app = QApplication.instance() or QApplication([])
    config = ClientConfig(
        app_name="ScreenTrans",
        app_version="0.1.0",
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
    window.close_all_pins_requested.connect(lambda: actions.append("close_all"))

    try:
        window.update_pinboard_status(
            screenshot=screenshot,
            translated_screenshot=translated,
            request_id="req_123",
            pin_count=3,
        )
        window.nav_buttons["截图贴图"].click()

        assert window.page_stack.currentWidget() is window.pinboard_page
        assert window.pinboard_screenshot_value_label.text() == "320 x 180 px"
        assert window.pinboard_translated_value_label.text() == "已有译图"
        assert window.pinboard_request_id_value_label.text() == "req_123"
        assert window.pinboard_pin_count_value_label.text() == "3"

        window.pinboard_repin_button.click()
        window.pinboard_translate_button.click()
        window.pinboard_close_all_button.click()

        assert actions == ["pin", "translate", "close_all"]
    finally:
        window.close()
        app.processEvents()


def test_main_window_visual_hierarchy_uses_polished_card_surfaces(tmp_path):
    app = QApplication.instance() or QApplication([])
    config = ClientConfig(
        app_name="ScreenTrans",
        app_version="0.1.0",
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
    finally:
        window.close()
        app.processEvents()


def test_main_window_emits_api_config_save_and_backend_test_signals(tmp_path):
    app = QApplication.instance() or QApplication([])
    config = ClientConfig(
        app_name="ScreenTrans",
        app_version="0.1.0",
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
    window.api_config_save_requested.connect(saved_configs.append)
    window.backend_test_requested.connect(lambda: backend_tests.append(True))

    try:
        provider_index = window.api_provider_combo.findData("openai_compatible")
        window.api_provider_combo.setCurrentIndex(provider_index)
        window.api_base_url_edit.setText("http://127.0.0.1:8317/v1")
        window.api_key_edit.setText("test-key")
        window.api_model_edit.setText("test-vision-model")

        window.show_api_key_checkbox.setChecked(True)
        assert window.api_key_edit.echoMode() == QLineEdit.EchoMode.Normal

        window.save_api_config_button.click()
        window.test_backend_button.click()

        assert saved_configs == [
            LocalServerConfig(
                provider="openai_compatible",
                base_url="http://127.0.0.1:8317/v1",
                api_key="test-key",
                model="test-vision-model",
            )
        ]
        assert backend_tests == [True]
    finally:
        window.close()
        app.processEvents()


def test_main_window_api_settings_layout_has_breathing_room(tmp_path):
    app = QApplication.instance() or QApplication([])
    config = ClientConfig(
        app_name="ScreenTrans",
        app_version="0.1.0",
        backend_url="http://127.0.0.1:8000",
        target_language="zh-CN",
        settings_path=Path(tmp_path / "settings.json"),
        local_server_config_path=Path(tmp_path / "server.local.ps1"),
        local_server_config=LocalServerConfig(),
        help_readme_path=Path(tmp_path / "README.txt"),
    )
    window = ClientMainWindow(config)

    try:
        left, top, right, bottom = window.api_layout.getContentsMargins()

        assert window.api_layout.verticalSpacing() >= 10
        assert window.api_layout.horizontalSpacing() >= 16
        assert (left, top, right, bottom) == (18, 16, 18, 16)
        assert window.api_provider_combo.minimumHeight() >= 30
        assert window.api_base_url_edit.minimumHeight() >= 30
        assert window.api_key_edit.minimumHeight() >= 30
        assert window.api_model_edit.minimumHeight() >= 30
        assert window.save_api_config_button.minimumHeight() >= 32
        assert window.test_backend_button.minimumHeight() >= 32
        assert window.api_group.minimumHeight() >= 250
        assert isinstance(window.settings_scroll_area, QScrollArea)
        assert window.settings_scroll_area.widgetResizable() is True
    finally:
        window.close()
        app.processEvents()


def test_main_window_uses_chinese_interface_text(tmp_path):
    app = QApplication.instance() or QApplication([])
    config = ClientConfig(
        app_name="ScreenTrans",
        app_version="0.1.0",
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
        assert "首次使用提示" in group_titles
        assert {
            "保存 API 配置",
            "测试后端",
            "复制配置路径",
            "打开使用说明",
            "隐藏",
        }.issubset(button_texts)
        assert "显示 API Key" in checkbox_texts
        assert "Base URL" in window.first_use_help_label.text()
        assert "API Key" in window.first_use_help_label.text()
        assert "模型名称" in window.first_use_help_label.text()

        window.set_backend_connected(
            provider="openai_compatible",
            real_api=True,
            base_url="http://127.0.0.1:8317/v1",
            model="test-vision-model",
            provider_configured=True,
        )
        window.set_last_request_id("openai_compatible_123")

        assert window.connection_label.text() == "已连接"
        assert window.provider_label.text() == "openai_compatible"
        assert window.real_api_label.text() == "是"
        assert window.active_base_url_label.text() == "http://127.0.0.1:8317/v1"
        assert window.active_model_label.text() == "test-vision-model"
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
        app_version="0.1.0",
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
                version="0.1.0",
                provider="mock",
                real_api=False,
                provider_configured=True,
            )
        )

        assert "正在使用模拟翻译" in window.setup_status_label.text()
        assert "配置 API" in window.setup_status_label.text()
    finally:
        window.close()
        app.processEvents()


def test_main_window_shows_first_use_guidance_for_incomplete_real_api(tmp_path):
    app = QApplication.instance() or QApplication([])
    config = ClientConfig(
        app_name="ScreenTrans",
        app_version="0.1.0",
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
                version="0.1.0",
                provider="openai_compatible",
                real_api=True,
                provider_configured=False,
            )
        )

        assert "真实 API 配置不完整" in window.setup_status_label.text()
        assert "Base URL" in window.setup_status_label.text()
        assert "API Key" in window.setup_status_label.text()
        assert "模型名称" in window.setup_status_label.text()
    finally:
        window.close()
        app.processEvents()


def test_main_window_can_copy_config_path_and_request_readme(tmp_path):
    app = QApplication.instance() or QApplication([])
    readme_path = Path(tmp_path / "README.txt")
    config_path = Path(tmp_path / "scripts" / "server.local.ps1")
    config = ClientConfig(
        app_name="ScreenTrans",
        app_version="0.1.0",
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

        assert QApplication.clipboard().text() == str(config_path)
        assert opened_readmes == [readme_path]
        assert "配置路径已复制" in window.event_log.toPlainText()
    finally:
        window.close()
        app.processEvents()
