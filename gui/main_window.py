from typing import Optional

from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QLineEdit, QPushButton, QComboBox,
    QProgressBar, QMessageBox, QDialog, QFileDialog, QSizePolicy,
)
from PyQt6.QtCore import Qt, QUrl
from PyQt6.QtGui import QPixmap, QCursor, QIcon, QAction, QDesktopServices

from core.downloader import DownloadThread
from core.config_manager import ConfigManager
from core.updater import Updater, CURRENT_VERSION
from gui.ffmpeg_dialog import format_ffmpeg_status, install_ffmpeg_with_dialog
from gui.settings_dialog import SettingsDialog
from utils.format_parser import FormatParser
from utils.helpers import (
    apply_window_titlebar_theme,
    check_ffmpeg,
    get_resource_path,
    get_theme_tokens,
    icon_path,
    is_dark_theme,
)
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
    ("preset_audio_m4a",   "bestaudio[ext=m4a]/bestaudio"),
    ("preset_audio_mp3",   "bestaudio[ext=mp3]/bestaudio"),
    ("preset_audio_opus",  "bestaudio[acodec=opus]/bestaudio"),
]


def _preset_postprocessors(key: str) -> Optional[list[dict]]:
    """Return ffmpeg postprocessors for presets that require transcoding."""
    if key == "preset_audio_mp3":
        return [{
            "key": "FFmpegExtractAudio",
            "preferredcodec": "mp3",
            "preferredquality": "192",
        }]
    return None

# Fast lookup: internal key → yt-dlp format string
_FORMAT_STRINGS: dict[str, str] = {k: v for k, v in FORMAT_PRESETS}


