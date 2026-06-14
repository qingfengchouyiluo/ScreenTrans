from __future__ import annotations

from datetime import datetime
from pathlib import Path
import sys

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QAction, QColor, QDoubleValidator, QIcon, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QFormLayout,
    QGraphicsDropShadowEffect,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMenu,
    QPushButton,
    QScrollArea,
    QTextEdit,
    QStyle,
    QStackedWidget,
    QSystemTrayIcon,
    QVBoxLayout,
    QWidget,
)

from client.app.config import (
    ClientConfig,
    TARGET_LANGUAGE_OPTIONS,
    TRANSLATION_MODE_OPTIONS,
    TRANSLATION_SPEED_OPTIONS,
)
from client.app.hotkeys import (
    HotkeyAction,
    HotkeyMap,
    SUPPORTED_FUNCTION_HOTKEYS,
    describe_hotkey_action,
)
from client.app.translation.client import BackendHealth
from client.app.translation.history import TranslationHistoryEntry
from shared.local_server_config import LocalServerConfig


def _asset_candidates(relative_path: str) -> list[Path]:
    bundled_root = getattr(sys, "_MEIPASS", None)
    candidates: list[Path] = []
    if bundled_root:
        candidates.append(Path(bundled_root) / "client" / "app" / "assets" / relative_path)
        candidates.append(Path(bundled_root) / "assets" / relative_path)

    candidates.append(Path(__file__).resolve().parents[1] / "assets" / relative_path)
    return candidates


def load_screentrans_icon() -> QIcon:
    for relative_path in (
        "icons/screentrans.ico",
        "icons/screentrans-256.png",
        "icons/screentrans-app-icon.svg",
    ):
        for candidate in _asset_candidates(relative_path):
            if not candidate.exists():
                continue

            icon = QIcon(str(candidate))
            if not icon.isNull():
                return icon

    return QIcon()


class NoWheelComboBox(QComboBox):
    def wheelEvent(self, event) -> None:
        event.ignore()


