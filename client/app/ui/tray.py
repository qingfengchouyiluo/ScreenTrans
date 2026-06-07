from __future__ import annotations

from datetime import datetime

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QAction
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QFormLayout,
    QLabel,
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


class ClientMainWindow(QMainWindow):
    target_language_changed = Signal(str)

    def __init__(self, config: ClientConfig) -> None:
        super().__init__()
        self.config = config
        self.setWindowTitle(config.app_name)
        self.setMinimumSize(500, 320)

        self.status_label = QLabel("Ready.")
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

        self.backend_label = QLabel(f"Backend: {config.backend_url}")
        self.connection_label = QLabel("Connection: checking...")
        self.provider_label = QLabel("Provider: checking...")
        self.request_id_label = QLabel("Request ID: none")

        settings_layout = QFormLayout()
        settings_layout.addRow("Target language", self.target_language_combo)
        settings_layout.addRow("Backend", self.backend_label)
        settings_layout.addRow("Connection", self.connection_label)
        settings_layout.addRow("Provider", self.provider_label)
        settings_layout.addRow("Request ID", self.request_id_label)

        self.event_log = QTextEdit()
        self.event_log.setReadOnly(True)
        self.event_log.setMinimumHeight(96)

        close_button = QPushButton("Hide")
        close_button.clicked.connect(self.hide)

        layout = QVBoxLayout()
        layout.addWidget(self.status_label)
        layout.addLayout(settings_layout)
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
        self.provider_label.setText(f"Provider: {provider}")

    def set_backend_connected(self, provider: str) -> None:
        self.connection_label.setText("Connection: connected")
        self.set_backend_provider(provider)

    def set_backend_unavailable(self) -> None:
        self.connection_label.setText("Connection: unavailable")
        self.set_backend_provider("unavailable")

    def set_last_request_id(self, request_id: str) -> None:
        self.request_id_label.setText(f"Request ID: {request_id}")

    def record_system_message(self, message: str) -> None:
        timestamp = datetime.now().strftime("%H:%M:%S")
        self.event_log.append(f"[{timestamp}] {message}")

    def _target_language_index_changed(self, _index: int) -> None:
        self.target_language_changed.emit(self.current_target_language())


def create_tray_icon(
    app: QApplication, window: ClientMainWindow
) -> QSystemTrayIcon | None:
    if not QSystemTrayIcon.isSystemTrayAvailable():
        return None

    tray = QSystemTrayIcon(window)
    icon = app.style().standardIcon(QStyle.StandardPixmap.SP_ComputerIcon)
    tray.setIcon(icon)
    tray.setToolTip(window.config.app_name)

    menu = QMenu()
    show_action = QAction("Show", tray)
    show_action.triggered.connect(window.show)
    quit_action = QAction("Quit", tray)
    quit_action.triggered.connect(app.quit)
    menu.addAction(show_action)
    menu.addSeparator()
    menu.addAction(quit_action)
    tray.setContextMenu(menu)
    return tray
