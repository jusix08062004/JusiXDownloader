from PyQt6.QtCore import pyqtSignal
from PyQt6.QtGui import QAction, QIcon
from PyQt6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from core.config_manager import ConfigManager
from utils.helpers import get_resource_path, icon_path
from utils.i18n import t


class TrayIcon(QSystemTrayIcon):
    """
    System-tray icon with themed context menu and icons.

    Signals
    -------
    exit_requested     -- user chose Quit from the context menu
    pause_requested    -- user chose Cancel download
    settings_requested -- user chose Settings from the context menu
    """

    exit_requested = pyqtSignal()
    pause_requested = pyqtSignal()
    settings_requested = pyqtSignal()

    def __init__(self, app: QApplication, window, config: ConfigManager) -> None:
        super().__init__(QIcon(get_resource_path("images/icon.png")), app)
        self._window = window
        self._config = config
        self._downloading = False
        self._menu: QMenu | None = None
        self._build_menu()
        self.activated.connect(self._on_activated)
        self.setToolTip("JusiX Downloader")

    # ------------------------------------------------------------------
    # Menu
    # ------------------------------------------------------------------

    def _build_menu(self) -> None:
        theme = self._config.get_theme()
        menu = QMenu()

        action_show = QAction(
            QIcon(icon_path("restore", theme)), t("tray_restore"), menu
        )
        action_show.triggered.connect(self._restore_window)
        menu.addAction(action_show)

        self._action_pause = QAction(
            QIcon(icon_path("cancel", theme)), t("tray_cancel_dl"), menu
        )
        self._action_pause.triggered.connect(self.pause_requested)
        self._action_pause.setEnabled(self._downloading)
        menu.addAction(self._action_pause)

        action_settings = QAction(
            QIcon(icon_path("settings", theme)), t("menu_settings"), menu
        )
        action_settings.triggered.connect(self._open_settings)
        menu.addAction(action_settings)

        menu.addSeparator()

        action_exit = QAction(
            QIcon(icon_path("exit", theme)), t("tray_exit"), menu
        )
        action_exit.triggered.connect(self.exit_requested)
        menu.addAction(action_exit)

        old_menu = self._menu
        self._menu = menu
        self.setContextMenu(menu)
        if old_menu is not None:
            old_menu.deleteLater()

    def retranslate(self) -> None:
        """Rebuild the context menu in the currently active language."""
        self._build_menu()

    def refresh_theme(self) -> None:
        """Rebuild the context menu so icons match the active theme."""
        self._build_menu()

    # ------------------------------------------------------------------
    # Slots
    # ------------------------------------------------------------------

    def _restore_window(self) -> None:
        self._window.showNormal()
        self._window.raise_()
        self._window.activateWindow()

    def _open_settings(self) -> None:
        self._restore_window()
        self.settings_requested.emit()

    def _on_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason in (
            QSystemTrayIcon.ActivationReason.DoubleClick,
            QSystemTrayIcon.ActivationReason.Trigger,
        ):
            self._restore_window()

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def set_downloading(self, active: bool) -> None:
        self._downloading = active
        self._action_pause.setEnabled(active)
        if not active:
            self.setToolTip("JusiX Downloader")

    def set_progress(self, percent: float) -> None:
        if self._downloading and percent >= 0:
            self.setToolTip(f"JusiX Downloader — {int(percent)}%")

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
