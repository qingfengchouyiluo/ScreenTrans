from __future__ import annotations

from datetime import datetime
from pathlib import Path
import sys

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QAction, QIcon
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMenu,
    QPushButton,
    QTextEdit,
    QStyle,
    QSystemTrayIcon,
    QVBoxLayout,
    QWidget,
)

from client.app.config import ClientConfig, TARGET_LANGUAGE_OPTIONS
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


class ClientMainWindow(QMainWindow):
    target_language_changed = Signal(str)
    api_config_save_requested = Signal(object)
    hotkeys_save_requested = Signal(object)
    backend_test_requested = Signal()
    readme_open_requested = Signal(object)

    def __init__(self, config: ClientConfig) -> None:
        super().__init__()
        self.config = config
        self.setWindowTitle("ScreenTrans")
        self.setMinimumSize(620, 560)

        self.status_label = QLabel("就绪。")
        self.status_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setup_status_label = QLabel("正在检查后端和 API 配置...")
        self.setup_status_label.setWordWrap(True)
        self.setup_status_label.setAlignment(Qt.AlignmentFlag.AlignLeft)

        self.target_language_combo = QComboBox()
        for code, label in TARGET_LANGUAGE_OPTIONS.items():
            self.target_language_combo.addItem(f"{label} ({code})", code)

        selected_index = self.target_language_combo.findData(config.target_language)
        if selected_index >= 0:
            self.target_language_combo.setCurrentIndex(selected_index)
        self.target_language_combo.currentIndexChanged.connect(
            self._target_language_index_changed
        )

        self.backend_label = QLabel(config.backend_url)
        self.connection_label = QLabel("检查中...")
        self.provider_label = QLabel("检查中...")
        self.real_api_label = QLabel("检查中...")
        self.active_base_url_label = QLabel("检查中...")
        self.active_model_label = QLabel("检查中...")
        self.provider_configured_label = QLabel("检查中...")
        self.request_id_label = QLabel("无")

        settings_layout = QFormLayout()
        settings_layout.addRow("目标语言", self.target_language_combo)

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
        hotkey_buttons_layout.addWidget(self.save_hotkeys_button)
        hotkey_buttons_layout.addWidget(self.restore_default_hotkeys_button)

        hotkey_layout = QFormLayout()
        hotkey_layout.addRow("截图", self.capture_hotkey_combo)
        hotkey_layout.addRow("贴图", self.pin_hotkey_combo)
        hotkey_layout.addRow("翻译", self.translate_hotkey_combo)
        hotkey_layout.addRow("", hotkey_buttons_layout)
        hotkey_group = QGroupBox("热键设置")
        hotkey_group.setLayout(hotkey_layout)

        self.api_provider_combo = QComboBox()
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
        self.api_base_url_edit.setPlaceholderText("http://127.0.0.1:8317/v1")
        self.api_key_edit = QLineEdit(config.local_server_config.api_key)
        self.api_key_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.api_key_edit.setPlaceholderText("API Key")
        self.api_model_edit = QLineEdit(config.local_server_config.model)
        self.api_model_edit.setPlaceholderText("视觉模型名称")
        self.show_api_key_checkbox = QCheckBox("显示 API Key")
        self.show_api_key_checkbox.toggled.connect(self._show_api_key_toggled)
        self.save_api_config_button = QPushButton("保存 API 配置")
        self.save_api_config_button.clicked.connect(self._save_api_config_clicked)
        self.test_backend_button = QPushButton("测试后端")
        self.test_backend_button.clicked.connect(self.backend_test_requested.emit)
        self.copy_config_path_button = QPushButton("复制配置路径")
        self.copy_config_path_button.clicked.connect(self._copy_config_path_clicked)
        self.open_readme_button = QPushButton("打开使用说明")
        self.open_readme_button.clicked.connect(self._open_readme_clicked)

        api_buttons_layout = QHBoxLayout()
        api_buttons_layout.addWidget(self.save_api_config_button)
        api_buttons_layout.addWidget(self.test_backend_button)

        api_layout = QFormLayout()
        api_layout.addRow("服务类型", self.api_provider_combo)
        api_layout.addRow("Base URL", self.api_base_url_edit)
        api_layout.addRow("API Key", self.api_key_edit)
        api_layout.addRow("", self.show_api_key_checkbox)
        api_layout.addRow("模型名称", self.api_model_edit)
        api_layout.addRow("", api_buttons_layout)
        api_group = QGroupBox("API 配置")
        api_group.setLayout(api_layout)

        self.first_use_help_label = QLabel(
            "首次使用时，请先选择 OpenAI 兼容服务，然后填写：\n"
            "Base URL：你的本地反代或中转站地址，例如 http://127.0.0.1:8317/v1。\n"
            "API Key：你的反代或中转站提供的 Key，软件不会做格式校验。\n"
            "模型名称：接口里实际可用的视觉模型名称。\n"
            "保存后请重启后端或重新运行 Start ScreenTrans.bat。"
        )
        self.first_use_help_label.setWordWrap(True)
        help_buttons_layout = QHBoxLayout()
        help_buttons_layout.addWidget(self.copy_config_path_button)
        help_buttons_layout.addWidget(self.open_readme_button)
        help_layout = QVBoxLayout()
        help_layout.addWidget(self.first_use_help_label)
        help_layout.addLayout(help_buttons_layout)
        help_group = QGroupBox("首次使用提示")
        help_group.setLayout(help_layout)

        backend_status_layout = QFormLayout()
        backend_status_layout.addRow("后端地址", self.backend_label)
        backend_status_layout.addRow("连接状态", self.connection_label)
        backend_status_layout.addRow("服务类型", self.provider_label)
        backend_status_layout.addRow("真实 API", self.real_api_label)
        backend_status_layout.addRow("当前 Base URL", self.active_base_url_label)
        backend_status_layout.addRow("当前模型", self.active_model_label)
        backend_status_layout.addRow(
            "服务配置",
            self.provider_configured_label,
        )
        backend_status_layout.addRow("请求 ID", self.request_id_label)

        self._translation_history: list[TranslationHistoryEntry] = []
        self.translation_history_view = QTextEdit()
        self.translation_history_view.setReadOnly(True)
        self.translation_history_view.setMinimumHeight(72)
        self.copy_latest_translation_button = QPushButton("复制最近译文")
        self.copy_latest_translation_button.clicked.connect(
            self._copy_latest_translation_clicked
        )
        history_layout = QVBoxLayout()
        history_layout.addWidget(self.translation_history_view)
        history_layout.addWidget(self.copy_latest_translation_button)
        history_group = QGroupBox("最近翻译记录")
        history_group.setLayout(history_layout)
        self.set_translation_history(config.translation_history)

        self.event_log = QTextEdit()
        self.event_log.setReadOnly(True)
        self.event_log.setMinimumHeight(96)

        close_button = QPushButton("隐藏")
        close_button.clicked.connect(self.hide)

        layout = QVBoxLayout()
        layout.addWidget(self.status_label)
        layout.addWidget(self.setup_status_label)
        layout.addLayout(settings_layout)
        layout.addWidget(hotkey_group)
        layout.addWidget(api_group)
        layout.addWidget(help_group)
        layout.addLayout(backend_status_layout)
        layout.addWidget(history_group)
        layout.addWidget(self.event_log)
        layout.addWidget(close_button)

        central = QWidget()
        central.setLayout(layout)
        self.setCentralWidget(central)

    def record_hotkey_action(self, action: HotkeyAction) -> None:
        message = describe_hotkey_action(action)
        self.set_status_message(message)
        self.record_system_message(message)

    def set_status_message(self, message: str) -> None:
        self.status_label.setText(message)

    def current_target_language(self) -> str:
        return str(self.target_language_combo.currentData())

    def current_hotkeys(self) -> HotkeyMap:
        return HotkeyMap(
            capture=str(self.capture_hotkey_combo.currentData()),
            pin=str(self.pin_hotkey_combo.currentData()),
            translate=str(self.translate_hotkey_combo.currentData()),
        )

    def set_backend_provider(self, provider: str) -> None:
        self.provider_label.setText(provider)

    def set_backend_connected(
        self,
        provider: str,
        real_api: bool | None = None,
        base_url: str = "",
        model: str = "",
        provider_configured: bool | None = None,
    ) -> None:
        self.connection_label.setText("已连接")
        self.set_backend_provider(provider)
        if real_api is not None:
            self.real_api_label.setText("是" if real_api else "否")
        if base_url:
            self.active_base_url_label.setText(base_url)
        else:
            self.active_base_url_label.setText("无")
        if model:
            self.active_model_label.setText(model)
        else:
            self.active_model_label.setText("无")
        if provider_configured is not None:
            configured = "完整" if provider_configured else "不完整"
            self.provider_configured_label.setText(configured)
        if real_api is not None or provider_configured is not None:
            self._set_setup_status_from_backend(
                provider=provider,
                real_api=real_api,
                provider_configured=provider_configured,
            )

    def set_backend_unavailable(self) -> None:
        self.connection_label.setText("不可用")
        self.set_backend_provider("不可用")
        self.real_api_label.setText("不可用")
        self.active_base_url_label.setText("不可用")
        self.active_model_label.setText("不可用")
        self.provider_configured_label.setText("不可用")
        self.setup_status_label.setText(
            "后端未连接。请通过 Start ScreenTrans.bat 启动软件，"
            "或先启动后端服务后再点击“测试后端”。"
        )

    def set_backend_health(self, health: BackendHealth) -> None:
        self.set_backend_connected(
            provider=health.provider,
            real_api=health.real_api,
            base_url=health.openai_compatible_base_url,
            model=health.openai_compatible_model,
            provider_configured=health.provider_configured,
        )

    def set_last_request_id(self, request_id: str) -> None:
        self.request_id_label.setText(request_id)

    def set_translation_history(
        self,
        entries: list[TranslationHistoryEntry],
    ) -> None:
        self._translation_history = list(entries[:10])
        if not self._translation_history:
            self.translation_history_view.setPlainText("暂无翻译记录。")
            self.copy_latest_translation_button.setEnabled(False)
            return

        lines = [
            _format_translation_history_entry(entry)
            for entry in self._translation_history
        ]
        self.translation_history_view.setPlainText("\n".join(lines))
        self.copy_latest_translation_button.setEnabled(True)

    def record_system_message(self, message: str) -> None:
        timestamp = datetime.now().strftime("%H:%M:%S")
        self.event_log.append(f"[{timestamp}] {message}")

    def _target_language_index_changed(self, _index: int) -> None:
        self.target_language_changed.emit(self.current_target_language())

    def _create_hotkey_combo(self, selected_hotkey: str) -> QComboBox:
        combo = QComboBox()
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
        self.hotkeys_save_requested.emit(self.current_hotkeys())

    def _restore_default_hotkeys_clicked(self) -> None:
        defaults = HotkeyMap()
        self._set_hotkey_combo_value(self.capture_hotkey_combo, defaults.capture)
        self._set_hotkey_combo_value(self.pin_hotkey_combo, defaults.pin)
        self._set_hotkey_combo_value(self.translate_hotkey_combo, defaults.translate)
        self.hotkeys_save_requested.emit(defaults)

    def current_api_config(self) -> LocalServerConfig:
        return LocalServerConfig(
            provider=str(self.api_provider_combo.currentData()),
            base_url=self.api_base_url_edit.text().strip(),
            api_key=self.api_key_edit.text().strip(),
            model=self.api_model_edit.text().strip(),
        )

    def _show_api_key_toggled(self, checked: bool) -> None:
        mode = QLineEdit.EchoMode.Normal if checked else QLineEdit.EchoMode.Password
        self.api_key_edit.setEchoMode(mode)

    def _save_api_config_clicked(self) -> None:
        self.api_config_save_requested.emit(self.current_api_config())

    def _copy_config_path_clicked(self) -> None:
        QApplication.clipboard().setText(str(self.config.local_server_config_path))
        self.record_system_message(
            f"配置路径已复制：{self.config.local_server_config_path}"
        )

    def _open_readme_clicked(self) -> None:
        self.readme_open_requested.emit(self.config.help_readme_path)

    def _copy_latest_translation_clicked(self) -> None:
        if not self._translation_history:
            return

        QApplication.clipboard().setText(self._translation_history[0].summary)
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
                "OpenAI 兼容，填写 Base URL、API Key 和模型名称，然后保存并重启后端。"
            )
            return

        if real_api and provider_configured is False:
            self.setup_status_label.setText(
                "真实 API 配置不完整。请补齐 Base URL、API Key 和模型名称，"
                "保存后重启后端或重新运行 Start ScreenTrans.bat。"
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

    menu = QMenu()
    show_action = QAction("显示", tray)
    show_action.triggered.connect(window.show)
    quit_action = QAction("退出", tray)
    quit_action.triggered.connect(app.quit)
    menu.addAction(show_action)
    menu.addSeparator()
    menu.addAction(quit_action)
    tray.setContextMenu(menu)
    return tray


def _format_translation_history_entry(entry: TranslationHistoryEntry) -> str:
    summary = entry.summary.replace("\n", " ").strip()
    return (
        f"{entry.created_at} | {entry.target_language} | {entry.request_id} | "
        f"{entry.image_width} x {entry.image_height} | "
        f"{entry.block_count} 个文本块 | {summary}"
    )