def _preset_merge_format(key: str) -> Optional[str]:
    """Return the appropriate container format for merging a preset."""
    if key.startswith("preset_audio_") or key == "preset_video_1080p":
        return None
    if key in {"preset_best_mkv", "preset_av1"}:
        return "mkv"
    return "mp4"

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
        self._parse_seq: int = 0
        self._dl_seq: int = 0
        self._tray = None
        self._last_title: str = ""
        self._last_duration_str: str = ""
        self._using_parsed: bool = False
        self._ffmpeg_warned: bool = False
        self._quitting: bool = False

        self._init_ui()
        self._restore_saved_state()
        apply_window_titlebar_theme(self, self._config.get_theme())

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def set_tray_icon(self, tray) -> None:
        self._tray = tray
        tray.exit_requested.connect(self._force_quit)
        tray.pause_requested.connect(self._cancel_download)
        tray.settings_requested.connect(self._open_settings)

    def check_ffmpeg_on_startup(self) -> None:
        """Auto-detect ffmpeg on startup and offer automatic installation if missing."""
        if not self.isVisible() or check_ffmpeg():
            return
        self._ffmpeg_warned = True
        reply = QMessageBox.question(
            self,
            t("ffmpeg_dl_title"),
            t("ffmpeg_auto_ask"),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.Yes,
        )
        if reply == QMessageBox.StandardButton.Yes:
            install_ffmpeg_with_dialog(self)

    def refresh_icons(self) -> None:
        """Swap menu/button/tray icons and titlebar to match the active theme."""
        theme = self._config.get_theme()
        apply_window_titlebar_theme(self, theme)

        self._settings_action.setIcon(QIcon(icon_path("settings", theme)))
        self._exit_action.setIcon(QIcon(icon_path("exit", theme)))
        self._updates_action.setIcon(QIcon(icon_path("update", theme)))
        self._about_action.setIcon(QIcon(icon_path("about", theme)))

        self._paste_btn.setIcon(QIcon(icon_path("paste", theme)))
        self._parse_btn.setIcon(
            QIcon(icon_path("update" if self._using_parsed else "formats", theme))
        )
        self._change_path_btn.setIcon(QIcon(icon_path("folder", theme)))
        self._open_folder_btn.setIcon(QIcon(icon_path("folder-open", theme)))
        self._download_btn.setIcon(QIcon(get_resource_path("images/download-white.svg")))
        self._cancel_btn.setIcon(QIcon(icon_path("cancel", theme)))

        self._apply_status_bar_style()
        self._update_meta_label_colors()
        if self._tray:
            self._tray.refresh_theme()

    def retranslate_ui(self) -> None:
        """Update all UI strings after a language change."""
        self._url_label.setText(t("url_label"))
        self._url_input.setPlaceholderText(t("url_placeholder"))
        self._paste_btn.setText(t("paste"))
        self._format_label.setText(t("format_label"))
        self._save_folder_label.setText(t("save_folder"))
        self._change_path_btn.setText(t("change"))
        self._open_folder_btn.setText(t("open_folder"))
        self._download_btn.setText(t("download"))
        self._cancel_btn.setText(t("cancel"))

        if not self._using_parsed:
            self._populate_format_combo(keep_selection=True)
            if not (self._parse_thread and self._parse_thread.isRunning()):
                self._parse_btn.setText(t("get_formats"))
                self._parse_btn.setToolTip(t("get_formats"))
            else:
                self._parse_btn.setText(t("getting"))
        else:
            self._parse_btn.setText(t("update_formats"))
            self._parse_btn.setToolTip(t("update_formats"))

        if not (self._thread and self._thread.isRunning()):
            self._speed_label.setText(f"{t('speed_prefix')} —")
            self._eta_label.setText(f"{t('eta_prefix')} —")
            if not self._using_parsed and not (self._parse_thread and self._parse_thread.isRunning()):
                self._status_lbl.setText(t("status_idle"))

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
        theme = self._config.get_theme()
        self.setWindowTitle("JusiX Downloader")
        self.resize(560, 520)
        self.setMinimumSize(500, 440)
        self.setWindowIcon(QIcon(get_resource_path("images/icon.png")))

        self._build_menu()

        central = QWidget()
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(16, 12, 16, 12)
        root.setSpacing(10)

        # -- URL input ---------------------------------------------------
        url_header = QHBoxLayout()
        self._url_label = QLabel(t("url_label"))
        url_header.addWidget(self._url_label)
        url_header.addStretch()
        self._paste_btn = QPushButton(QIcon(icon_path("paste", theme)), t("paste"))
        self._paste_btn.clicked.connect(self._paste_url)
        url_header.addWidget(self._paste_btn)
        root.addLayout(url_header)

        self._url_input = QLineEdit()
        self._url_input.setClearButtonEnabled(True)
        self._url_input.setMinimumHeight(36)
        self._url_input.setPlaceholderText(t("url_placeholder"))
        self._url_input.textChanged.connect(self._on_url_changed)
        self._url_input.returnPressed.connect(self._on_url_return_pressed)
        root.addWidget(self._url_input)

        # -- Video meta panel (hidden until formats are fetched) ---------
        self._meta_panel = QWidget()
        self._meta_panel.setObjectName("metaPanel")
        meta_row = QHBoxLayout(self._meta_panel)
        meta_row.setContentsMargins(10, 10, 10, 10)
        meta_row.setSpacing(12)

        self._thumbnail_lbl = QLabel()
        self._thumbnail_lbl.setObjectName("thumbnailLabel")
        self._thumbnail_lbl.setFixedSize(_THUMB_W, _THUMB_H)
        self._thumbnail_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        meta_row.addWidget(self._thumbnail_lbl)

        info_col = QVBoxLayout()
        info_col.setSpacing(5)
        self._vid_title_lbl    = QLabel()
        self._vid_title_lbl.setWordWrap(True)
        self._vid_uploader_lbl = QLabel()
        self._vid_duration_lbl = QLabel()
        info_col.addWidget(self._vid_title_lbl)
        info_col.addWidget(self._vid_uploader_lbl)
        info_col.addWidget(self._vid_duration_lbl)
        info_col.addStretch()
        meta_row.addLayout(info_col)

        self._update_meta_label_colors()
        self._meta_panel.hide()
        root.addWidget(self._meta_panel)

        # -- Format selector ---------------------------------------------
        fmt_header = QHBoxLayout()
        self._format_label = QLabel(t("format_label"))
        fmt_header.addWidget(self._format_label)
        fmt_header.addStretch()
        self._parse_btn = QPushButton(QIcon(icon_path("formats", theme)), t("get_formats"))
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
        self._path_label.setObjectName("pathLabel")
        self._path_label.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed
        )
        self._path_label.setMinimumWidth(120)
        self._path_label.setMinimumHeight(32)
        path_row.addWidget(self._path_label, 1)
        self._change_path_btn = QPushButton(QIcon(icon_path("folder", theme)), t("change"))
        self._change_path_btn.clicked.connect(self._change_save_path)
        path_row.addWidget(self._change_path_btn)
        self._open_folder_btn = QPushButton(QIcon(icon_path("folder-open", theme)), t("open_folder"))
        self._open_folder_btn.clicked.connect(self._open_save_folder)
        path_row.addWidget(self._open_folder_btn)
        root.addLayout(path_row)

        # -- Action buttons ----------------------------------------------
        btn_row = QHBoxLayout()
        self._download_btn = QPushButton(
            QIcon(get_resource_path("images/download-white.svg")), t("download")
        )
        self._download_btn.setProperty("accent", True)
        self._download_btn.setMinimumHeight(36)
        self._download_btn.clicked.connect(self._start_download)
        btn_row.addWidget(self._download_btn)
        self._cancel_btn = QPushButton(QIcon(icon_path("cancel", theme)), t("cancel"))
        self._cancel_btn.setMinimumHeight(36)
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
        self._eta_label = QLabel(f"{t('eta_prefix')} —")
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
        """Ensure status bar and speed/ETA labels remain readable in any theme."""
        tk = get_theme_tokens(self._config.get_theme())
        self._status_lbl.setStyleSheet(f"color: {tk['subtext']}; font-size: 11px;")
        self._speed_label.setStyleSheet(f"font-size: 11px; color: {tk['subtext']};")
        self._eta_label.setStyleSheet(f"font-size: 11px; color: {tk['subtext']};")

    def _update_meta_label_colors(self) -> None:
        """Force-set label colours that palette inheritance can't guarantee."""
        tk = get_theme_tokens(self._config.get_theme())
        self._vid_title_lbl.setStyleSheet(
            f"font-weight: bold; font-size: 12px; color: {tk['text']};"
        )
        self._vid_uploader_lbl.setStyleSheet(f"font-size: 11px; color: {tk['subtext']};")
        self._vid_duration_lbl.setStyleSheet(f"font-size: 11px; color: {tk['subtext']};")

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

    def _paste_url(self) -> None:
        text = QApplication.clipboard().text().strip()
        if text:
            self._url_input.setText(text)

    def _on_url_return_pressed(self) -> None:
        if self._thread and self._thread.isRunning():
            return
        if self._using_parsed:
            self._start_download()
        else:
            self._parse_formats()

    def _open_save_folder(self) -> None:
        QDesktopServices.openUrl(QUrl.fromLocalFile(self._config.get_download_path()))

    def _stop_parse_thread(self) -> None:
        self._parse_seq += 1
        if self._parse_thread and self._parse_thread.isRunning():
            self._parse_thread.requestInterruption()
            self._parse_thread.wait(2000)
        self._parse_thread = None

    def _on_url_changed(self) -> None:
        self._last_title = ""
        self._parse_seq += 1
        if self._parse_thread and self._parse_thread.isRunning():
            self._parse_thread.requestInterruption()
        if self._using_parsed or not self._parse_btn.isEnabled():
            self._reset_to_presets()
            if not (self._thread and self._thread.isRunning()):
                self._download_btn.setEnabled(True)
                self._status_lbl.setText(t("status_idle"))

    def _reset_to_presets(self) -> None:
        theme = self._config.get_theme()
        self._using_parsed = False
        self._last_title = ""
        self._last_duration_str = ""
        self._populate_format_combo()
        self._parse_btn.setText(t("get_formats"))
        self._parse_btn.setIcon(QIcon(icon_path("formats", theme)))
        self._parse_btn.setToolTip(t("get_formats"))
        self._parse_btn.setEnabled(True)
        self._meta_panel.hide()
        self._thumbnail_lbl.clear()

    # ------------------------------------------------------------------
    # Download
    # ------------------------------------------------------------------

    def _start_download(self) -> None:
        url = self._url_input.text().strip()
        if not url:
            QMessageBox.warning(self, "JusiX Downloader", t("err_no_url"))
            return

        postprocessors: Optional[list[dict]] = None
        if self._using_parsed:
            fmt_data = self._format_combo.currentData()
            if isinstance(fmt_data, dict):
                fmt_str = fmt_data.get("fmt_str", "best")
                merge_format = fmt_data.get("merge_format")
            else:
                fmt_str = "best"
                merge_format = "mkv"
        else:
            fmt_key = self._format_combo.currentData() or "preset_best_mp4"
            fmt_str = _FORMAT_STRINGS.get(fmt_key, "best")
            merge_format = _preset_merge_format(fmt_key)
            postprocessors = _preset_postprocessors(fmt_key)
            self._config.set_format(fmt_key)

        needs_ffmpeg = (merge_format and "+" in fmt_str) or bool(postprocessors)
        if needs_ffmpeg and not self._ffmpeg_warned and not check_ffmpeg():
            self._ffmpeg_warned = True
            reply = QMessageBox.question(
                self,
                t("ffmpeg_dl_title"),
                t("ffmpeg_auto_ask"),
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.Yes,
            )
            if reply == QMessageBox.StandardButton.Yes:
                install_ffmpeg_with_dialog(self)

        self._dl_seq += 1
        seq = self._dl_seq
        thread = DownloadThread(
            url=url,
            fmt=fmt_str,
            save_path=self._config.get_download_path(),
            speed_limit_kb=self._config.get_speed_limit_kb(),
            merge_format=merge_format,
            postprocessors=postprocessors,
        )
        self._thread = thread
        thread.progress.connect(
            lambda p, msg, sp, eta, s=seq: self._on_progress(p, msg, sp, eta, s)
        )
        thread.title_resolved.connect(
            lambda title, s=seq: self._on_title_resolved(title, s)
        )
        thread.finished.connect(lambda s=seq: self._on_finished(s))
        thread.error.connect(lambda msg, s=seq: self._on_error(msg, s))
        thread.finished.connect(lambda th=thread: self._cleanup_download_thread(th))
        thread.start()
        self._set_downloading_state(True)

    def _cleanup_download_thread(self, thread: DownloadThread) -> None:
        if self._thread is thread:
            self._thread = None
        thread.deleteLater()

    def _on_title_resolved(self, title: str, seq: int) -> None:
        if seq == self._dl_seq and title:
            self._last_title = title

    def _cancel_download(self) -> None:
        self._dl_seq += 1
        if self._thread and self._thread.isRunning():
            self._thread.stop()
        self._set_downloading_state(False)
        self._status_lbl.setText(t("status_cancelled"))

    def _on_progress(
        self, percent: float, msg: str, speed: str, eta: str, seq: int
    ) -> None:
        if seq != self._dl_seq:
            return
        if percent >= 0:
            self._progress_bar.setValue(int(percent))
            if self._tray:
                self._tray.set_progress(percent)
        self._status_lbl.setText(msg)
        self._speed_label.setText(
            f"{t('speed_prefix')} {speed}" if speed else f"{t('speed_prefix')} —"
        )
        self._eta_label.setText(
            f"{t('eta_prefix')} {eta}" if eta else f"{t('eta_prefix')} —"
        )

    def _on_finished(self, seq: int) -> None:
        if seq != self._dl_seq:
            return
        title = self._last_title or t("dl_default_file")
        self._set_downloading_state(False)
        self._status_lbl.setText(t("status_done"))
        if self._tray:
            self._tray.notify_download_complete(title)
        QMessageBox.information(self, "JusiX Downloader", t("dl_done_msg", title))

    def _on_error(self, msg: str, seq: int) -> None:
        if seq != self._dl_seq:
            return
        self._set_downloading_state(False)
        self._status_lbl.setText(t("status_dl_error"))
        QMessageBox.critical(self, "JusiX Downloader", t("err_dl_fail", msg))

    def _set_downloading_state(self, active: bool) -> None:
        self._download_btn.setEnabled(not active)
        self._format_combo.setEnabled(not active)
        self._parse_btn.setEnabled(not active)
        self._change_path_btn.setEnabled(not active)
        self._paste_btn.setEnabled(not active)
        self._url_input.setReadOnly(active)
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
        url = self._url_input.text().strip()
        if not url:
            QMessageBox.warning(self, "JusiX Downloader", t("err_no_url_fmt"))
            return

        self._parse_seq += 1
        seq = self._parse_seq
        if self._parse_thread and self._parse_thread.isRunning():
            self._parse_thread.requestInterruption()

        self._parse_btn.setText(t("getting"))
        self._parse_btn.setEnabled(False)
        self._download_btn.setEnabled(False)
        self._status_lbl.setText(t("status_getting"))

        parser = FormatParser(url)
        self._parse_thread = parser
        parser.formats_ready.connect(
            lambda fmts, meta, s=seq: self._on_formats_ready(fmts, meta, s)
        )
        parser.error.connect(
            lambda msg, s=seq: self._on_parse_error(msg, s)
        )
        parser.finished.connect(lambda p=parser: self._cleanup_parse_thread(p))
        parser.start()

    def _cleanup_parse_thread(self, parser: FormatParser) -> None:
        if self._parse_thread is parser:
            self._parse_thread = None
        parser.deleteLater()

    def _on_formats_ready(self, formats: list, meta: dict, seq: int) -> None:
        if seq != self._parse_seq:
            return

        theme = self._config.get_theme()
        self._parse_btn.setText(t("update_formats"))
        self._parse_btn.setIcon(QIcon(icon_path("update", theme)))
        self._parse_btn.setToolTip(t("update_formats"))
        self._parse_btn.setEnabled(True)
        self._download_btn.setEnabled(True)

        self._format_combo.clear()

        first_selectable = -1
        selectable_count = 0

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
                self._format_combo.addItem(
                    label,
                    {
                        "fmt_str": fmt["fmt_str"],
                        "merge_format": fmt.get("merge_format"),
                    },
                )
                selectable_count += 1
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

        self._status_lbl.setText(t("status_ready", selectable_count))

    def _on_parse_error(self, msg: str, seq: int) -> None:
        if seq != self._parse_seq:
            return
        self._parse_btn.setText(t("get_formats"))
        self._parse_btn.setToolTip(t("get_formats"))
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

        def _on_avail(v: str, url: str) -> None:
            if url:
                reply = QMessageBox.question(
                    self,
                    t("update_avail_title"),
                    t("update_open_page_msg", v),
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.Yes,
                )
                if reply == QMessageBox.StandardButton.Yes:
                    QDesktopServices.openUrl(QUrl(url))
            else:
                QMessageBox.information(
                    self, t("update_avail_title"), t("update_avail_msg", v)
                )

        updater.update_available.connect(_on_avail)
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
        theme = self._config.get_theme()
        dark = is_dark_theme(theme)
        tk = get_theme_tokens(theme)

        dialog = QDialog(self)
        dialog.setWindowTitle(t("about_title"))
        dialog.setWindowIcon(QIcon(get_resource_path("images/icon.png")))
        dialog.setMinimumSize(440, 540)
        dialog.setStyleSheet(
            f"QDialog {{ background-color: {tk['bg']}; }} QLabel {{ color: {tk['text']}; }}"
        )
        apply_window_titlebar_theme(dialog, theme)

        logo = QLabel()
        dpr = dialog.devicePixelRatioF() or 1.0
        pixmap = QPixmap(get_resource_path("images/icon.png"))
        scaled_logo = pixmap.scaled(
            int(72 * dpr),
            int(72 * dpr),
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        scaled_logo.setDevicePixelRatio(dpr)
        logo.setPixmap(scaled_logo)
        logo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        logo.setStyleSheet("margin-top: 8px; margin-bottom: 4px;")

        name_lbl = QLabel("JusiX Downloader")
        name_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        name_lbl.setStyleSheet(f"font-size: 24px; font-weight: bold; color: {tk['text']};")

        ver_lbl = QLabel(t("about_version", CURRENT_VERSION))
        ver_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        ver_lbl.setStyleSheet(f"font-size: 13px; color: {tk['subtext']};")

        desc_lbl = QLabel(t("about_desc"))
        desc_lbl.setWordWrap(True)
        desc_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        desc_lbl.setStyleSheet(f"font-size: 13px; color: {tk['text']}; margin: 4px 10px;")

        deps_title = QLabel(t("about_components"))
        deps_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        deps_title.setStyleSheet(
            f"font-size: 12px; font-weight: bold; color: {tk['subtext']}; margin-top: 4px;"
        )

        deps_lbl = QLabel("PyQt6  •  yt_dlp  •  ffmpeg")
        deps_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        deps_lbl.setStyleSheet(
            f"font-size: 13px; color: {tk['muted']}; font-family: Consolas, monospace;"
        )

        has_ffmpeg, _src, ffmpeg_status = format_ffmpeg_status()
        ffmpeg_lbl = QLabel(f"ffmpeg: {ffmpeg_status}")
        ffmpeg_lbl.setWordWrap(True)
        ffmpeg_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        ffmpeg_color = ("#2ECC71" if dark else "#198754") if has_ffmpeg else ("#F59E0B" if dark else "#D97706")
        ffmpeg_lbl.setStyleSheet(f"font-size: 11px; color: {ffmpeg_color};")

        tg_link = QLabel(
            f'<a href="https://t.me/RePack_by_JusiX" '
            f'style="color:{tk["accent"]};text-decoration:none;font-weight:bold;">'
            f'{t("about_channel")}</a>'
        )
        tg_link.setAlignment(Qt.AlignmentFlag.AlignCenter)
        tg_link.setOpenExternalLinks(True)
        tg_link.setStyleSheet("font-size: 13px; margin-top: 4px;")

        status_lbl = QLabel(t("about_click_check"))
        status_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        status_lbl.setStyleSheet(f"font-size: 12px; color: {tk['muted']}; margin-top: 4px;")

        upd_btn = QPushButton(QIcon(icon_path("update", theme)), t("about_check_upd"))
        upd_btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))

        open_rel_btn = QPushButton(QIcon(get_resource_path("images/restore-white.svg")), t("about_open_release"))
        open_rel_btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        open_rel_btn.hide()
        open_rel_btn.setStyleSheet("""
            QPushButton {
                background-color: #198754; color: white;
                border: none; border-radius: 7px;
                padding: 6px 14px; font-size: 12px; font-weight: bold;
            }
            QPushButton:hover { background-color: #157347; }
        """)

        close_btn = QPushButton(QIcon(get_resource_path("images/save-white.svg")), t("about_close"))
        close_btn.setProperty("accent", True)
        close_btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        close_btn.clicked.connect(dialog.accept)

        copyright_lbl = QLabel(t("about_copyright"))
        copyright_lbl.setWordWrap(True)
        copyright_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        copyright_lbl.setStyleSheet(f"font-size: 11px; color: {tk['subtext']}; margin-top: 8px;")

        _updater = Updater(dialog)
        release_url_holder = [""]

        def _on_update_available(version: str, url: str) -> None:
            status_lbl.setText(t("about_new_version", version))
            status_lbl.setStyleSheet("font-size: 12px; color: #2ECC71; font-weight: bold;")
            upd_btn.setEnabled(True)
            if url:
                release_url_holder[0] = url
                open_rel_btn.show()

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
            open_rel_btn.hide()
            status_lbl.setText(t("about_checking"))
            status_lbl.setStyleSheet(f"font-size: 12px; color: {tk['subtext']};")
            _updater.check_app_update()

        upd_btn.clicked.connect(_do_check)
        open_rel_btn.clicked.connect(
            lambda: QDesktopServices.openUrl(QUrl(release_url_holder[0]))
        )

        btn_row = QHBoxLayout()
        btn_row.addStretch()
        btn_row.addWidget(upd_btn)
        btn_row.addWidget(open_rel_btn)
        btn_row.addWidget(close_btn)
        btn_row.addStretch()

        layout = QVBoxLayout()
        layout.setContentsMargins(32, 20, 32, 16)
        layout.setSpacing(10)
        layout.addWidget(logo)
        layout.addWidget(name_lbl)
        layout.addWidget(ver_lbl)
        layout.addWidget(desc_lbl)
        layout.addWidget(deps_title)
        layout.addWidget(deps_lbl)
        layout.addWidget(ffmpeg_lbl)
        layout.addWidget(tg_link)
        layout.addSpacing(8)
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
            self._stop_parse_thread()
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
                self._thread.wait(3000)
                self._stop_parse_thread()
                if event:
                    event.accept()
                else:
                    self._app.quit()
            else:
                if event:
                    event.ignore()
        else:
            self._stop_parse_thread()
            if event:
                event.accept()
            else:
                self._app.quit()

    def _force_quit(self) -> None:
        self._quitting = True
        if self._thread and self._thread.isRunning():
            self._thread.stop()
            self._thread.wait(3000)
        self._stop_parse_thread()
        self._app.quit()