class ClientMainWindow(QMainWindow):
    target_language_changed = Signal(str)
    translation_mode_changed = Signal(str)
    translation_speed_changed = Signal(str)
    api_config_save_requested = Signal(object)
    hotkeys_save_requested = Signal(object)
    backend_test_requested = Signal()
    provider_check_requested = Signal()
    readme_open_requested = Signal(object)
    app_folder_open_requested = Signal(object)
    capture_requested = Signal()
    pin_latest_requested = Signal()
    translate_latest_requested = Signal()
    cancel_translation_requested = Signal()
    close_all_pins_requested = Signal()
    clear_translation_cache_requested = Signal()
    clear_translation_history_requested = Signal()

    def __init__(self, config: ClientConfig) -> None:
        super().__init__()
        self.config = config
        self._translation_active = False
        self.last_clipboard_text = ""
        self.setWindowTitle("ScreenTrans")
        self.setMinimumSize(1080, 700)

        self.status_label = QLabel("就绪。")
        self.status_label.setObjectName("StatusMessage")
        self.status_label.setWordWrap(True)
        self.setup_status_label = QLabel("正在检查后端和 API 配置...")
        self.setup_status_label.setWordWrap(True)
        self.setup_status_label.setAlignment(Qt.AlignmentFlag.AlignLeft)

        self.target_language_combo = NoWheelComboBox()
        for code, label in TARGET_LANGUAGE_OPTIONS.items():
            self.target_language_combo.addItem(f"{label} ({code})", code)

        selected_index = self.target_language_combo.findData(config.target_language)
        if selected_index >= 0:
            self.target_language_combo.setCurrentIndex(selected_index)
        self.target_language_combo.currentIndexChanged.connect(
            self._target_language_index_changed
        )

        self.translation_mode_combo = NoWheelComboBox()
        for mode, label in TRANSLATION_MODE_OPTIONS.items():
            self.translation_mode_combo.addItem(f"{label} ({mode})", mode)
        mode_index = self.translation_mode_combo.findData(config.translation_mode)
        if mode_index >= 0:
            self.translation_mode_combo.setCurrentIndex(mode_index)
        self.translation_mode_combo.currentIndexChanged.connect(
            self._translation_mode_index_changed
        )

        self.translation_speed_combo = NoWheelComboBox()
        for speed, label in TRANSLATION_SPEED_OPTIONS.items():
            self.translation_speed_combo.addItem(f"{label} ({speed})", speed)
        speed_index = self.translation_speed_combo.findData(config.translation_speed)
        if speed_index >= 0:
            self.translation_speed_combo.setCurrentIndex(speed_index)
        self.translation_speed_combo.currentIndexChanged.connect(
            self._translation_speed_index_changed
        )

        self.backend_label = QLabel(config.backend_url)
        self.connection_label = QLabel("检查中...")
        self.provider_label = QLabel("检查中...")
        self.real_api_label = QLabel("检查中...")
        self.active_base_url_label = QLabel("检查中...")
        self.active_model_label = QLabel("检查中...")
        self.active_text_model_label = QLabel("检查中...")
        self.active_text_timeout_label = QLabel("检查中...")
        self.active_text_retry_label = QLabel("检查中...")
        self.provider_configured_label = QLabel("检查中...")
        self.request_id_label = QLabel("无")
        self.home_language_value_label = QLabel(self._current_target_language_label())
        self.home_connection_value_label = QLabel("检查中...")
        self.home_provider_value_label = QLabel("检查中...")
        self.home_real_api_value_label = QLabel("检查中...")
        self.home_request_id_value_label = QLabel("无")

        settings_layout = QFormLayout()
        settings_layout.addRow("目标语言", self.target_language_combo)
        settings_layout.addRow("翻译模式", self.translation_mode_combo)
        settings_layout.addRow("速度策略", self.translation_speed_combo)
        self.translation_group = QGroupBox("翻译设置")
        self.translation_group.setObjectName("SectionGroup")
        self.translation_group.setLayout(settings_layout)

        self.capture_hotkey_combo = self._create_hotkey_combo(config.hotkeys.capture)
        self.pin_hotkey_combo = self._create_hotkey_combo(config.hotkeys.pin)
        self.translate_hotkey_combo = self._create_hotkey_combo(
            config.hotkeys.translate
        )
        self.save_hotkeys_button = QPushButton("保存热键")
        self.save_hotkeys_button.clicked.connect(self._save_hotkeys_clicked)
        self.restore_default_hotkeys_button = QPushButton("恢复默认热键")
        self.restore_default_hotkeys_button.clicked.connect(
            self._restore_default_hotkeys_clicked
        )

        hotkey_buttons_layout = QHBoxLayout()
        hotkey_buttons_layout.setSpacing(8)
        hotkey_buttons_layout.addWidget(self.save_hotkeys_button)
        hotkey_buttons_layout.addWidget(self.restore_default_hotkeys_button)

        hotkey_layout = QFormLayout()
        hotkey_layout.addRow("截图", self.capture_hotkey_combo)
        hotkey_layout.addRow("贴图", self.pin_hotkey_combo)
        hotkey_layout.addRow("翻译", self.translate_hotkey_combo)
        hotkey_layout.addRow("", hotkey_buttons_layout)
        self.hotkey_group = QGroupBox("热键设置")
        self.hotkey_group.setObjectName("SectionGroup")
        self.hotkey_group.setLayout(hotkey_layout)

        self.api_provider_combo = NoWheelComboBox()
        for provider, label in [
            ("mock", "模拟"),
            ("openai_compatible", "OpenAI 兼容"),
            ("cpamc", "CPAMC"),
        ]:
            self.api_provider_combo.addItem(f"{label} ({provider})", provider)
        provider_index = self.api_provider_combo.findData(
            config.local_server_config.provider
        )
        if provider_index >= 0:
            self.api_provider_combo.setCurrentIndex(provider_index)

        self.api_base_url_edit = QLineEdit(config.local_server_config.base_url)
        self.api_base_url_edit.setPlaceholderText("例如：http://127.0.0.1:8317/v1")
        self.api_key_edit = QLineEdit(config.local_server_config.api_key)
        self.api_key_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.api_key_edit.setPlaceholderText("API Key")
        self.api_model_edit = QLineEdit(config.local_server_config.model)
        self.api_model_edit.setPlaceholderText("视觉模型名称")
        self.api_text_model_edit = QLineEdit(config.local_server_config.text_model)
        self.api_text_model_edit.setPlaceholderText("文本翻译模型名称，可留空")
        self.api_text_timeout_edit = QLineEdit(
            self._format_seconds(config.local_server_config.text_timeout_seconds)
        )
        self.api_text_timeout_edit.setPlaceholderText("30")
        self.api_text_timeout_edit.setValidator(QDoubleValidator(1.0, 300.0, 1, self))
        self.api_text_retry_checkbox = QCheckBox("文本翻译返回格式错误时重试一次")
        self.api_text_retry_checkbox.setChecked(
            config.local_server_config.text_retry_enabled
        )
        for field in (
            self.api_provider_combo,
            self.api_base_url_edit,
            self.api_key_edit,
            self.api_model_edit,
            self.api_text_model_edit,
            self.api_text_timeout_edit,
        ):
            field.setMinimumHeight(30)

        self.show_api_key_checkbox = QCheckBox("显示 API Key")
        self.show_api_key_checkbox.toggled.connect(self._show_api_key_toggled)
        self.save_api_config_button = QPushButton("保存 API 配置")
        self.save_api_config_button.setMinimumHeight(32)
        self.save_api_config_button.clicked.connect(self._save_api_config_clicked)
        self.api_config_feedback_label = QLabel("API 配置尚未保存。")
        self.api_config_feedback_label.setObjectName("CopyFeedback")
        self.api_config_feedback_label.setWordWrap(True)
        self.test_backend_button = QPushButton("测试后端")
        self.test_backend_button.setMinimumHeight(32)
        self.test_backend_button.clicked.connect(self.backend_test_requested.emit)
        self.test_provider_button = QPushButton("测试 API")
        self.test_provider_button.setMinimumHeight(32)
        self.test_provider_button.clicked.connect(self.provider_check_requested.emit)
        self.copy_config_path_button = QPushButton("复制配置路径")
        self.copy_config_path_button.clicked.connect(self._copy_config_path_clicked)
        self.copy_diagnostics_button = QPushButton("复制诊断信息")
        self.copy_diagnostics_button.clicked.connect(self._copy_diagnostics_clicked)
        self.open_readme_button = QPushButton("打开使用说明")
        self.open_readme_button.clicked.connect(self._open_readme_clicked)
        self.copy_about_button = QPushButton("复制版本信息")
        self.copy_about_button.clicked.connect(self._copy_about_clicked)
        self.open_app_folder_button = QPushButton("打开软件目录")
        self.open_app_folder_button.clicked.connect(self._open_app_folder_clicked)

        api_buttons_layout = QHBoxLayout()
        api_buttons_layout.setSpacing(8)
        api_buttons_layout.addWidget(self.save_api_config_button)
        api_buttons_layout.addWidget(self.test_backend_button)
        api_buttons_layout.addWidget(self.test_provider_button)

        self.api_layout = QFormLayout()
        self.api_layout.setContentsMargins(18, 16, 18, 16)
        self.api_layout.setHorizontalSpacing(16)
        self.api_layout.setVerticalSpacing(10)
        self.api_layout.setLabelAlignment(
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
        )
        self.api_layout.setFieldGrowthPolicy(
            QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow
        )
        self.api_layout.addRow("服务类型", self.api_provider_combo)
        self.api_layout.addRow("Base URL", self.api_base_url_edit)
        self.api_layout.addRow("API Key", self.api_key_edit)
        self.api_layout.addRow("", self.show_api_key_checkbox)
        self.api_layout.addRow("视觉模型", self.api_model_edit)
        self.api_layout.addRow("文本翻译模型", self.api_text_model_edit)
        self.api_layout.addRow("文本超时秒数", self.api_text_timeout_edit)
        self.api_layout.addRow("", self.api_text_retry_checkbox)
        self.api_layout.addRow("", api_buttons_layout)
        self.api_layout.addRow("", self.api_config_feedback_label)
        self.api_group = QGroupBox("API 配置")
        self.api_group.setObjectName("SectionGroup")
        self.api_group.setMinimumHeight(250)
        self.api_group.setLayout(self.api_layout)

        self.first_use_help_label = QLabel(
            "首次使用时，请先选择 OpenAI 兼容服务，然后填写：\n"
            "Base URL：你的本地反代或中转站地址，例如 http://127.0.0.1:8317/v1。\n"
            "API Key：你的反代或中转站提供的 Key，软件不会做格式校验。\n"
            "视觉模型：接口里实际可用的看图模型名称。\n"
            "文本翻译模型：OCR 快速模式优先使用的文本模型，可留空回退到视觉模型。\n"
            "文本超时秒数：OCR 快速模式里文本模型最多等待多久，建议 15-45 秒。\n"
            "保存后后端通常会自动重新加载配置；如果提示加载失败，再重新运行 Start ScreenTrans.bat。"
        )
        self.first_use_help_label.setWordWrap(True)
        help_buttons_layout = QHBoxLayout()
        help_buttons_layout.addWidget(self.copy_config_path_button)
        help_buttons_layout.addWidget(self.copy_diagnostics_button)
        help_buttons_layout.addWidget(self.open_readme_button)
        help_layout = QVBoxLayout()
        help_layout.addWidget(self.first_use_help_label)
        help_layout.addLayout(help_buttons_layout)
        self.help_group = QGroupBox("首次使用提示")
        self.help_group.setObjectName("SectionGroup")
        self.help_group.setLayout(help_layout)

        about_layout = QVBoxLayout()
        about_layout.setContentsMargins(18, 16, 18, 16)
        about_layout.setSpacing(10)
        self.about_summary_label = QLabel(self._build_about_summary_text())
        self.about_summary_label.setWordWrap(True)
        about_buttons_layout = QHBoxLayout()
        about_buttons_layout.setSpacing(8)
        about_buttons_layout.addWidget(self.copy_about_button)
        about_buttons_layout.addWidget(self.open_app_folder_button)
        about_buttons_layout.addStretch()
        about_layout.addWidget(self.about_summary_label)
        about_layout.addLayout(about_buttons_layout)
        self.about_group = QGroupBox("关于 ScreenTrans")
        self.about_group.setObjectName("SectionGroup")
        self.about_group.setLayout(about_layout)

        backend_status_layout = QFormLayout()
        backend_status_layout.addRow("后端地址", self.backend_label)
        backend_status_layout.addRow("连接状态", self.connection_label)
        backend_status_layout.addRow("服务类型", self.provider_label)
        backend_status_layout.addRow("真实 API", self.real_api_label)
        backend_status_layout.addRow("当前 Base URL", self.active_base_url_label)
        backend_status_layout.addRow("当前视觉模型", self.active_model_label)
        backend_status_layout.addRow("当前文本模型", self.active_text_model_label)
        backend_status_layout.addRow("文本超时", self.active_text_timeout_label)
        backend_status_layout.addRow("文本重试", self.active_text_retry_label)
        backend_status_layout.addRow(
            "服务配置",
            self.provider_configured_label,
        )
        backend_status_layout.addRow("请求 ID", self.request_id_label)

        self._translation_history: list[TranslationHistoryEntry] = []
        self.translation_history_view = QTextEdit()
        self.translation_history_view.setReadOnly(True)
        self.translation_history_view.setVisible(False)
        self.copy_latest_translation_button = QPushButton("复制最近译文")
        self.copy_latest_translation_button.clicked.connect(
            self._copy_latest_translation_clicked
        )

        self.event_log = QTextEdit()
        self.event_log.setObjectName("EventLog")
        self.event_log.setReadOnly(True)
        self.event_log.setMinimumHeight(96)
        self.event_log.document().setMaximumBlockCount(300)

        close_button = QPushButton("隐藏")
        close_button.clicked.connect(self.hide)

        self.home_page = self._build_home_page()
        self.history_page = self._build_history_page()
        self.pinboard_page = self._build_pinboard_page()
        self.settings_page = self._build_settings_page(
            translation_group=self.translation_group,
            hotkey_group=self.hotkey_group,
            api_group=self.api_group,
            help_group=self.help_group,
            backend_status_layout=backend_status_layout,
        )

        self.page_stack = QStackedWidget()
        for page in (
            self.home_page,
            self.history_page,
            self.pinboard_page,
            self.settings_page,
        ):
            self.page_stack.addWidget(page)

        self.nav_buttons: dict[str, QPushButton] = {}
        sidebar = self._build_sidebar(close_button)

        layout = QHBoxLayout()
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(sidebar)
        layout.addWidget(self.page_stack, 1)

        central = QWidget()
        central.setLayout(layout)
        self.setCentralWidget(central)
        self._switch_page("首页")
        self.set_translation_history(config.translation_history)
        self.update_pinboard_status(
            screenshot=None,
            translated_screenshot=None,
            request_id=None,
            pin_count=0,
            cache_count=0,
        )
        self._apply_typeless_style()

    def record_hotkey_action(self, action: HotkeyAction) -> None:
        message = describe_hotkey_action(action)
        self.set_status_message(message)
        self.record_system_message(message)

    def set_status_message(self, message: str) -> None:
        self.status_label.setText(message)

    def current_target_language(self) -> str:
        return str(self.target_language_combo.currentData())

    def current_translation_mode(self) -> str:
        return str(self.translation_mode_combo.currentData())

    def current_translation_speed(self) -> str:
        return str(self.translation_speed_combo.currentData())

    def current_hotkeys(self) -> HotkeyMap:
        return HotkeyMap(
            capture=str(self.capture_hotkey_combo.currentData()),
            pin=str(self.pin_hotkey_combo.currentData()),
            translate=str(self.translate_hotkey_combo.currentData()),
        )

    def _home_provider_display(self, provider: str) -> str:
        if provider == "openai_compatible":
            return "OpenAI 兼容"
        if provider == "mock":
            return "模拟接口"
        if len(provider) > 12:
            return f"{provider[:9]}..."
        return provider

    def _home_request_id_display(self, request_id: str) -> str:
        if len(request_id) > 12:
            return f"...{request_id[-9:]}"
        return request_id

    def set_backend_provider(self, provider: str) -> None:
        self.provider_label.setText(provider)
        self.home_provider_value_label.setText(self._home_provider_display(provider))

    def set_backend_connected(
        self,
        provider: str,
        real_api: bool | None = None,
        base_url: str = "",
        model: str = "",
        text_model: str = "",
        text_timeout_seconds: float | None = None,
        text_retry_enabled: bool | None = None,
        provider_configured: bool | None = None,
    ) -> None:
        self.connection_label.setText("已连接")
        self.home_connection_value_label.setText("已连接")
        if hasattr(self, "home_status_pill_label"):
            self.home_status_pill_label.setText("后端已连接")
        self.set_backend_provider(provider)
        if real_api is not None:
            self.real_api_label.setText("是" if real_api else "否")
            self.home_real_api_value_label.setText("是" if real_api else "否")
            if hasattr(self, "home_status_pill_label") and real_api:
                self.home_status_pill_label.setText("真实 API 已就绪")
        if base_url:
            self.active_base_url_label.setText(base_url)
        else:
            self.active_base_url_label.setText("无")
        if model:
            self.active_model_label.setText(model)
        else:
            self.active_model_label.setText("无")
        if text_model:
            self.active_text_model_label.setText(text_model)
        else:
            self.active_text_model_label.setText(model or "无")
        if text_timeout_seconds is not None:
            self.active_text_timeout_label.setText(
                f"{self._format_seconds(text_timeout_seconds)} 秒"
            )
        if text_retry_enabled is not None:
            self.active_text_retry_label.setText("开启" if text_retry_enabled else "关闭")
        if provider_configured is not None:
            configured = "完整" if provider_configured else "不完整"
            self.provider_configured_label.setText(configured)
        if real_api is not None or provider_configured is not None:
            self._set_setup_status_from_backend(
                provider=provider,
                real_api=real_api,
                provider_configured=provider_configured,
            )
        self._refresh_home_current_state_summary()

    def set_backend_unavailable(self) -> None:
        self.connection_label.setText("不可用")
        self.home_connection_value_label.setText("不可用")
        if hasattr(self, "home_status_pill_label"):
            self.home_status_pill_label.setText("后端不可用")
        self.set_backend_provider("不可用")
        self.real_api_label.setText("不可用")
        self.home_real_api_value_label.setText("不可用")
        self.active_base_url_label.setText("不可用")
        self.active_model_label.setText("不可用")
        self.active_text_model_label.setText("不可用")
        self.active_text_timeout_label.setText("不可用")
        self.active_text_retry_label.setText("不可用")
        self.provider_configured_label.setText("不可用")
        self.setup_status_label.setText(
            "后端未连接。请通过 Start ScreenTrans.bat 启动软件，"
            "或先启动后端服务后再点击“测试后端”。"
        )
        self._refresh_home_current_state_summary()

    def set_backend_health(self, health: BackendHealth) -> None:
        self.set_backend_connected(
            provider=health.provider,
            real_api=health.real_api,
            base_url=health.openai_compatible_base_url,
            model=health.openai_compatible_model,
            text_model=health.openai_compatible_effective_text_model,
            text_timeout_seconds=health.openai_compatible_text_timeout_seconds,
            text_retry_enabled=health.openai_compatible_text_retry_enabled,
            provider_configured=health.provider_configured,
        )

    def set_last_request_id(self, request_id: str) -> None:
        self.request_id_label.setText(request_id)
        self.home_request_id_value_label.setText(
            self._home_request_id_display(request_id)
        )
        self.pinboard_request_id_value_label.setText(request_id)

    def set_translation_history(
        self,
        entries: list[TranslationHistoryEntry],
    ) -> None:
        self._translation_history = list(entries[:10])
        self._clear_layout(self.history_items_layout)
        self.history_result_labels = []
        self.history_copy_buttons = []
        self.history_copy_detail_buttons = []
        self.history_row_cards = []
        self.history_empty_card.setVisible(not self._translation_history)
        self.history_empty_label.setVisible(not self._translation_history)
        self._update_home_recent_summary(self._translation_history)

        if not self._translation_history:
            self.translation_history_view.setPlainText("暂无翻译记录。")
            self.copy_latest_translation_button.setEnabled(False)
            self.clear_translation_history_button.setEnabled(False)
            self.history_items_layout.addStretch()
            return

        lines = [
            _format_translation_history_entry(entry)
            for entry in self._translation_history
        ]
        self.translation_history_view.setPlainText("\n".join(lines))
        self.copy_latest_translation_button.setEnabled(True)
        self.clear_translation_history_button.setEnabled(True)

        for entry in self._translation_history:
            self.history_items_layout.addWidget(self._build_history_row(entry))

        self.history_items_layout.addStretch()

    def update_pinboard_status(
        self,
        *,
        screenshot: object | None,
        translated_screenshot: object | None,
        request_id: str | None,
        pin_count: int,
        cache_count: int = 0,
    ) -> None:
        if screenshot is None:
            self.pinboard_screenshot_value_label.setText("暂无截图")
            self.pinboard_screenshot_metric_label.setText("暂无截图")
            has_screenshot = False
        else:
            screenshot_text = f"{screenshot.width} x {screenshot.height} px"
            self.pinboard_screenshot_value_label.setText(screenshot_text)
            self.pinboard_screenshot_metric_label.setText(screenshot_text)
            has_screenshot = True

        translated_text = "已有译图" if translated_screenshot is not None else "暂无译图"
        request_text = request_id or "无"
        pin_count_text = str(pin_count)
        cache_count_text = str(cache_count)
        self.pinboard_translated_value_label.setText(translated_text)
        self.pinboard_translated_metric_label.setText(translated_text)
        self.pinboard_request_id_value_label.setText(request_text)
        self.pinboard_request_metric_label.setText(request_text)
        self.pinboard_pin_count_value_label.setText(pin_count_text)
        self.pinboard_pin_count_metric_label.setText(pin_count_text)
        self.pinboard_cache_value_label.setText(cache_count_text)
        self.pinboard_repin_button.setEnabled(has_screenshot)
        self.pinboard_translate_button.setEnabled(
            has_screenshot and not self._translation_active
        )
        self.pinboard_close_all_button.setEnabled(pin_count > 0)

    def set_translation_active(self, active: bool) -> None:
        self._translation_active = active
        if hasattr(self, "home_translate_button"):
            self.home_translate_button.setEnabled(not active)
        if hasattr(self, "home_cancel_translation_button"):
            self.home_cancel_translation_button.setEnabled(active)
        if hasattr(self, "pinboard_cancel_translation_button"):
            self.pinboard_cancel_translation_button.setEnabled(active)
        if hasattr(self, "pinboard_translate_button"):
            has_screenshot = self.pinboard_screenshot_value_label.text() != "暂无截图"
            self.pinboard_translate_button.setEnabled(has_screenshot and not active)

    def set_provider_check_active(self, active: bool) -> None:
        if not hasattr(self, "test_provider_button"):
            return

        self.test_provider_button.setEnabled(not active)
        self.test_provider_button.setText("测试中..." if active else "测试 API")

    def record_system_message(self, message: str) -> None:
        timestamp = datetime.now().strftime("%H:%M:%S")
        self.event_log.append(f"[{timestamp}] {message}")

    def copy_event_log_to_clipboard(self) -> None:
        log_text = self.event_log.toPlainText().strip()
        status_text = self.status_label.text().strip()
        copied_text = (
            f"当前状态：{status_text or '无'}\n\n"
            f"运行日志：\n{log_text or '暂无日志。'}"
        )
        self._set_clipboard_text(copied_text)
        self.record_system_message("已复制运行日志。")

    def clear_event_log(self) -> None:
        self.event_log.clear()
        self.record_system_message("已清空运行日志。")

    def _target_language_index_changed(self, _index: int) -> None:
        self.home_language_value_label.setText(self._current_target_language_label())
        self._refresh_home_current_state_summary()
        self.target_language_changed.emit(self.current_target_language())

    def _translation_mode_index_changed(self, _index: int) -> None:
        self.translation_mode_changed.emit(self.current_translation_mode())

    def _translation_speed_index_changed(self, _index: int) -> None:
        self.translation_speed_changed.emit(self.current_translation_speed())

    def _create_hotkey_combo(self, selected_hotkey: str) -> QComboBox:
        combo = NoWheelComboBox()
        for hotkey in SUPPORTED_FUNCTION_HOTKEYS:
            combo.addItem(hotkey, hotkey)
        self._set_hotkey_combo_value(combo, selected_hotkey)
        return combo

    def _set_hotkey_combo_value(self, combo: QComboBox, hotkey: str) -> None:
        index = combo.findData(hotkey)
        if index < 0:
            index = combo.findData("F1")
        combo.setCurrentIndex(index)

    def _save_hotkeys_clicked(self) -> None:
        hotkeys = self.current_hotkeys()
        self._set_home_shortcut_text(hotkeys)
        self.hotkeys_save_requested.emit(hotkeys)

    def _restore_default_hotkeys_clicked(self) -> None:
        defaults = HotkeyMap()
        self._set_hotkey_combo_value(self.capture_hotkey_combo, defaults.capture)
        self._set_hotkey_combo_value(self.pin_hotkey_combo, defaults.pin)
        self._set_hotkey_combo_value(self.translate_hotkey_combo, defaults.translate)
        self._set_home_shortcut_text(defaults)
        self.hotkeys_save_requested.emit(defaults)

    def current_api_config(self) -> LocalServerConfig:
        return LocalServerConfig(
            provider=str(self.api_provider_combo.currentData()),
            base_url=self.api_base_url_edit.text().strip(),
            api_key=self.api_key_edit.text().strip(),
            model=self.api_model_edit.text().strip(),
            text_model=self.api_text_model_edit.text().strip(),
            text_timeout_seconds=self._current_text_timeout_seconds(),
            text_retry_enabled=self.api_text_retry_checkbox.isChecked(),
        )

    def _current_text_timeout_seconds(self) -> float:
        value = self.api_text_timeout_edit.text().strip()
        if not value:
            return 30.0
        try:
            parsed = float(value)
        except ValueError:
            return 30.0
        return max(1.0, min(300.0, parsed))

    def _show_api_key_toggled(self, checked: bool) -> None:
        mode = QLineEdit.EchoMode.Normal if checked else QLineEdit.EchoMode.Password
        self.api_key_edit.setEchoMode(mode)

    def _save_api_config_clicked(self) -> None:
        config = self.current_api_config()
        if not self._validate_api_config_before_save(config):
            return

        self.set_api_config_save_result("正在保存 API 配置，并准备通知后端重新加载。")
        self.api_config_save_requested.emit(config)

    def _validate_api_config_before_save(self, config: LocalServerConfig) -> bool:
        if config.provider == "mock":
            return True

        missing_fields: list[tuple[str, QLineEdit]] = []
        if not config.base_url:
            missing_fields.append(("Base URL", self.api_base_url_edit))
        if not config.api_key:
            missing_fields.append(("API Key", self.api_key_edit))
        if not config.model:
            missing_fields.append(("视觉模型", self.api_model_edit))

        if not missing_fields:
            return True

        missing_names = "、".join(name for name, _field in missing_fields)
        message = (
            f"API 配置没有保存：请先真正填写 {missing_names}。"
            "输入框里的灰色内容只是示例，不会被当作配置保存。"
        )
        self.set_status_message(message)
        self.api_config_feedback_label.setText(message)
        self.record_system_message(message)
        missing_fields[0][1].setFocus()
        return False

    def set_api_config_save_result(self, message: str) -> None:
        self.api_config_feedback_label.setText(message)
        self.set_status_message(message)

    def _copy_config_path_clicked(self) -> None:
        self._set_clipboard_text(str(self.config.local_server_config_path))
        self.record_system_message(
            f"配置路径已复制：{self.config.local_server_config_path}"
        )

    def _copy_diagnostics_clicked(self) -> None:
        self._set_clipboard_text(self._build_support_diagnostics_text())
        self.record_system_message("已复制诊断信息。")

    def _open_readme_clicked(self) -> None:
        self.readme_open_requested.emit(self.config.help_readme_path)

    def _copy_about_clicked(self) -> None:
        self._set_clipboard_text(self._build_about_details_text())
        self.record_system_message("已复制版本信息。")

    def _open_app_folder_clicked(self) -> None:
        self.app_folder_open_requested.emit(self.config.app_folder_path)

    def _copy_latest_translation_clicked(self) -> None:
        if not self._translation_history:
            return

        self._set_clipboard_text(self._translation_history[0].summary)
        self.history_copy_feedback_label.setText("已复制最近译文摘要。")
        self.record_system_message("已复制最近译文摘要。")

    def _set_setup_status_from_backend(
        self,
        provider: str,
        real_api: bool | None,
        provider_configured: bool | None,
    ) -> None:
        if provider == "mock" or real_api is False:
            self.setup_status_label.setText(
                "当前正在使用模拟翻译。若要翻译真实截图，请先配置 API：在 API 配置中选择 "
                "OpenAI 兼容，填写 Base URL、API Key、视觉模型和文本翻译模型，然后保存 API 配置。"
            )
            return

        if real_api and provider_configured is False:
            self.setup_status_label.setText(
                "真实 API 配置不完整。请补齐 Base URL、API Key 和视觉模型，"
                "保存后后端通常会自动重新加载配置；如果仍不生效，再重新运行 Start ScreenTrans.bat。"
            )
            return

        if real_api and provider_configured:
            self.setup_status_label.setText(
                "已连接真实 API。现在可以用 F1 截图，再按 F3 翻译。"
            )
            return

        self.setup_status_label.setText(
            "已连接后端。请检查服务类型和 API 配置是否符合你的使用方式。"
        )

    def _build_home_page(self) -> QWidget:
        self.home_title_label = QLabel("截图翻译，贴回原处")
        self.home_title_label.setObjectName("HomeTitle")
        self.home_shortcut_label = QLabel()
        self.home_shortcut_label.setObjectName("HomeSubtitle")
        self._set_home_shortcut_text(self.config.hotkeys)

        self.home_status_pill_label = QLabel("后端检查中")
        self.home_status_pill_label.setObjectName("HomeStatusPill")
        self.home_status_pill_label.setAlignment(Qt.AlignmentFlag.AlignCenter)

        hero_copy_layout = QVBoxLayout()
        hero_copy_layout.setContentsMargins(0, 0, 0, 0)
        hero_copy_layout.setSpacing(8)
        hero_copy_layout.addWidget(self.home_title_label)
        self.home_hero_description_label = QLabel(
            "选中屏幕内容后，截图进入剪贴板；需要对照时贴出，需要理解时翻译回原处。"
        )
        self.home_hero_description_label.setObjectName("HeroDescription")
        self.home_hero_description_label.setWordWrap(True)
        hero_copy_layout.addWidget(self.home_hero_description_label)

        hero_layout = QHBoxLayout()
        hero_layout.setContentsMargins(4, 2, 4, 8)
        hero_layout.setSpacing(24)
        hero_layout.addLayout(hero_copy_layout, 1)
        hero_layout.addWidget(
            self.home_status_pill_label,
            0,
            Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignRight,
        )

        self.home_hero_panel = QWidget()
        self.home_hero_panel.setObjectName("HeroPanel")
        self.home_hero_panel.setLayout(hero_layout)

        self.home_status_grid = QGridLayout()
        self.home_status_grid.setContentsMargins(0, 0, 0, 0)
        self.home_status_grid.setHorizontalSpacing(14)
        self.home_status_grid.setVerticalSpacing(12)
        self.home_status_grid.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.home_status_cards: list[QWidget] = []
        for index, (title, value_label) in enumerate(
            (
                ("目标语言", self.home_language_value_label),
                ("后端状态", self.home_connection_value_label),
                ("翻译接口", self.home_provider_value_label),
                ("真实 API", self.home_real_api_value_label),
                ("最近请求", self.home_request_id_value_label),
            )
        ):
            status_card = self._build_status_card(title, value_label)
            self.home_status_cards.append(status_card)
            self.home_status_grid.addWidget(
                status_card,
                0,
                index,
                Qt.AlignmentFlag.AlignCenter,
            )

        status_grid_container = QWidget()
        status_grid_container.setObjectName("StatusGrid")
        status_grid_container.setLayout(self.home_status_grid)

        self._build_home_current_state_card()

        overview_layout = QHBoxLayout()
        overview_layout.setContentsMargins(0, 0, 0, 0)
        overview_layout.setSpacing(0)
        overview_layout.addWidget(status_grid_container, 1)

        self.home_overview_panel = QWidget()
        self.home_overview_panel.setObjectName("OverviewPanel")
        self.home_overview_panel.setLayout(overview_layout)

        self.home_capture_button = QPushButton("开始截图")
        self.home_capture_button.setProperty("primary", True)
        self.home_capture_button.clicked.connect(self.capture_requested.emit)
        self.home_pin_button = QPushButton("固定贴图")
        self.home_pin_button.clicked.connect(self.pin_latest_requested.emit)
        self.home_translate_button = QPushButton("立即翻译")
        self.home_translate_button.clicked.connect(self.translate_latest_requested.emit)
        self.home_settings_button = QPushButton("配置设置")
        self.home_settings_button.clicked.connect(
            lambda _checked=False: self._switch_page("设置")
        )

        self.home_capture_action_card = self._build_home_command_card(
            object_name="CommandCardCapture",
            tone="blue",
            icon="capture",
            shortcut="F1",
            title="框选截图",
            hint="按 F1 进入截图，确认后图片会进入剪贴板。",
            button=self.home_capture_button,
        )
        self.home_pin_action_card = self._build_home_command_card(
            object_name="CommandCardPin",
            tone="blueMuted",
            icon="pin",
            shortcut="F2",
            title="固定画面",
            hint="按 F2 把最新截图贴到屏幕上，方便对照。",
            button=self.home_pin_button,
        )
        self.home_translate_action_card = self._build_home_command_card(
            object_name="CommandCardTranslate",
            tone="peach",
            icon="translate",
            shortcut="F3",
            title="翻译覆盖",
            hint="按 F3 调用当前接口，把译文画回截图原处。",
            button=self.home_translate_button,
            secondary_button=self.home_settings_button,
        )

        self.home_command_cards_layout = QHBoxLayout()
        self.home_command_cards_layout.setContentsMargins(0, 0, 0, 0)
        self.home_command_cards_layout.setSpacing(14)
        self.home_command_cards_layout.addWidget(self.home_capture_action_card)
        self.home_command_cards_layout.addWidget(self.home_pin_action_card)
        self.home_command_cards_layout.addWidget(self.home_translate_action_card)

        self.home_command_strip = QWidget()
        self.home_command_strip.setObjectName("CommandStrip")
        self.home_command_strip.setLayout(self.home_command_cards_layout)

        self.home_quick_action_card = QWidget()
        self.home_quick_action_card.setObjectName("FeatureCard")
        self.home_quick_action_card.setProperty("variant", "commandShell")
        quick_action_layout = QVBoxLayout()
        quick_action_layout.setContentsMargins(0, 0, 0, 0)
        quick_action_layout.setSpacing(0)
        quick_action_layout.addWidget(self.home_command_strip)
        self.home_quick_action_card.setLayout(quick_action_layout)

        self.home_bottom_layout = QHBoxLayout()
        self.home_bottom_layout.setContentsMargins(0, 0, 0, 0)
        self.home_bottom_layout.setSpacing(16)
        self.home_bottom_layout.addWidget(self._build_home_recent_card(), 3)
        self.home_bottom_layout.addWidget(self._build_home_activity_card(), 2)

        surface_layout = QVBoxLayout()
        surface_layout.setContentsMargins(24, 20, 24, 20)
        surface_layout.setSpacing(14)
        surface_layout.addWidget(self.home_hero_panel)
        surface_layout.addWidget(self.home_overview_panel)
        surface_layout.addWidget(self.home_quick_action_card)
        surface_layout.addLayout(self.home_bottom_layout, 1)

        self.home_workspace_surface = QWidget()
        self.home_workspace_surface.setObjectName("WorkspaceSurface")
        self.home_workspace_surface.setLayout(surface_layout)
        self._apply_soft_shadow(
            self.home_workspace_surface,
            blur_radius=42,
            y_offset=16,
            alpha=48,
        )

        home_layout = QVBoxLayout()
        home_layout.setContentsMargins(24, 42, 24, 24)
        home_layout.setSpacing(0)
        home_layout.addWidget(self.home_workspace_surface)
        self.home_page_layout = home_layout

        page = QWidget()
        page.setObjectName("ContentPage")
        page.setLayout(home_layout)
        return page

    def _apply_soft_shadow(
        self,
        widget: QWidget,
        *,
        blur_radius: int = 28,
        y_offset: int = 10,
        alpha: int = 34,
    ) -> None:
        shadow = QGraphicsDropShadowEffect(widget)
        shadow.setBlurRadius(blur_radius)
        shadow.setOffset(0, y_offset)
        shadow.setColor(QColor(0, 0, 0, alpha))
        widget.setGraphicsEffect(shadow)

    def _build_status_card(self, title: str, value_label: QLabel) -> QWidget:
        title_label = QLabel(title)
        title_label.setObjectName("CardTitle")
        value_label.setObjectName("CardValue")
        value_label.setWordWrap(True)

        layout = QVBoxLayout()
        layout.setContentsMargins(14, 13, 14, 13)
        layout.setSpacing(6)
        layout.addWidget(title_label)
        layout.addWidget(value_label)
        layout.addStretch()

        card = QWidget()
        card.setObjectName("StatusCard")
        card.setProperty("variant", "metric")
        card.setFixedSize(136, 112)
        card.setLayout(layout)
        return card

    def _build_home_current_state_card(self) -> QWidget:
        self.home_current_state_title_label = QLabel("当前状态")
        self.home_current_state_title_label.setObjectName("CardTitle")
        self.home_current_state_summary_label = QLabel()
        self.home_current_state_summary_label.setObjectName("StateSummary")
        self.home_current_state_summary_label.setWordWrap(True)
        self._refresh_home_current_state_summary()

        layout = QVBoxLayout()
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(8)
        layout.addWidget(self.home_current_state_title_label)
        layout.addWidget(self.home_current_state_summary_label)
        layout.addWidget(self.setup_status_label)
        layout.addStretch()

        self.home_current_state_card = QWidget()
        self.home_current_state_card.setObjectName("FeatureCard")
        self.home_current_state_card.setProperty("variant", "focusMetric")
        self.home_current_state_card.setMinimumHeight(142)
        self.home_current_state_card.setLayout(layout)
        return self.home_current_state_card

    def _build_command_icon_pixmap(self, icon_name: str) -> QPixmap:
        pixmap = QPixmap(22, 22)
        pixmap.fill(Qt.GlobalColor.transparent)

        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        pen = QPen(QColor("#FFFFFF"))
        pen.setWidthF(1.9)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)

        if icon_name == "capture":
            painter.drawRoundedRect(4, 4, 14, 14, 3, 3)
            painter.drawLine(11, 2, 11, 6)
            painter.drawLine(11, 16, 11, 20)
            painter.drawLine(2, 11, 6, 11)
            painter.drawLine(16, 11, 20, 11)
        elif icon_name == "pin":
            painter.drawRoundedRect(6, 3, 10, 11, 3, 3)
            painter.drawLine(11, 14, 11, 20)
            painter.drawLine(8, 17, 14, 17)
        else:
            painter.drawRoundedRect(3, 5, 16, 11, 3, 3)
            painter.drawLine(7, 9, 14, 9)
            painter.drawLine(14, 9, 11, 6)
            painter.drawLine(14, 9, 11, 12)

        painter.end()
        return pixmap

    def _build_home_command_card(
        self,
        *,
        object_name: str,
        tone: str,
        icon: str,
        shortcut: str,
        title: str,
        hint: str,
        button: QPushButton,
        secondary_button: QPushButton | None = None,
    ) -> QWidget:
        icon_label = QLabel()
        icon_label.setObjectName("CommandIcon")
        icon_label.setProperty("tone", tone)
        icon_label.setProperty("iconName", icon)
        icon_label.setPixmap(self._build_command_icon_pixmap(icon))
        icon_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        if not hasattr(self, "home_command_icon_labels"):
            self.home_command_icon_labels: list[QLabel] = []
        self.home_command_icon_labels.append(icon_label)
        shortcut_label = QLabel(shortcut)
        shortcut_label.setObjectName("CommandShortcut")
        shortcut_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title_label = QLabel(title)
        title_label.setObjectName("ActionTitle")
        hint_label = QLabel(hint)
        hint_label.setObjectName("ActionHint")
        hint_label.setWordWrap(True)

        buttons_layout = QHBoxLayout()
        buttons_layout.setContentsMargins(0, 8, 0, 0)
        buttons_layout.setSpacing(9)
        button.setProperty("primary", False)
        button.setProperty("commandButton", True)
        buttons_layout.addWidget(button)
        if secondary_button is not None:
            secondary_button.setProperty("primary", False)
            secondary_button.setProperty("commandButton", True)
            buttons_layout.addWidget(secondary_button)
        buttons_layout.addStretch()

        header_layout = QHBoxLayout()
        header_layout.setContentsMargins(0, 0, 0, 0)
        header_layout.setSpacing(8)
        header_layout.addWidget(icon_label, 0, Qt.AlignmentFlag.AlignLeft)
        header_layout.addStretch()
        header_layout.addWidget(shortcut_label, 0, Qt.AlignmentFlag.AlignRight)

        layout = QVBoxLayout()
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(10)
        layout.addLayout(header_layout)
        layout.addWidget(title_label)
        layout.addWidget(hint_label)
        layout.addStretch()
        layout.addLayout(buttons_layout)

        card = QWidget()
        card.setObjectName(object_name)
        card.setProperty("tone", tone)
        card.setMinimumHeight(136)
        card.setLayout(layout)
        return card

    def _build_home_quick_action_card(self) -> QWidget:
        title_label = QLabel("快捷操作")
        title_label.setObjectName("CardTitle")
        hint_label = QLabel("不用记菜单：截图、贴图、翻译和配置都可以从这里直接开始。")
        hint_label.setObjectName("ActionHint")
        hint_label.setWordWrap(True)

        self.home_capture_button = QPushButton("开始截图")
        self.home_capture_button.setProperty("primary", True)
        self.home_capture_button.clicked.connect(self.capture_requested.emit)
        self.home_pin_button = QPushButton("固定贴图")
        self.home_pin_button.clicked.connect(self.pin_latest_requested.emit)
        self.home_translate_button = QPushButton("立即翻译")
        self.home_translate_button.clicked.connect(self.translate_latest_requested.emit)
        self.home_settings_button = QPushButton("配置设置")
        self.home_settings_button.clicked.connect(
            lambda _checked=False: self._switch_page("设置")
        )

        buttons_layout = QHBoxLayout()
        buttons_layout.setContentsMargins(0, 0, 0, 0)
        buttons_layout.setSpacing(10)
        buttons_layout.addWidget(self.home_capture_button)
        buttons_layout.addWidget(self.home_pin_button)
        buttons_layout.addWidget(self.home_translate_button)
        buttons_layout.addWidget(self.home_settings_button)
        buttons_layout.addStretch()

        layout = QVBoxLayout()
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(8)
        layout.addWidget(title_label)
        layout.addWidget(hint_label)
        layout.addLayout(buttons_layout)

        self.home_quick_action_card = QWidget()
        self.home_quick_action_card.setObjectName("FeatureCard")
        self.home_quick_action_card.setLayout(layout)
        return self.home_quick_action_card

    def _build_home_recent_card(self) -> QWidget:
        title_label = QLabel("最近翻译")
        title_label.setObjectName("CardTitle")
        self.home_recent_summary_label = QLabel("还没有翻译结果。按 F1 截图，再按 F3 翻译。")
        self.home_recent_summary_label.setObjectName("RecentSummary")
        self.home_recent_summary_label.setWordWrap(True)
        self.home_recent_open_history_button = QPushButton("查看历史记录")
        self.home_recent_open_history_button.clicked.connect(
            lambda _checked=False: self._switch_page("历史记录")
        )

        action_layout = QHBoxLayout()
        action_layout.setContentsMargins(0, 0, 0, 0)
        action_layout.addWidget(self.home_recent_open_history_button)
        action_layout.addStretch()

        layout = QVBoxLayout()
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(8)
        layout.addWidget(title_label)
        layout.addWidget(self.home_recent_summary_label)
        layout.addLayout(action_layout)
        layout.addStretch()

        self.home_recent_card = QWidget()
        self.home_recent_card.setObjectName("FeatureCard")
        self.home_recent_card.setProperty("variant", "recentCard")
        self.home_recent_card.setMinimumHeight(118)
        self.home_recent_card.setLayout(layout)
        return self.home_recent_card

    def _build_home_activity_card(self) -> QWidget:
        title_label = QLabel("运行日志")
        title_label.setObjectName("CardTitle")
        self.home_copy_log_button = QPushButton("复制日志")
        self.home_copy_log_button.setProperty("commandButton", True)
        self.home_copy_log_button.clicked.connect(self.copy_event_log_to_clipboard)
        self.home_clear_log_button = QPushButton("清空日志")
        self.home_clear_log_button.setProperty("commandButton", True)
        self.home_clear_log_button.clicked.connect(self.clear_event_log)
        self.home_cancel_translation_button = QPushButton("取消翻译")
        self.home_cancel_translation_button.setProperty("commandButton", True)
        self.home_cancel_translation_button.setEnabled(False)
        self.home_cancel_translation_button.clicked.connect(
            self.cancel_translation_requested.emit
        )

        header_layout = QHBoxLayout()
        header_layout.setContentsMargins(0, 0, 0, 0)
        header_layout.setSpacing(8)
        header_layout.addWidget(title_label)
        header_layout.addStretch()
        header_layout.addWidget(self.home_copy_log_button)
        header_layout.addWidget(self.home_clear_log_button)
        header_layout.addWidget(self.home_cancel_translation_button)

        layout = QVBoxLayout()
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(8)
        layout.addLayout(header_layout)
        layout.addWidget(self.status_label)
        layout.addWidget(self.event_log, 1)

        self.home_activity_card = QWidget()
        self.home_activity_card.setObjectName("FeatureCard")
        self.home_activity_card.setProperty("variant", "activityLog")
        self.home_activity_card.setLayout(layout)
        return self.home_activity_card

    def _build_settings_page(
        self,
        translation_group: QGroupBox,
        hotkey_group: QGroupBox,
        api_group: QGroupBox,
        help_group: QGroupBox,
        backend_status_layout: QFormLayout,
    ) -> QWidget:
        self.backend_group = QGroupBox("后端状态")
        self.backend_group.setObjectName("SectionGroup")
        self.backend_group.setLayout(backend_status_layout)
        for group in (
            translation_group,
            hotkey_group,
            api_group,
            self.help_group,
            self.about_group,
            self.backend_group,
        ):
            group.setProperty("settingSection", True)

        self.settings_title_label = QLabel("设置")
        self.settings_title_label.setObjectName("PageTitle")
        self.settings_description_label = QLabel(
            "集中管理目标语言、热键、API 和后端状态。保持配置清楚，软件才更稳定。"
        )
        self.settings_description_label.setObjectName("PageDescription")
        self.settings_description_label.setWordWrap(True)

        helper_title = QLabel("推荐配置顺序")
        helper_title.setObjectName("CardTitle")
        helper_text = QLabel("先选择目标语言和翻译模式，再确认热键；接着填写 API 配置，最后测试后端连接。")
        helper_text.setObjectName("ActionHint")
        helper_text.setWordWrap(True)
        helper_layout = QVBoxLayout()
        helper_layout.setContentsMargins(16, 14, 16, 14)
        helper_layout.setSpacing(8)
        helper_layout.addWidget(helper_title)
        helper_layout.addWidget(helper_text)
        self.settings_helper_card = QWidget()
        self.settings_helper_card.setObjectName("SettingsHelperCard")
        self.settings_helper_card.setLayout(helper_layout)

        layout = QVBoxLayout()
        layout.setContentsMargins(28, 24, 28, 28)
        layout.setSpacing(16)
        layout.addWidget(self.settings_title_label)
        layout.addWidget(self.settings_description_label)
        layout.addWidget(self.settings_helper_card)
        layout.addWidget(translation_group)
        layout.addWidget(hotkey_group)
        layout.addWidget(api_group)
        layout.addWidget(help_group)
        layout.addWidget(self.about_group)
        layout.addWidget(self.backend_group)
        layout.addStretch()
        self.settings_content_layout = layout

        self.settings_surface = QWidget()
        self.settings_surface.setObjectName("PageSurface")
        self.settings_surface.setLayout(layout)
        self._apply_soft_shadow(
            self.settings_surface,
            blur_radius=42,
            y_offset=16,
            alpha=42,
        )

        self.settings_scroll_area = QScrollArea()
        self.settings_scroll_area.setWidgetResizable(True)
        self.settings_scroll_area.setWidget(self.settings_surface)
        self.settings_scroll_area.setObjectName("SettingsScroll")
        self.settings_scroll_area.viewport().setObjectName("SettingsScrollViewport")

        page_layout = QVBoxLayout()
        page_layout.setContentsMargins(24, 42, 24, 24)
        page_layout.addWidget(self.settings_scroll_area)

        page = QWidget()
        page.setObjectName("ContentPage")
        page.setLayout(page_layout)
        return page

    def _build_history_page(self) -> QWidget:
        title_label = QLabel("历史记录")
        title_label.setObjectName("PageTitle")
        description_label = QLabel(
            "最近 10 条翻译摘要会保存在本地，只记录文字摘要和请求信息，不保存截图图片或 API Key。"
        )
        description_label.setObjectName("PageDescription")
        description_label.setWordWrap(True)

        self.history_empty_title_label = QLabel("暂无记录")
        self.history_empty_title_label.setObjectName("ActionTitle")
        self.history_empty_label = QLabel("按 F1 截图，再按 F3 翻译，最近结果会出现在这里。")
        self.history_empty_label.setObjectName("PageDescription")
        self.history_empty_label.setWordWrap(True)
        self.history_result_labels: list[QLabel] = []
        self.history_copy_buttons: list[QPushButton] = []
        self.history_copy_detail_buttons: list[QPushButton] = []
        self.history_row_cards: list[QWidget] = []
        self.history_copy_feedback_label = QLabel("暂无复制操作。")
        self.history_copy_feedback_label.setObjectName("CopyFeedback")
        self.history_copy_feedback_label.setWordWrap(True)
        self.copy_latest_translation_button.setProperty("commandButton", True)
        self.history_repin_latest_button = QPushButton("重新贴图")
        self.history_repin_latest_button.setProperty("commandButton", True)
        self.history_repin_latest_button.clicked.connect(self.pin_latest_requested.emit)
        self.clear_translation_history_button = QPushButton("清空历史")
        self.clear_translation_history_button.setProperty("commandButton", True)
        self.clear_translation_history_button.clicked.connect(
            self.clear_translation_history_requested.emit
        )

        history_header_layout = QHBoxLayout()
        history_header_layout.setContentsMargins(0, 0, 0, 0)
        history_header_layout.setSpacing(10)
        history_header_layout.addWidget(self.copy_latest_translation_button)
        history_header_layout.addWidget(self.history_repin_latest_button)
        history_header_layout.addWidget(self.clear_translation_history_button)
        history_header_layout.addStretch()

        history_group_layout = QVBoxLayout()
        history_group_layout.setContentsMargins(16, 14, 16, 14)
        history_group_layout.setSpacing(8)
        history_actions_title = QLabel("记录操作")
        history_actions_title.setObjectName("CardTitle")
        history_group_layout.addWidget(history_actions_title)
        history_group_layout.addLayout(history_header_layout)
        history_group_layout.addWidget(self.history_copy_feedback_label)
        history_group_layout.addWidget(self.translation_history_view)
        self.history_toolbar_card = QWidget()
        self.history_toolbar_card.setObjectName("FeatureCard")
        self.history_toolbar_card.setProperty("variant", "toolbarCard")
        self.history_toolbar_card.setLayout(history_group_layout)

        empty_layout = QVBoxLayout()
        empty_layout.setContentsMargins(18, 16, 18, 16)
        empty_layout.setSpacing(8)
        empty_layout.addWidget(self.history_empty_title_label)
        empty_layout.addWidget(self.history_empty_label)
        empty_layout.addStretch()
        self.history_empty_card = QWidget()
        self.history_empty_card.setObjectName("EmptyStateCard")
        self.history_empty_card.setLayout(empty_layout)

        self.history_items_container = QWidget()
        self.history_items_container.setObjectName("HistoryList")
        self.history_items_layout = QVBoxLayout()
        self.history_items_layout.setContentsMargins(0, 0, 0, 0)
        self.history_items_layout.setSpacing(14)
        self.history_items_container.setLayout(self.history_items_layout)

        scroll_area = QScrollArea()
        scroll_area.setWidgetResizable(True)
        scroll_area.setWidget(self.history_items_container)
        scroll_area.setObjectName("HistoryScroll")
        scroll_area.viewport().setObjectName("HistoryScrollViewport")

        surface_layout = QVBoxLayout()
        surface_layout.setContentsMargins(28, 24, 28, 28)
        surface_layout.setSpacing(14)
        surface_layout.addWidget(title_label)
        surface_layout.addWidget(description_label)
        self.history_records_group = QGroupBox("最近翻译记录")
        self.history_records_group.setObjectName("SectionGroup")
        records_group_layout = QVBoxLayout()
        records_group_layout.setContentsMargins(10, 8, 10, 10)
        records_group_layout.setSpacing(12)
        records_group_layout.addWidget(self.history_empty_card)
        records_group_layout.addWidget(scroll_area, 1)
        self.history_records_group.setLayout(records_group_layout)

        surface_layout.addWidget(self.history_toolbar_card)
        surface_layout.addWidget(self.history_records_group, 1)

        self.history_surface = QWidget()
        self.history_surface.setObjectName("PageSurface")
        self.history_surface.setLayout(surface_layout)
        self._apply_soft_shadow(
            self.history_surface,
            blur_radius=42,
            y_offset=16,
            alpha=42,
        )

        layout = QVBoxLayout()
        layout.setContentsMargins(24, 42, 24, 24)
        layout.addWidget(self.history_surface)

        page = QWidget()
        page.setObjectName("ContentPage")
        page.setLayout(layout)
        return page

    def _build_history_row(self, entry: TranslationHistoryEntry) -> QWidget:
        summary_label = QLabel(self._format_history_card_entry(entry))
        summary_label.setWordWrap(True)
        summary_label.setObjectName("HistorySummary")
        self.history_result_labels.append(summary_label)

        copy_button = QPushButton("复制译文")
        copy_button.setProperty("commandButton", True)
        copy_button.clicked.connect(
            lambda _checked=False, item=entry: self._copy_history_text(item)
        )
        self.history_copy_buttons.append(copy_button)
        detail_button = QPushButton("复制详情")
        detail_button.setProperty("commandButton", True)
        detail_button.clicked.connect(
            lambda _checked=False, item=entry: self._copy_history_detail(item)
        )
        self.history_copy_detail_buttons.append(detail_button)

        buttons = QHBoxLayout()
        buttons.setContentsMargins(0, 0, 0, 0)
        buttons.setSpacing(10)
        buttons.addWidget(copy_button)
        buttons.addWidget(detail_button)
        buttons.addStretch()

        layout = QVBoxLayout()
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(8)
        layout.addWidget(summary_label)
        layout.addLayout(buttons)

        row = QWidget()
        row.setObjectName("HistoryCard")
        row.setProperty("variant", "historyItem")
        row.setLayout(layout)
        self.history_row_cards.append(row)
        return row

    def _build_pinboard_page(self) -> QWidget:
        title_label = QLabel("截图贴图")
        title_label.setObjectName("PageTitle")
        description_label = QLabel("查看当前截图、翻译图和贴图窗口状态，并快速重新贴图或继续翻译。")
        description_label.setObjectName("PageDescription")
        description_label.setWordWrap(True)

        self.pinboard_screenshot_value_label = QLabel("暂无截图")
        self.pinboard_translated_value_label = QLabel("暂无译图")
        self.pinboard_request_id_value_label = QLabel("无")
        self.pinboard_pin_count_value_label = QLabel("0")
        self.pinboard_cache_value_label = QLabel("0")
        self.pinboard_screenshot_metric_label = QLabel("暂无截图")
        self.pinboard_translated_metric_label = QLabel("暂无译图")
        self.pinboard_request_metric_label = QLabel("无")
        self.pinboard_pin_count_metric_label = QLabel("0")

        status_layout = QFormLayout()
        status_layout.setContentsMargins(18, 16, 18, 16)
        status_layout.setHorizontalSpacing(18)
        status_layout.setVerticalSpacing(10)
        status_layout.addRow("当前截图", self.pinboard_screenshot_value_label)
        status_layout.addRow("翻译图", self.pinboard_translated_value_label)
        status_layout.addRow("最近请求", self.pinboard_request_id_value_label)
        status_layout.addRow("贴图窗口", self.pinboard_pin_count_value_label)
        status_layout.addRow("翻译缓存", self.pinboard_cache_value_label)

        self.pinboard_status_group = QGroupBox("当前状态")
        self.pinboard_status_group.setObjectName("SectionGroup")
        self.pinboard_status_group.setLayout(status_layout)

        self.pinboard_repin_button = QPushButton("重新贴图")
        self.pinboard_repin_button.setProperty("commandButton", True)
        self.pinboard_repin_button.clicked.connect(self.pin_latest_requested.emit)
        self.pinboard_translate_button = QPushButton("立即翻译")
        self.pinboard_translate_button.setProperty("commandButton", True)
        self.pinboard_translate_button.clicked.connect(self.translate_latest_requested.emit)
        self.pinboard_cancel_translation_button = QPushButton("取消翻译")
        self.pinboard_cancel_translation_button.setProperty("commandButton", True)
        self.pinboard_cancel_translation_button.setEnabled(False)
        self.pinboard_cancel_translation_button.clicked.connect(
            self.cancel_translation_requested.emit
        )
        self.pinboard_close_all_button = QPushButton("关闭所有贴图")
        self.pinboard_close_all_button.setProperty("commandButton", True)
        self.pinboard_close_all_button.clicked.connect(self.close_all_pins_requested.emit)
        self.pinboard_clear_cache_button = QPushButton("清理缓存")
        self.pinboard_clear_cache_button.setProperty("commandButton", True)
        self.pinboard_clear_cache_button.clicked.connect(
            self.clear_translation_cache_requested.emit
        )

        self.pinboard_actions_layout = QHBoxLayout()
        self.pinboard_actions_layout.setContentsMargins(16, 14, 16, 14)
        self.pinboard_actions_layout.setSpacing(10)
        self.pinboard_actions_layout.addWidget(self.pinboard_repin_button)
        self.pinboard_actions_layout.addWidget(self.pinboard_translate_button)
        self.pinboard_actions_layout.addWidget(self.pinboard_cancel_translation_button)
        self.pinboard_actions_layout.addWidget(self.pinboard_clear_cache_button)
        self.pinboard_actions_layout.addWidget(self.pinboard_close_all_button)
        self.pinboard_actions_layout.addStretch()
        self.pinboard_actions_card = QWidget()
        self.pinboard_actions_card.setObjectName("PinboardActionCard")
        self.pinboard_actions_card.setLayout(self.pinboard_actions_layout)

        surface_layout = QVBoxLayout()
        surface_layout.setContentsMargins(28, 24, 28, 28)
        surface_layout.setSpacing(14)
        surface_layout.addWidget(title_label)
        surface_layout.addWidget(description_label)
        surface_layout.addWidget(self._build_pinboard_metrics_card())
        surface_layout.addWidget(self.pinboard_status_group)
        surface_layout.addWidget(self.pinboard_actions_card)
        surface_layout.addStretch()

        self.pinboard_surface = QWidget()
        self.pinboard_surface.setObjectName("PageSurface")
        self.pinboard_surface.setLayout(surface_layout)
        self._apply_soft_shadow(
            self.pinboard_surface,
            blur_radius=42,
            y_offset=16,
            alpha=42,
        )

        layout = QVBoxLayout()
        layout.setContentsMargins(24, 42, 24, 24)
        layout.addWidget(self.pinboard_surface)

        page = QWidget()
        page.setObjectName("ContentPage")
        page.setLayout(layout)
        return page

    def _build_pinboard_metrics_card(self) -> QWidget:
        metrics_layout = QHBoxLayout()
        metrics_layout.setContentsMargins(0, 0, 0, 0)
        metrics_layout.setSpacing(14)
        self.pinboard_metric_blocks: list[QWidget] = []
        for index, (title, value_label) in enumerate(
            (
                ("当前截图", self.pinboard_screenshot_metric_label),
                ("翻译图", self.pinboard_translated_metric_label),
                ("贴图窗口", self.pinboard_pin_count_metric_label),
                ("最近请求", self.pinboard_request_metric_label),
            )
        ):
            metrics_layout.addWidget(self._build_metric_block(title, value_label, index))

        self.pinboard_metrics_card = QWidget()
        self.pinboard_metrics_card.setObjectName("FeatureCard")
        self.pinboard_metrics_card.setProperty("variant", "metricsShell")
        self.pinboard_metrics_card.setLayout(metrics_layout)
        return self.pinboard_metrics_card

    def _build_metric_block(
        self,
        title: str,
        value_label: QLabel,
        index: int = 0,
    ) -> QWidget:
        title_label = QLabel(title)
        title_label.setObjectName("CardTitle")
        value_label.setObjectName("MetricValue")
        value_label.setWordWrap(True)

        layout = QVBoxLayout()
        layout.setContentsMargins(14, 13, 14, 13)
        layout.setSpacing(5)
        layout.addWidget(title_label)
        layout.addWidget(value_label)
        layout.addStretch()

        block = QWidget()
        block.setObjectName("MetricBlock")
        block.setProperty("tone", ["blue", "green", "neutral", "peach"][index])
        block.setMinimumHeight(104)
        block.setLayout(layout)
        self.pinboard_metric_blocks.append(block)
        return block

    def _format_history_card_entry(self, entry: TranslationHistoryEntry) -> str:
        target_label = TARGET_LANGUAGE_OPTIONS.get(
            entry.target_language,
            entry.target_language,
        )
        return (
            f"{entry.created_at} · {target_label}\n"
            f"{entry.request_id} · {entry.image_width} x {entry.image_height} px · "
            f"{entry.block_count} 个文本块\n"
            f"{_format_history_diagnostics_line(entry)}\n"
            f"译文摘要：{entry.summary}"
        )

    def _update_home_recent_summary(
        self,
        entries: list[TranslationHistoryEntry],
    ) -> None:
        if not entries:
            self.home_recent_summary_label.setText(
                "还没有翻译结果。按 F1 截图，再按 F3 翻译。"
            )
            return

        latest = entries[0]
        self.home_recent_summary_label.setText(self._format_history_card_entry(latest))

    def _copy_history_text(self, entry: TranslationHistoryEntry) -> None:
        self._set_clipboard_text(entry.summary)
        self.history_copy_feedback_label.setText(f"已复制译文：{entry.request_id}")
        self.record_system_message(f"已复制译文：{entry.request_id}")

    def _copy_history_detail(self, entry: TranslationHistoryEntry) -> None:
        detail = self._format_history_card_entry(entry)
        self._set_clipboard_text(detail)
        self.history_copy_feedback_label.setText(f"已复制记录详情：{entry.request_id}")
        self.record_system_message(f"已复制记录详情：{entry.request_id}")

    def _build_support_diagnostics_text(self) -> str:
        local_config = self.config.local_server_config
        api_key_state = "已隐藏" if local_config.api_key else "未填写"
        latest_history = (
            self._format_history_card_entry(self._translation_history[0])
            if self._translation_history
            else "暂无翻译历史"
        )
        log_text = self.event_log.toPlainText().strip() or "暂无日志"
        raw_text = "\n".join(
            [
                "ScreenTrans 诊断信息",
                f"版本：{self.config.app_version}",
                f"后端地址：{self.config.backend_url}",
                f"连接状态：{self.connection_label.text()}",
                f"服务类型：{self.provider_label.text()}",
                f"真实 API：{self.real_api_label.text()}",
                f"Base URL：{self.active_base_url_label.text()}",
                f"视觉模型：{self.active_model_label.text()}",
                f"文本模型：{self.active_text_model_label.text()}",
                f"文本超时：{self.active_text_timeout_label.text()}",
                f"文本重试：{self.active_text_retry_label.text()}",
                f"服务配置：{self.provider_configured_label.text()}",
                f"API Key：{api_key_state}",
                f"目标语言：{self._current_target_language_label()}",
                f"翻译模式：{self.translation_mode_combo.currentText()}",
                f"速度策略：{self.translation_speed_combo.currentText()}",
                (
                    "热键："
                    f"截图={self.current_hotkeys().capture}，"
                    f"贴图={self.current_hotkeys().pin}，"
                    f"翻译={self.current_hotkeys().translate}"
                ),
                f"最近请求：{self.request_id_label.text()}",
                "",
                "最近翻译记录：",
                latest_history,
                "",
                "运行日志：",
                log_text,
            ]
        )
        return self._redact_support_diagnostics(raw_text)

    def _build_about_summary_text(self) -> str:
        return (
            f"ScreenTrans {self.config.app_version}\n"
            f"后端：{self.config.backend_url}\n"
            f"配置：{self.config.local_server_config_path}\n"
            f"目录：{self.config.app_folder_path}"
        )

    def _build_about_details_text(self) -> str:
        raw_text = "\n".join(
            [
                "ScreenTrans 版本信息",
                f"版本：{self.config.app_version}",
                f"后端地址：{self.config.backend_url}",
                f"目标语言：{self.current_target_language()}",
                f"翻译模式：{self.current_translation_mode()}",
                f"速度策略：{self.current_translation_speed()}",
                f"服务类型：{self.api_provider_combo.currentData()}",
                f"Base URL：{self.api_base_url_edit.text().strip() or '未填写'}",
                f"视觉模型：{self.api_model_edit.text().strip() or '未填写'}",
                f"文本模型：{self.api_text_model_edit.text().strip() or '未填写'}",
                f"配置路径：{self.config.local_server_config_path}",
                f"软件目录：{self.config.app_folder_path}",
            ]
        )
        return self._redact_support_diagnostics(raw_text)

    def _redact_support_diagnostics(self, text: str) -> str:
        api_key = self.current_api_config().api_key.strip()
        if not api_key:
            return text

        return text.replace(api_key, "[已隐藏]")

    def _set_clipboard_text(self, text: str) -> None:
        self.last_clipboard_text = text
        clipboard = QApplication.clipboard()
        for _attempt in range(3):
            clipboard.clear()
            clipboard.setText(text)
            QApplication.processEvents()
            if clipboard.text() == text:
                return

    def _clear_layout(self, layout: QVBoxLayout) -> None:
        while layout.count():
            item = layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()

    def _build_sidebar(self, close_button: QPushButton) -> QWidget:
        sidebar = QWidget()
        sidebar.setObjectName("Sidebar")
        sidebar.setFixedWidth(208)

        brand_label = QLabel("ScreenTrans")
        brand_label.setObjectName("BrandLabel")
        brand_caption = QLabel("截图翻译工作台")
        brand_caption.setObjectName("BrandCaption")

        layout = QVBoxLayout()
        layout.setContentsMargins(14, 20, 14, 14)
        layout.setSpacing(9)
        layout.addWidget(brand_label)
        layout.addWidget(brand_caption)
        layout.addSpacing(10)

        for label in ("首页", "历史记录", "截图贴图", "设置"):
            button = QPushButton(label)
            button.setCheckable(True)
            button.setProperty("nav", True)
            button.clicked.connect(
                lambda _checked=False, page=label: self._switch_page(page)
            )
            self.nav_buttons[label] = button
            layout.addWidget(button)

        layout.addStretch()
        layout.addWidget(close_button)
        sidebar.setLayout(layout)
        return sidebar

    def _switch_page(self, name: str) -> None:
        pages = {
            "首页": self.home_page,
            "历史记录": self.history_page,
            "截图贴图": self.pinboard_page,
            "设置": self.settings_page,
        }
        page = pages[name]
        self.page_stack.setCurrentWidget(page)
        for label, button in self.nav_buttons.items():
            button.setChecked(label == name)

    def _current_target_language_label(self) -> str:
        code = self.current_target_language()
        return TARGET_LANGUAGE_OPTIONS.get(code, code)

    def _refresh_home_current_state_summary(self) -> None:
        if not hasattr(self, "home_current_state_summary_label"):
            return

        connection = self.home_connection_value_label.text()
        real_api = self.home_real_api_value_label.text()
        provider = self.home_provider_value_label.text()
        language = self._current_target_language_label()

        if "检查中" in connection:
            summary = "检查中 · 正在确认后端和 API 状态。"
        elif connection == "已连接" and real_api == "是":
            summary = f"已准备好翻译 · 当前目标语言：{language}。"
        elif connection == "已连接":
            summary = f"后端已连接 · 当前接口：{provider}，请确认 API 配置。"
        else:
            summary = "后端不可用 · 请先启动服务或检查本地配置。"

        self.home_current_state_summary_label.setText(summary)

    def _set_home_shortcut_text(self, hotkeys: HotkeyMap) -> None:
        self.home_shortcut_label.setText(
            f"{hotkeys.capture} 框选截图，"
            f"{hotkeys.pin} 固定贴图，"
            f"{hotkeys.translate} 翻译当前截图。"
        )

    @staticmethod
    def _format_seconds(value: float) -> str:
        if float(value).is_integer():
            return str(int(value))
        return str(value)

    def _apply_typeless_style(self) -> None:
        self.setStyleSheet(
            """
            QMainWindow {
                background: #F2F2F1;
                font-family: "Microsoft YaHei UI", "Segoe UI";
            }
            QWidget#Sidebar {
                background: #F4F4F3;
                border-right: 1px solid #E3E3E1;
            }
            QLabel#BrandLabel {
                color: #111111;
                font-size: 21px;
                font-weight: 800;
                padding: 8px 6px 0 6px;
            }
            QLabel#BrandCaption {
                color: #777777;
                font-size: 12px;
                padding: 0 6px 8px 6px;
            }
            QPushButton[nav="true"] {
                background: transparent;
                border: 0;
                border-radius: 8px;
                color: #333333;
                font-size: 14px;
                min-height: 38px;
                padding: 0 14px;
                text-align: left;
            }
            QPushButton[nav="true"]:checked {
                background: #E8E8E7;
                color: #111111;
                font-weight: 800;
                border: 1px solid #E8E8E7;
            }
            QPushButton[nav="true"]:hover {
                background: #ECECEB;
            }
            QWidget#ContentPage {
                background: #F1F1EF;
            }
            QWidget#WorkspaceSurface {
                background: #FFFFFF;
                border: 1px solid #E4E2DE;
                border-radius: 18px;
            }
            QWidget#PageSurface {
                background: #FFFFFF;
                border: 1px solid #E4E2DE;
                border-radius: 18px;
            }
            QWidget#HeroPanel {
                background: transparent;
                border: 0;
            }
            QWidget#HeroStatusCard {
                background: #FFFFFF;
                border: 1px solid #E5E5E3;
                border-radius: 8px;
                min-width: 260px;
            }
            QWidget#OverviewPanel,
            QWidget#StatusGrid,
            QWidget#CommandStrip {
                background: transparent;
            }
            QScrollArea#SettingsScroll, QScrollArea#HistoryScroll {
                border: 0;
                background: transparent;
            }
            QWidget#SettingsScrollViewport,
            QWidget#HistoryScrollViewport,
            QWidget#HistoryList {
                background: transparent;
            }
            QLabel#HomeTitle, QLabel#PageTitle {
                color: #111111;
                font-size: 30px;
                font-weight: 900;
            }
            QLabel#HomeSubtitle, QLabel#PageDescription {
                color: #555555;
                font-size: 14px;
            }
            QLabel#HeroDescription {
                color: #5F5F5B;
                font-size: 14px;
                line-height: 145%;
            }
            QLabel#HeroEyebrow {
                color: #777777;
                font-size: 12px;
                font-weight: 700;
            }
            QLabel#HomeStatusPill {
                background: #111111;
                border: 1px solid #111111;
                border-radius: 17px;
                color: #FFFFFF;
                font-size: 13px;
                font-weight: 800;
                min-height: 34px;
                padding: 0 16px;
            }
            QWidget#StatusCard {
                background: #FBFBFA;
                border: 1px solid #E8E5E0;
                border-radius: 14px;
            }
            QWidget#FeatureCard {
                background: #FFFFFF;
                border: 1px solid #E5E5E3;
                border-radius: 14px;
            }
            QWidget#FeatureCard[variant="focusMetric"] {
                background: #FAFAF9;
                border: 1px solid #E5E5E3;
            }
            QWidget#FeatureCard[variant="commandShell"] {
                background: transparent;
                border: 0;
            }
            QWidget#FeatureCard[variant="recentCard"],
            QWidget#FeatureCard[variant="activityLog"],
            QWidget#FeatureCard[variant="toolbarCard"] {
                background: #FFFFFF;
                border: 1px solid #E5E5E3;
                border-radius: 14px;
            }
            QWidget#FeatureCard[variant="metricsShell"] {
                background: transparent;
                border: 0;
            }
            QWidget#EmptyStateCard {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #F7FBFF, stop:1 #F4F2EF);
                border: 1px solid #E3E0DA;
                border-radius: 16px;
                min-height: 92px;
            }
            QWidget#HistoryCard {
                background: #FFFFFF;
                border: 1px solid #E6E3DE;
                border-radius: 16px;
            }
            QWidget#PinboardActionCard,
            QWidget#SettingsHelperCard {
                background: #FBFBFA;
                border: 1px solid #E6E3DE;
                border-radius: 16px;
            }
            QWidget#MetricBlock {
                background: #FBFBFA;
                border: 1px solid #E6E3DE;
                border-radius: 16px;
            }
            QWidget#MetricBlock[tone="blue"] {
                background: #EEF9FF;
                border-color: #DCECF5;
            }
            QWidget#MetricBlock[tone="green"] {
                background: #F0FAF4;
                border-color: #DDEDE3;
            }
            QWidget#MetricBlock[tone="neutral"] {
                background: #F8F8F6;
                border-color: #E6E3DE;
            }
            QWidget#MetricBlock[tone="peach"] {
                background: #FFF4EA;
                border-color: #F0E0D3;
            }
            QWidget#CommandCardCapture {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #EAFBFF, stop:0.58 #EAF6FF, stop:1 #DCEEFF);
                border: 1px solid #D8EAF3;
                border-radius: 18px;
                min-height: 136px;
            }
            QWidget#CommandCardPin {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #F0F8FF, stop:0.55 #F7FBFF, stop:1 #EEF1F6);
                border: 1px solid #DEE7EF;
                border-radius: 18px;
                min-height: 136px;
            }
            QWidget#CommandCardTranslate {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #FFF4E6, stop:0.58 #FFF0EA, stop:1 #FFE5E4);
                border: 1px solid #F0DEDA;
                border-radius: 18px;
                min-height: 136px;
            }
            QLabel#CardTitle {
                color: #777777;
                font-size: 12px;
                font-weight: 800;
            }
            QLabel#CardValue {
                color: #111111;
                font-size: 16px;
                font-weight: 900;
            }
            QLabel#ActionTitle {
                color: #111111;
                font-size: 16px;
                font-weight: 900;
            }
            QLabel#CommandIcon {
                background: #111111;
                color: #FFFFFF;
                border-radius: 11px;
                min-width: 40px;
                max-width: 40px;
                min-height: 40px;
                max-height: 40px;
                font-size: 18px;
                font-weight: 900;
                padding: 0;
            }
            QLabel#CommandShortcut {
                background: rgba(255, 255, 255, 0.68);
                border: 1px solid rgba(17, 17, 17, 0.08);
                border-radius: 13px;
                color: #40403D;
                font-size: 12px;
                font-weight: 900;
                min-height: 26px;
                padding: 0 10px;
            }
            QLabel#RecentSummary, QLabel#HistorySummary {
                color: #222222;
                font-size: 13px;
            }
            QLabel#StateSummary, QLabel#ActionHint, QLabel#CopyFeedback,
            QLabel#StatusMessage {
                color: #555555;
                font-size: 13px;
            }
            QLabel#MetricValue {
                color: #111111;
                font-size: 16px;
                font-weight: 900;
            }
            QGroupBox, QGroupBox#SectionGroup {
                border: 1px solid #E5E5E3;
                border-radius: 14px;
                margin-top: 16px;
                padding: 20px 18px 18px 18px;
                background: #FFFFFF;
                color: #111111;
                font-weight: 800;
            }
            QGroupBox#SectionGroup[settingSection="true"] {
                background: #FBFBFA;
                border-color: #E6E3DE;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                left: 10px;
                padding: 0 5px;
                color: #555555;
            }
            QPushButton {
                border: 1px solid #D9D9D7;
                border-radius: 8px;
                min-height: 34px;
                padding: 0 13px;
                background: #FFFFFF;
                color: #111111;
                font-weight: 700;
            }
            QPushButton:hover {
                background: #F3F3F2;
                border-color: #CFCFCD;
            }
            QPushButton[commandButton="true"] {
                background: #FFFFFF;
                border: 1px solid #E0E0DE;
                border-radius: 16px;
                color: #111111;
                min-height: 32px;
                padding: 0 14px;
                font-weight: 800;
            }
            QPushButton[commandButton="true"]:hover {
                background: #F8F8F7;
                border-color: #D4D4D2;
            }
            QPushButton[primary="true"] {
                background: #111111;
                border-color: #111111;
                color: #FFFFFF;
                font-weight: 800;
            }
            QPushButton[primary="true"]:hover {
                background: #2B2B2B;
                border-color: #2B2B2B;
            }
            QPushButton:disabled {
                color: #9CA3AF;
                background: #F9FAFB;
            }
            QLineEdit, QComboBox, QTextEdit {
                border: 1px solid #D9D9D7;
                border-radius: 8px;
                min-height: 30px;
                padding: 4px 8px;
                background: #FFFFFF;
                color: #111111;
                selection-background-color: #DCEBFF;
            }
            QTextEdit#EventLog {
                background: #FAFAF9;
                border: 1px solid #E5E5E3;
                border-radius: 8px;
                min-height: 72px;
            }
            """
        )


