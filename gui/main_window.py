from typing import Optional

from PyQt6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QTextEdit, QPushButton, QComboBox,
    QProgressBar, QMessageBox, QDialog, QFileDialog, QSizePolicy,
)
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QPixmap, QCursor, QIcon, QAction

from core.downloader import DownloadThread
from core.config_manager import ConfigManager
from core.updater import Updater, CURRENT_VERSION
from gui.settings_dialog import SettingsDialog
from utils.format_parser import FormatParser
from utils.helpers import get_resource_path, icon_path, is_dark_theme
from utils.i18n import t

# ---------------------------------------------------------------------------
# Static format presets: (internal_key, yt-dlp format string)
# Keys also serve as i18n lookup keys for display names.
# ---------------------------------------------------------------------------
FORMAT_PRESETS: list[tuple[str, str]] = [
    ("preset_best_mp4",    "bestvideo[ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best"),
    ("preset_best_mkv",    "bestvideo+bestaudio/best"),
    ("preset_144p",        "bestvideo[height<=144][ext=mp4]+bestaudio[ext=m4a]/best[height<=144][ext=mp4]/best"),
    ("preset_360p",        "bestvideo[height<=360][ext=mp4]+bestaudio[ext=m4a]/best[height<=360][ext=mp4]/best"),
    ("preset_480p",        "bestvideo[height<=480][ext=mp4]+bestaudio[ext=m4a]/best[height<=480][ext=mp4]/best"),
    ("preset_720p",        "bestvideo[height<=720][ext=mp4]+bestaudio[ext=m4a]/best[height<=720][ext=mp4]/best"),
    ("preset_1080p",       "bestvideo[height<=1080][ext=mp4]+bestaudio[ext=m4a]/best[height<=1080][ext=mp4]/best"),
    ("preset_2k",          "bestvideo[height<=1440][ext=mp4]+bestaudio[ext=m4a]/best[height<=1440][ext=mp4]/best"),
    ("preset_4k",          "bestvideo[height<=2160][ext=mp4]+bestaudio[ext=m4a]/best[height<=2160][ext=mp4]/best"),
    ("preset_8k",          "bestvideo[height<=4320][ext=mp4]+bestaudio[ext=m4a]/best[height<=4320][ext=mp4]/best"),
    ("preset_h264",        "bestvideo[vcodec^=avc1]+bestaudio[acodec^=mp4a]/best[ext=mp4]"),
    ("preset_av1",         "bestvideo[vcodec^=av01]+bestaudio/best"),
    ("preset_video_best",  "bestvideo[ext=mp4]/bestvideo"),
    ("preset_video_1080p", "bestvideo[height<=1080]"),
    ("preset_audio_best",  "bestaudio[ext=m4a]/bestaudio"),
    ("preset_audio_m4a",   "bestaudio[ext=m4a]"),
    ("preset_audio_mp3",   "bestaudio[ext=mp3]/bestaudio"),
    ("preset_audio_opus",  "bestaudio[acodec=opus]/bestaudio"),
]

# Fast lookup: internal key → yt-dlp format string
_FORMAT_STRINGS: dict[str, str] = {k: v for k, v in FORMAT_PRESETS}

# Migrate old Russian display labels (saved in config before this change) → internal keys
_LEGACY_FORMAT_KEYS: dict[str, str] = {
    "Лучшее качество (MP4)":        "preset_best_mp4",
    "Лучшее качество (MKV)":        "preset_best_mkv",
    "MP4 144p (Минимум)":           "preset_144p",
    "MP4 360p":                      "preset_360p",
    "MP4 480p":                      "preset_480p",
    "MP4 720p":                      "preset_720p",
    "MP4 1080p":                     "preset_1080p",
    "MP4 2K (1440p)":               "preset_2k",
    "MP4 4K (2160p)":               "preset_4k",
    "MP4 8K (4320p)":               "preset_8k",
    "Макс. совместимость (H.264)":  "preset_h264",
    "Макс. сжатие (AV1)":          "preset_av1",
    "Только видео (Лучшее)":        "preset_video_best",
    "Только видео (1080p)":         "preset_video_1080p",
    "Только аудио (Лучшее)":        "preset_audio_best",
    "Только аудио (M4A)":           "preset_audio_m4a",
    "Только аудио (MP3)":           "preset_audio_mp3",
    "Только аудио (OGG/Opus)":      "preset_audio_opus",
}

