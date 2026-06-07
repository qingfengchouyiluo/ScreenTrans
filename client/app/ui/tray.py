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
from client.app.hotkeys import HotkeyAction, describe_hotkey_action
from client.app.translation.client import BackendHealth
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
    backend_test_requested = Signal()

    def __init__(self, config: ClientConfig) -> None:
        super().__init__()
        self.config = config
        self.setWindowTitle("ScreenTrans")
        self.setMinimumSize(620, 560)

        self.status_label = QLabel("就绪。")
        self.status_label.setAlignment(Qt.AlignmentFlag.AlignCenter)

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

        self.event_log = QTextEdit()
        self.event_log.setReadOnly(True)
        self.event_log.setMinimumHeight(96)

        close_button = QPushButton("隐藏")
        close_button.clicked.connect(self.hide)

        layout = QVBoxLayout()
        layout.addWidget(self.status_label)
        layout.addLayout(settings_layout)
        layout.addWidget(api_group)
        layout.addLayout(backend_status_layout)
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

    def set_backend_unavailable(self) -> None:
        self.connection_label.setText("不可用")
        self.set_backend_provider("不可用")
        self.real_api_label.setText("不可用")
        self.active_base_url_label.setText("不可用")
        self.active_model_label.setText("不可用")
        self.provider_configured_label.setText("不可用")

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

    def record_system_message(self, message: str) -> None:
        timestamp = datetime.now().strftime("%H:%M:%S")
        self.event_log.append(f"[{timestamp}] {message}")

    def _target_language_index_changed(self, _index: int) -> None:
        self.target_language_changed.emit(self.current_target_language())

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