def create_tray_menu(
    app: QApplication,
    window: ClientMainWindow,
    parent: object | None = None,
) -> QMenu:
    menu = QMenu()
    action_parent = parent if parent is not None else window

    def show_window() -> None:
        window.showNormal()
        window.raise_()
        window.activateWindow()

    def show_page(page_name: str) -> None:
        show_window()
        window._switch_page(page_name)

    show_action = QAction("显示", action_parent)
    show_action.triggered.connect(show_window)
    capture_action = QAction("截图 (F1)", action_parent)
    capture_action.triggered.connect(window.capture_requested.emit)
    pin_action = QAction("贴图 (F2)", action_parent)
    pin_action.triggered.connect(window.pin_latest_requested.emit)
    translate_action = QAction("翻译 (F3)", action_parent)
    translate_action.triggered.connect(window.translate_latest_requested.emit)
    cancel_translation_action = QAction("取消翻译", action_parent)
    cancel_translation_action.triggered.connect(window.cancel_translation_requested.emit)
    settings_action = QAction("设置", action_parent)
    settings_action.triggered.connect(lambda _checked=False: show_page("设置"))
    history_action = QAction("历史记录", action_parent)
    history_action.triggered.connect(lambda _checked=False: show_page("历史记录"))
    quit_action = QAction("退出", action_parent)
    quit_action.triggered.connect(app.quit)
    menu.addAction(show_action)
    menu.addSeparator()
    menu.addAction(capture_action)
    menu.addAction(pin_action)
    menu.addAction(translate_action)
    menu.addAction(cancel_translation_action)
    menu.addSeparator()
    menu.addAction(settings_action)
    menu.addAction(history_action)
    menu.addSeparator()
    menu.addAction(quit_action)
    return menu


