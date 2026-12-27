"""
Entry point for JusiX Downloader.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from PyQt6.QtCore import QTimer, qInstallMessageHandler, QtMsgType
from PyQt6.QtWidgets import QApplication
from PyQt6.QtGui import QIcon

from core.config_manager import ConfigManager
from core.updater import CURRENT_VERSION
from gui.main_window import MainWindow
from gui.tray_icon import TrayIcon
import utils.i18n as i18n
from utils.helpers import get_resource_path, apply_theme


def _qt_message_handler(msg_type: QtMsgType, _context, message: str) -> None:
    """Suppress noisy Qt SSL warnings; forward everything else to stderr."""
    if "QSslSocket" in message or "device not open" in message:
        return
    print(message, file=sys.stderr)


def main() -> None:
    qInstallMessageHandler(_qt_message_handler)
    app = QApplication(sys.argv)
    app.setApplicationName("JusiX Downloader")
    app.setApplicationVersion(CURRENT_VERSION)
    app.setOrganizationName("JusiX")
    app.setWindowIcon(QIcon(get_resource_path("images/icon.png")))
    app.setQuitOnLastWindowClosed(False)

    config = ConfigManager()

    # Set language before building any UI
    i18n.set_language(config.get_language())

    # Apply saved theme (style + palette + optional QSS)
    apply_theme(app, config.get_theme())

    window = MainWindow(app, config)
    tray = TrayIcon(app, window, config)
    tray.show()
    window.set_tray_icon(tray)
    window.show()
    QTimer.singleShot(250, window.check_ffmpeg_on_startup)

    sys.exit(app.exec())


if __name__ == "__main__":
    main()
