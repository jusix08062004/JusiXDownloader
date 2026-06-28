from PyQt6.QtWidgets import QSystemTrayIcon, QMenu, QApplication
from PyQt6.QtGui import QIcon, QAction
from PyQt6.QtCore import pyqtSignal

from utils.helpers import get_resource_path
from utils.i18n import t
from core.config_manager import ConfigManager


class TrayIcon(QSystemTrayIcon):
    """
    System-tray icon with context menu.

    Signals
    -------
    exit_requested  — user chose Quit from the context menu
    pause_requested — user chose Cancel download
    """

    exit_requested  = pyqtSignal()
    pause_requested = pyqtSignal()

    def __init__(self, app: QApplication, window, config: ConfigManager) -> None:
        super().__init__(QIcon(get_resource_path("images/icon.png")), app)
        self._window = window
        self._config = config
        self._downloading = False
        self._build_menu()
        self.activated.connect(self._on_activated)
        self.setToolTip("JusiX Downloader")

    # ------------------------------------------------------------------
    # Menu
    # ------------------------------------------------------------------

    def _build_menu(self) -> None:
        menu = QMenu()

        action_show = QAction(t("tray_restore"), self)
        action_show.triggered.connect(self._restore_window)
        menu.addAction(action_show)

        self._action_pause = QAction(t("tray_cancel_dl"), self)
        self._action_pause.triggered.connect(self.pause_requested)
        self._action_pause.setEnabled(self._downloading)
        menu.addAction(self._action_pause)

        menu.addSeparator()

        action_exit = QAction(t("tray_exit"), self)
        action_exit.triggered.connect(self.exit_requested)
        menu.addAction(action_exit)

        self.setContextMenu(menu)

    def retranslate(self) -> None:
        """Rebuild the context menu in the currently active language."""
        self._build_menu()

    # ------------------------------------------------------------------
    # Slots
    # ------------------------------------------------------------------

    def _restore_window(self) -> None:
        self._window.showNormal()
        self._window.raise_()
        self._window.activateWindow()

    def _on_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason == QSystemTrayIcon.ActivationReason.DoubleClick:
            self._restore_window()

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def set_downloading(self, active: bool) -> None:
        self._downloading = active
        self._action_pause.setEnabled(active)

    def notify_download_complete(self, title: str) -> None:
        if self._config.get_show_notifications() and self.isSystemTrayAvailable():
            self.showMessage(
                "JusiX Downloader",
                t("tray_done_msg", title),
                QSystemTrayIcon.MessageIcon.Information,
                4000,
            )

    def notify_minimized(self) -> None:
        if self.isSystemTrayAvailable():
            self.showMessage(
                "JusiX Downloader",
                t("tray_hidden_msg"),
                QSystemTrayIcon.MessageIcon.Information,
                3000,
            )