_THUMB_W = 192
_THUMB_H = 108


class MainWindow(QMainWindow):
    """
    Main application window.
    All logic runs in background threads; this class only wires signals/slots.
    """

    def __init__(self, app, config: ConfigManager) -> None:
        super().__init__()
        self._app = app
        self._config = config
        self._thread: Optional[DownloadThread] = None
        self._parse_thread: Optional[FormatParser] = None
        self._tray = None
        self._last_title: str = ""
        self._last_duration_str: str = ""
        self._parsed_format_map: dict[str, str] = {}
        self._using_parsed: bool = False
        self._quitting: bool = False

        self._init_ui()
        self._restore_saved_state()

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def set_tray_icon(self, tray) -> None:
        self._tray = tray
        tray.exit_requested.connect(self._force_quit)
        tray.pause_requested.connect(self._cancel_download)

    def refresh_icons(self) -> None:
        """Swap menu-action icons to the correct variant for the active theme."""
        theme = self._config.get_theme()
        self._settings_action.setIcon(QIcon(icon_path("settings", theme)))
        self._exit_action.setIcon(QIcon(icon_path("exit",     theme)))
        self._updates_action.setIcon(QIcon(icon_path("update",  theme)))
        self._about_action.setIcon(QIcon(icon_path("about",   theme)))
        self._apply_status_bar_style()
        self._update_meta_label_colors()

    def retranslate_ui(self) -> None:
        """Update all UI strings after a language change."""
        self._url_label.setText(t("url_label"))
        self._url_input.setPlaceholderText(t("url_placeholder"))
        self._format_label.setText(t("format_label"))
        self._save_folder_label.setText(t("save_folder"))
        self._change_path_btn.setText(t("change"))
        self._download_btn.setText(t("download"))
        self._cancel_btn.setText(t("cancel"))

        if not self._using_parsed:
            self._populate_format_combo(keep_selection=True)
            self._parse_btn.setText(t("get_formats"))
        else:
            self._parse_btn.setText(t("update_formats"))

        if not (self._thread and self._thread.isRunning()):
            self._speed_label.setText(f"{t('speed_prefix')} —")
            self._eta_label.setText(f"{t('eta_prefix')} —")

        if self._using_parsed and self._last_duration_str:
            self._vid_duration_lbl.setText(
                f"{t('duration_prefix')} {self._last_duration_str}"
            )

        # Rebuild menu bar in new language
        self.menuBar().clear()
        self._build_menu()

        self._apply_status_bar_style()
        self._update_meta_label_colors()

        if self._tray:
            self._tray.retranslate()

    # ------------------------------------------------------------------
    # UI construction
    # ------------------------------------------------------------------

    def _init_ui(self) -> None:
        self.setWindowTitle("JusiX Downloader")
        self.resize(540, 560)
        self.setWindowIcon(QIcon(get_resource_path("images/icon.png")))

        self._build_menu()

        central = QWidget()
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(15, 10, 15, 10)
        root.setSpacing(8)

        # -- URL input ---------------------------------------------------
        self._url_label = QLabel(t("url_label"))
        root.addWidget(self._url_label)
        self._url_input = QTextEdit()
        self._url_input.setMaximumHeight(60)
        self._url_input.setPlaceholderText(t("url_placeholder"))
        self._url_input.textChanged.connect(self._on_url_changed)
        root.addWidget(self._url_input)

        # -- Video meta panel (hidden until formats are fetched) ---------
        self._meta_panel = QWidget()
        meta_row = QHBoxLayout(self._meta_panel)
        meta_row.setContentsMargins(0, 4, 0, 4)
        meta_row.setSpacing(12)

        self._thumbnail_lbl = QLabel()
        self._thumbnail_lbl.setFixedSize(_THUMB_W, _THUMB_H)
        self._thumbnail_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._thumbnail_lbl.setStyleSheet(
            "background: palette(base); border: 1px solid palette(mid); border-radius: 5px;"
        )
        meta_row.addWidget(self._thumbnail_lbl)

        info_col = QVBoxLayout()
        info_col.setSpacing(4)
        self._vid_title_lbl    = QLabel()
        self._vid_title_lbl.setWordWrap(True)
        self._vid_uploader_lbl = QLabel()
        self._vid_duration_lbl = QLabel()
        info_col.addWidget(self._vid_title_lbl)
        info_col.addWidget(self._vid_uploader_lbl)
        info_col.addWidget(self._vid_duration_lbl)
        info_col.addStretch()
        meta_row.addLayout(info_col)

        self._update_meta_label_colors()   # set initial colours correctly
        self._meta_panel.hide()
        root.addWidget(self._meta_panel)

        # -- Format selector ---------------------------------------------
        fmt_header = QHBoxLayout()
        self._format_label = QLabel(t("format_label"))
        fmt_header.addWidget(self._format_label)
        fmt_header.addStretch()
        self._parse_btn = QPushButton(t("get_formats"))
        self._parse_btn.setFixedWidth(170)
        self._parse_btn.setToolTip(t("get_formats"))
        self._parse_btn.clicked.connect(self._parse_formats)
        fmt_header.addWidget(self._parse_btn)
        root.addLayout(fmt_header)

        self._format_combo = QComboBox()
        self._populate_format_combo()
        root.addWidget(self._format_combo)

        # -- Save path ---------------------------------------------------
        self._save_folder_label = QLabel(t("save_folder"))
        root.addWidget(self._save_folder_label)
        path_row = QHBoxLayout()
        self._path_label = QLabel()
        self._path_label.setStyleSheet(
            "background: palette(base); padding: 4px; border-radius: 3px;"
        )
        self._path_label.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed
        )
        self._path_label.setMinimumHeight(26)
        path_row.addWidget(self._path_label)
        self._change_path_btn = QPushButton(t("change"))
        self._change_path_btn.setFixedWidth(110)
        self._change_path_btn.clicked.connect(self._change_save_path)
        path_row.addWidget(self._change_path_btn)
        root.addLayout(path_row)

        # -- Action buttons ----------------------------------------------
        btn_row = QHBoxLayout()
        self._download_btn = QPushButton(t("download"))
        self._download_btn.clicked.connect(self._start_download)
        btn_row.addWidget(self._download_btn)
        self._cancel_btn = QPushButton(t("cancel"))
        self._cancel_btn.clicked.connect(self._cancel_download)
        self._cancel_btn.hide()
        btn_row.addWidget(self._cancel_btn)
        root.addLayout(btn_row)

        # -- Progress bar ------------------------------------------------
        self._progress_bar = QProgressBar()
        self._progress_bar.setTextVisible(True)
        self._progress_bar.hide()
        root.addWidget(self._progress_bar)

        # -- Speed / ETA labels ------------------------------------------
        info_row = QHBoxLayout()
        self._speed_label = QLabel(f"{t('speed_prefix')} —")
        self._speed_label.setStyleSheet("font-size: 11px; color: gray;")
        self._eta_label = QLabel(f"{t('eta_prefix')} —")
        self._eta_label.setStyleSheet("font-size: 11px; color: gray;")
        info_row.addWidget(self._speed_label)
        info_row.addStretch()
        info_row.addWidget(self._eta_label)
        self._info_widget = QWidget()
        self._info_widget.setLayout(info_row)
        self._info_widget.hide()
        root.addWidget(self._info_widget)

        root.addStretch()

        # -- Status bar permanent label ----------------------------------
        self._status_lbl = QLabel()
        self._status_lbl.setIndent(4)
        self.statusBar().addWidget(self._status_lbl, 1)

    def _build_menu(self) -> None:
        menubar = self.menuBar()
        theme = self._config.get_theme()

        file_menu = menubar.addMenu(t("menu_file"))

        self._settings_action = QAction(
            QIcon(icon_path("settings", theme)), t("menu_settings"), self
        )
        self._settings_action.setShortcut("Ctrl+,")
        self._settings_action.triggered.connect(self._open_settings)
        file_menu.addAction(self._settings_action)

        file_menu.addSeparator()

        self._exit_action = QAction(
            QIcon(icon_path("exit", theme)), t("menu_exit"), self
        )
        self._exit_action.setShortcut("Ctrl+Q")
        self._exit_action.triggered.connect(self._force_quit)
        file_menu.addAction(self._exit_action)

        help_menu = menubar.addMenu(t("menu_help"))

        self._updates_action = QAction(
            QIcon(icon_path("update", theme)), t("menu_updates"), self
        )
        self._updates_action.triggered.connect(self._check_for_updates)
        help_menu.addAction(self._updates_action)

        help_menu.addSeparator()

        self._about_action = QAction(
            QIcon(icon_path("about", theme)), t("menu_about"), self
        )
        self._about_action.triggered.connect(self._show_about)
        help_menu.addAction(self._about_action)

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _populate_format_combo(self, keep_selection: bool = False) -> None:
        """Fill the combo with translated preset names (userData = internal key)."""
        current_key = self._format_combo.currentData() if keep_selection else None
        self._format_combo.clear()
        for key, _ in FORMAT_PRESETS:
            self._format_combo.addItem(t(key), key)
        if current_key:
            idx = self._format_combo.findData(current_key)
            if idx >= 0:
                self._format_combo.setCurrentIndex(idx)

    def _apply_status_bar_style(self) -> None:
        """Ensure status bar text is always readable regardless of theme."""
        dark = is_dark_theme(self._config.get_theme())
        color = "#BBBBBB" if dark else "#505050"
        self._status_lbl.setStyleSheet(f"color: {color}; font-size: 11px;")

    def _update_meta_label_colors(self) -> None:
        """Force-set label colours that palette inheritance can't guarantee."""
        dark = is_dark_theme(self._config.get_theme())
        title_color = "#E0E0E0" if dark else "#1A1A1A"
        sub_color   = "#AAAAAA" if dark else "#6B6B6B"
        self._vid_title_lbl.setStyleSheet(
            f"font-weight: bold; font-size: 12px; color: {title_color};"
        )
        self._vid_uploader_lbl.setStyleSheet(f"font-size: 11px; color: {sub_color};")
        self._vid_duration_lbl.setStyleSheet(f"font-size: 11px; color: {sub_color};")

    def _restore_saved_state(self) -> None:
        self._path_label.setText(self._config.get_download_path())
        saved_key = self._config.get_format()
        # Migrate old Russian display labels saved before the internal-key change
        saved_key = _LEGACY_FORMAT_KEYS.get(saved_key, saved_key)
        idx = self._format_combo.findData(saved_key)
        if idx >= 0:
            self._format_combo.setCurrentIndex(idx)
        self._apply_status_bar_style()
        self._status_lbl.setText(t("status_idle"))

    def _on_url_changed(self) -> None:
        if self._using_parsed:
            self._reset_to_presets()

    def _reset_to_presets(self) -> None:
        self._using_parsed = False
        self._parsed_format_map.clear()
        self._populate_format_combo()
        self._parse_btn.setText(t("get_formats"))
        self._parse_btn.setEnabled(True)
        self._meta_panel.hide()
        self._thumbnail_lbl.clear()

    # ------------------------------------------------------------------
    # Download
    # ------------------------------------------------------------------

    def _start_download(self) -> None:
        url = self._url_input.toPlainText().strip()
        if not url:
            QMessageBox.warning(self, "JusiX Downloader", t("err_no_url"))
            return

        if self._using_parsed:
            fmt_label = self._format_combo.currentText()
            fmt_str = self._parsed_format_map.get(fmt_label, "best")
        else:
            fmt_key = self._format_combo.currentData() or "preset_best_mp4"
            fmt_str = _FORMAT_STRINGS.get(fmt_key, "best")
            self._config.set_format(fmt_key)

        self._thread = DownloadThread(
            url=url,
            fmt=fmt_str,
            save_path=self._config.get_download_path(),
            speed_limit_kb=self._config.get_speed_limit_kb(),
        )
        self._thread.progress.connect(self._on_progress)
        self._thread.finished.connect(self._on_finished)
        self._thread.error.connect(self._on_error)
        self._thread.start()
        self._set_downloading_state(True)

    def _cancel_download(self) -> None:
        if self._thread and self._thread.isRunning():
            self._thread.stop()
            self._thread.wait()
        self._set_downloading_state(False)
        self._status_lbl.setText(t("status_cancelled"))

    def _on_progress(self, percent: float, msg: str, speed: str, eta: str) -> None:
        if percent >= 0:
            self._progress_bar.setValue(int(percent))
        self._status_lbl.setText(msg)
        self._speed_label.setText(
            f"{t('speed_prefix')} {speed}" if speed else f"{t('speed_prefix')} —"
        )
        self._eta_label.setText(
            f"{t('eta_prefix')} {eta}" if eta else f"{t('eta_prefix')} —"
        )

    def _on_finished(self) -> None:
        title = self._last_title or "файл"
        self._set_downloading_state(False)
        self._status_lbl.setText(t("status_done"))
        if self._tray:
            self._tray.notify_download_complete(title)
        QMessageBox.information(self, "JusiX Downloader", t("dl_done_msg", title))

    def _on_error(self, msg: str) -> None:
        self._set_downloading_state(False)
        self._status_lbl.setText(t("status_dl_error"))
        QMessageBox.critical(self, "JusiX Downloader", t("err_dl_fail", msg))

    def _set_downloading_state(self, active: bool) -> None:
        self._download_btn.setEnabled(not active)
        self._format_combo.setEnabled(not active)
        self._parse_btn.setEnabled(not active)
        self._cancel_btn.setVisible(active)
        self._progress_bar.setVisible(active)
        self._info_widget.setVisible(active)
        if not active:
            self._progress_bar.setValue(0)
            self._speed_label.setText(f"{t('speed_prefix')} —")
            self._eta_label.setText(f"{t('eta_prefix')} —")
        if self._tray:
            self._tray.set_downloading(active)

    # ------------------------------------------------------------------
    # Format parsing
    # ------------------------------------------------------------------

    def _parse_formats(self) -> None:
        url = self._url_input.toPlainText().strip()
        if not url:
            QMessageBox.warning(self, "JusiX Downloader", t("err_no_url_fmt"))
            return

        self._parse_btn.setText(t("getting"))
        self._parse_btn.setEnabled(False)
        self._download_btn.setEnabled(False)
        self._status_lbl.setText(t("status_getting"))

        self._parse_thread = FormatParser(url)
        self._parse_thread.formats_ready.connect(self._on_formats_ready)
        self._parse_thread.error.connect(self._on_parse_error)
        self._parse_thread.start()

    def _on_formats_ready(self, formats: list, meta: dict) -> None:
        self._parse_btn.setText(t("update_formats"))
        self._parse_btn.setEnabled(True)
        self._download_btn.setEnabled(True)

        self._format_combo.clear()
        self._parsed_format_map.clear()

        first_selectable = -1

        for fmt in formats:
            if fmt.get("separator"):
                self._format_combo.addItem(fmt["label"])
                idx = self._format_combo.count() - 1
                item = self._format_combo.model().item(idx)
                item.setEnabled(False)
                font = item.font()
                font.setBold(True)
                item.setFont(font)
            else:
                label: str = fmt["label"]
                self._format_combo.addItem(label)
                self._parsed_format_map[label] = fmt["fmt_str"]
                if first_selectable < 0:
                    first_selectable = self._format_combo.count() - 1

        if first_selectable >= 0:
            self._format_combo.setCurrentIndex(first_selectable)

        self._using_parsed = True

        # --- Video meta panel ---
        title    = meta.get("title",    t("fmt_unknown"))
        uploader = meta.get("uploader", "")
        duration = int(meta.get("duration") or 0)
        self._last_duration_str = (
            f"{duration // 60}:{duration % 60:02d}" if duration else "?"
        )
        self._last_title = title

        self._vid_title_lbl.setText(title)
        self._vid_duration_lbl.setText(
            f"{t('duration_prefix')} {self._last_duration_str}"
        )

        if uploader:
            self._vid_uploader_lbl.setText(uploader)
            self._vid_uploader_lbl.show()
        else:
            self._vid_uploader_lbl.hide()

        # Thumbnail
        thumbnail_bytes: bytes = meta.get("thumbnail_bytes", b"")
        if thumbnail_bytes:
            pixmap = QPixmap()
            pixmap.loadFromData(thumbnail_bytes)
            if not pixmap.isNull():
                scaled = pixmap.scaled(
                    _THUMB_W, _THUMB_H,
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
                self._thumbnail_lbl.setPixmap(scaled)

        self._update_meta_label_colors()
        self._meta_panel.show()

        selectable_count = len(self._parsed_format_map)
        self._status_lbl.setText(t("status_ready", selectable_count))

    def _on_parse_error(self, msg: str) -> None:
        self._parse_btn.setText(t("get_formats"))
        self._parse_btn.setEnabled(True)
        self._download_btn.setEnabled(True)
        self._status_lbl.setText(t("status_fmt_error"))
        QMessageBox.critical(self, "JusiX Downloader", t("err_fmt_fail", msg))

    # ------------------------------------------------------------------
    # Settings
    # ------------------------------------------------------------------

    def _open_settings(self) -> None:
        dlg = SettingsDialog(self._config, self._app, self)
        if dlg.exec():
            self._path_label.setText(self._config.get_download_path())
            self.refresh_icons()

    def _change_save_path(self) -> None:
        path = QFileDialog.getExistingDirectory(
            self, t("save_folder"), self._config.get_download_path()
        )
        if path:
            self._config.set_download_path(path)
            self._path_label.setText(path)

    # ------------------------------------------------------------------
    # Updates
    # ------------------------------------------------------------------

    def _check_for_updates(self) -> None:
        updater = Updater(self)
        updater.update_available.connect(
            lambda v, url: QMessageBox.information(
                self, t("update_avail_title"), t("update_avail_msg", v)
            )
        )
        updater.up_to_date.connect(
            lambda v: QMessageBox.information(
                self, t("no_updates_title"), t("no_update_msg", v)
            )
        )
        updater.check_failed.connect(
            lambda e: QMessageBox.warning(
                self, "JusiX Downloader", t("update_fail_msg", e)
            )
        )
        updater.check_app_update()

    # ------------------------------------------------------------------
    # About dialog
    # ------------------------------------------------------------------

    def _show_about(self) -> None:
        dialog = QDialog(self)
        dialog.setWindowTitle(t("about_title"))
        dialog.setFixedSize(420, 520)
        dialog.setStyleSheet(
            "QDialog { background-color: #1E1E1E; } QLabel { color: #E0E0E0; }"
        )

        logo = QLabel()
        pixmap = QPixmap(get_resource_path("images/icon.png"))
        logo.setPixmap(
            pixmap.scaled(72, 72,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation)
        )
        logo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        logo.setStyleSheet("margin-top: 10px; margin-bottom: 5px;")

        name_lbl = QLabel("JusiX Downloader")
        name_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        name_lbl.setStyleSheet("font-size: 24px; font-weight: bold; color: #FFFFFF;")

        ver_lbl = QLabel(t("about_version", CURRENT_VERSION))
        ver_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        ver_lbl.setStyleSheet("font-size: 13px; color: #AAAAAA;")

        desc_lbl = QLabel(t("about_desc"))
        desc_lbl.setWordWrap(True)
        desc_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        desc_lbl.setStyleSheet("font-size: 13px; color: #CCCCCC; margin: 5px 10px;")

        deps_title = QLabel(t("about_components"))
        deps_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        deps_title.setStyleSheet(
            "font-size: 12px; font-weight: bold; color: #BBBBBB; margin-top: 5px;"
        )

        deps_lbl = QLabel("PyQt6  •  yt_dlp  •  ffmpeg")
        deps_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        deps_lbl.setStyleSheet(
            "font-size: 13px; color: #888888; font-family: Consolas, monospace;"
        )

        tg_link = QLabel(
            f'<a href="https://t.me/RePack_by_JusiX" '
            f'style="color:#398FEE;text-decoration:none;font-weight:bold;">'
            f'{t("about_channel")}</a>'
        )
        tg_link.setAlignment(Qt.AlignmentFlag.AlignCenter)
        tg_link.setOpenExternalLinks(True)
        tg_link.setStyleSheet("font-size: 13px; margin-top: 5px;")

        status_lbl = QLabel(t("about_click_check"))
        status_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        status_lbl.setStyleSheet("font-size: 12px; color: #888888; margin-top: 5px;")

        upd_btn = QPushButton(t("about_check_upd"))
        upd_btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        upd_btn.setStyleSheet("""
            QPushButton {
                background-color: #2D2D2D; color: #E0E0E0;
                border: 1px solid #444; border-radius: 7px;
                padding: 5px 15px; font-size: 12px;
            }
            QPushButton:hover { background-color: #3D3D3D; border-color: #555; }
            QPushButton:disabled {
                background-color: #1A1A1A; color: #666; border-color: #2A2A2A;
            }
        """)

        close_btn = QPushButton(t("about_close"))
        close_btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        close_btn.clicked.connect(dialog.accept)
        close_btn.setStyleSheet("""
            QPushButton {
                background-color: #0D6EFD; color: white;
                border: none; border-radius: 7px;
                padding: 5px 15px; font-size: 12px; font-weight: bold;
            }
            QPushButton:hover  { background-color: #0B5ED7; }
            QPushButton:pressed { background-color: #0A58CA; }
        """)

        copyright_lbl = QLabel(t("about_copyright"))
        copyright_lbl.setWordWrap(True)
        copyright_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        copyright_lbl.setStyleSheet("font-size: 11px; color: #AAAAAA; margin-top: 10px;")

        _updater = Updater(dialog)

        def _on_update_available(version: str, _url: str) -> None:
            status_lbl.setText(t("about_new_version", version))
            status_lbl.setStyleSheet("font-size: 12px; color: #2ECC71; font-weight: bold;")
            upd_btn.setEnabled(True)

        def _on_up_to_date(_version: str) -> None:
            status_lbl.setText(t("about_up_to_date"))
            status_lbl.setStyleSheet("font-size: 12px; color: #9B59B6;")
            upd_btn.setEnabled(True)

        def _on_check_failed(_msg: str) -> None:
            status_lbl.setText(t("about_conn_fail"))
            status_lbl.setStyleSheet("font-size: 12px; color: #E74C3C;")
            upd_btn.setEnabled(True)

        _updater.update_available.connect(_on_update_available)
        _updater.up_to_date.connect(_on_up_to_date)
        _updater.check_failed.connect(_on_check_failed)

        def _do_check() -> None:
            upd_btn.setEnabled(False)
            status_lbl.setText(t("about_checking"))
            status_lbl.setStyleSheet("font-size: 12px; color: #AAAAAA;")
            _updater.check_app_update()

        upd_btn.clicked.connect(_do_check)

        btn_row = QHBoxLayout()
        btn_row.addStretch()
        btn_row.addWidget(upd_btn)
        btn_row.addWidget(close_btn)
        btn_row.addStretch()

        layout = QVBoxLayout()
        layout.setContentsMargins(35, 20, 35, 15)
        layout.setSpacing(10)
        layout.addWidget(logo)
        layout.addWidget(name_lbl)
        layout.addWidget(ver_lbl)
        layout.addWidget(desc_lbl)
        layout.addWidget(deps_title)
        layout.addWidget(deps_lbl)
        layout.addWidget(tg_link)
        layout.addSpacing(10)
        layout.addWidget(status_lbl)
        layout.addStretch()
        layout.addLayout(btn_row)
        layout.addWidget(copyright_lbl)
        dialog.setLayout(layout)
        dialog.exec()

    # ------------------------------------------------------------------
    # Close / tray
    # ------------------------------------------------------------------

    def closeEvent(self, event) -> None:
        if self._quitting:
            event.accept()
            return
        if self._config.get_minimize_to_tray():
            event.ignore()
            self.hide()
            if self._tray:
                self._tray.notify_minimized()
        else:
            self._quit_with_confirmation(event)

    def _quit_with_confirmation(self, event=None) -> None:
        if self._thread and self._thread.isRunning():
            reply = QMessageBox.question(
                self,
                "JusiX Downloader",
                t("confirm_exit_msg"),
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if reply == QMessageBox.StandardButton.Yes:
                self._thread.stop()
                self._thread.wait()
                if event:
                    event.accept()
                else:
                    self._app.quit()
            else:
                if event:
                    event.ignore()
        else:
            if event:
                event.accept()
            else:
                self._app.quit()

    def _force_quit(self) -> None:
        self._quitting = True
        if self._thread and self._thread.isRunning():
            self._thread.stop()
            self._thread.wait()
        self._app.quit()
