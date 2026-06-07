from __future__ import annotations

from datetime import datetime

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction
from PySide6.QtWidgets import (
    QApplication,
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

from client.app.config import ClientConfig
from client.app.hotkeys import HotkeyAction, describe_hotkey_action


class ClientMainWindow(QMainWindow):
    def __init__(self, config: ClientConfig) -> None:
        super().__init__()
        self.config = config
        self.setWindowTitle(config.app_name)
        self.setMinimumSize(420, 220)

        self.status_label = QLabel(
            "Stage 3 manual screenshot selection is running.\n"
            f"Backend: {config.backend_url}\n"
            f"Target language: {config.target_language}"
        )
        self.status_label.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.event_log = QTextEdit()
        self.event_log.setReadOnly(True)
        self.event_log.setMinimumHeight(96)

        close_button = QPushButton("Hide")
        close_button.clicked.connect(self.hide)

        layout = QVBoxLayout()
        layout.addWidget(self.status_label)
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

    def record_system_message(self, message: str) -> None:
        timestamp = datetime.now().strftime("%H:%M:%S")
        self.event_log.append(f"[{timestamp}] {message}")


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
