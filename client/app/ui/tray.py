from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction
from PySide6.QtWidgets import (
    QApplication,
    QLabel,
    QMainWindow,
    QMenu,
    QPushButton,
    QStyle,
    QSystemTrayIcon,
    QVBoxLayout,
    QWidget,
)

from client.app.config import ClientConfig


class ClientMainWindow(QMainWindow):
    def __init__(self, config: ClientConfig) -> None:
        super().__init__()
        self.config = config
        self.setWindowTitle(config.app_name)
        self.setMinimumSize(420, 220)

        status_label = QLabel(
            "Stage 1 skeleton is running.\n"
            f"Backend: {config.backend_url}\n"
            f"Target language: {config.target_language}"
        )
        status_label.setAlignment(Qt.AlignmentFlag.AlignCenter)

        close_button = QPushButton("Hide")
        close_button.clicked.connect(self.hide)

        layout = QVBoxLayout()
        layout.addWidget(status_label)
        layout.addWidget(close_button)

        central = QWidget()
        central.setLayout(layout)
        self.setCentralWidget(central)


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