def create_tray_icon(
    app: QApplication, window: ClientMainWindow, icon: QIcon | None = None
) -> QSystemTrayIcon | None:
    if not QSystemTrayIcon.isSystemTrayAvailable():
        return None

    tray = QSystemTrayIcon(window)
    icon = icon or load_screentrans_icon()
    if icon.isNull():
        icon = app.style().standardIcon(QStyle.StandardPixmap.SP_ComputerIcon)

    window.setWindowIcon(icon)
    tray.setIcon(icon)
    tray.setToolTip("ScreenTrans")

    menu = create_tray_menu(app, window, tray)
    tray.setContextMenu(menu)

    def handle_tray_activated(reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason in (
            QSystemTrayIcon.ActivationReason.Trigger,
            QSystemTrayIcon.ActivationReason.DoubleClick,
        ):
            window.showNormal()
            window.raise_()
            window.activateWindow()

    tray.activated.connect(handle_tray_activated)
    return tray


def _format_translation_history_entry(entry: TranslationHistoryEntry) -> str:
    summary = entry.summary.replace("\n", " ").strip()
    return (
        f"{entry.created_at} | {entry.target_language} | {entry.request_id} | "
        f"{entry.image_width} x {entry.image_height} | "
        f"{entry.block_count} 个文本块 | "
        f"{_format_history_diagnostics_line(entry)} | {summary}"
    )


def _format_history_diagnostics_line(entry: TranslationHistoryEntry) -> str:
    parts: list[str] = []
    if entry.translation_mode:
        parts.append(f"模式={_format_history_translation_mode(entry.translation_mode)}")
    if entry.provider:
        parts.append(f"provider={entry.provider}")
    if entry.model:
        parts.append(f"模型={entry.model}")
    if entry.total_ms is not None:
        parts.append(f"耗时={_format_history_duration(entry.total_ms)}")
    return " · ".join(parts) if parts else "暂无诊断信息"


def _format_history_translation_mode(translation_mode: str) -> str:
    if translation_mode == "ocr_text":
        return "OCR 快速模式"
    if translation_mode == "vision":
        return "视觉模型模式"
    if translation_mode == "auto":
        return "自动选择模式"
    return translation_mode


def _format_history_duration(total_ms: int) -> str:
    if total_ms < 1000:
        return f"{total_ms} ms"
    return f"{total_ms / 1000:.1f} s"
