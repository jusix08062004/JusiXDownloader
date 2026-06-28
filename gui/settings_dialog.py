import utils.i18n as i18n
from utils.i18n import t, LANG_CODES, LANG_NAMES
from utils.helpers import apply_theme

from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout,
    QLabel, QLineEdit, QPushButton,
    QComboBox, QCheckBox, QSpinBox,
    QFileDialog, QGroupBox, QDialogButtonBox,
)

from core.config_manager import ConfigManager

# Ordered theme list
THEMES = [
    "Fusion Light",
    "Fusion Dark",
    "Windows 11 Light",
    "Windows 11 Dark",
]

# Legacy → current migration table
_LEGACY_THEME: dict[str, str] = {
    "Fusion":           "Fusion Light",
    "Fusion (Светлая)": "Fusion Light",
    "Fusion (Тёмная)":  "Fusion Dark",
    "Windows 11":       "Windows 11 Light",
}


class SettingsDialog(QDialog):
    """Settings window — download folder, speed limit, theme, language, tray behavior."""

    def __init__(self, config: ConfigManager, app, parent=None) -> None:
        super().__init__(parent)
        self._config = config
        self._app = app
        self.setWindowTitle(t("settings_title"))
        self.setFixedSize(520, 420)
        self.setModal(True)
        self._build_ui()
        self._load_values()

    # ------------------------------------------------------------------

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(20, 15, 20, 15)
        root.setSpacing(12)

        # --- Download folder ---
        dl_group = QGroupBox(t("settings_dl_folder"))
        dl_layout = QHBoxLayout(dl_group)
        self._path_edit = QLineEdit()
        self._path_edit.setReadOnly(True)
        browse_btn = QPushButton(t("settings_browse"))
        browse_btn.setFixedWidth(100)
        browse_btn.clicked.connect(self._browse_folder)
        dl_layout.addWidget(self._path_edit)
        dl_layout.addWidget(browse_btn)
        root.addWidget(dl_group)

        # --- Appearance ---
        appear_group = QGroupBox(t("settings_appear"))
        appear_layout = QHBoxLayout(appear_group)
        appear_layout.addWidget(QLabel(t("settings_theme")))
        self._theme_combo = QComboBox()
        self._theme_combo.addItems(THEMES)
        appear_layout.addWidget(self._theme_combo)
        appear_layout.addSpacing(20)
        appear_layout.addWidget(QLabel(t("settings_lang")))
        self._lang_combo = QComboBox()
        for code in LANG_CODES:
            self._lang_combo.addItem(LANG_NAMES[code], code)
        self._lang_combo.setFixedWidth(110)
        appear_layout.addWidget(self._lang_combo)
        appear_layout.addStretch()
        root.addWidget(appear_group)

        # --- Network ---
        net_group = QGroupBox(t("settings_network"))
        net_layout = QHBoxLayout(net_group)
        net_layout.addWidget(QLabel(t("settings_speed")))
        self._speed_spin = QSpinBox()
        self._speed_spin.setRange(0, 102_400)
        self._speed_spin.setSuffix(t("speed_suffix"))
        self._speed_spin.setSpecialValueText(t("settings_no_limit"))
        self._speed_spin.setFixedWidth(180)
        net_layout.addWidget(self._speed_spin)
        net_layout.addStretch()
        root.addWidget(net_group)

        # --- Behavior ---
        behav_group = QGroupBox(t("settings_behavior"))
        behav_layout = QVBoxLayout(behav_group)
        self._tray_check = QCheckBox(t("settings_tray"))
        self._notify_check = QCheckBox(t("settings_notify"))
        behav_layout.addWidget(self._tray_check)
        behav_layout.addWidget(self._notify_check)
        root.addWidget(behav_group)

        root.addStretch()

        # --- Buttons ---
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok
            | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText(t("settings_save"))
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText(t("settings_cancel"))
        buttons.accepted.connect(self._save_and_accept)
        buttons.rejected.connect(self.reject)
        root.addWidget(buttons)

    # ------------------------------------------------------------------

    def _load_values(self) -> None:
        self._path_edit.setText(self._config.get_download_path())
        self._speed_spin.setValue(self._config.get_speed_limit_kb())
        self._tray_check.setChecked(self._config.get_minimize_to_tray())
        self._notify_check.setChecked(self._config.get_show_notifications())

        # Theme (migrate legacy names)
        saved_theme = self._config.get_theme()
        saved_theme = _LEGACY_THEME.get(saved_theme, saved_theme)
        if saved_theme not in THEMES:
            saved_theme = THEMES[0]
        idx = self._theme_combo.findText(saved_theme)
        if idx >= 0:
            self._theme_combo.setCurrentIndex(idx)

        # Language
        saved_lang = self._config.get_language()
        idx = self._lang_combo.findData(saved_lang)
        if idx >= 0:
            self._lang_combo.setCurrentIndex(idx)

    def _browse_folder(self) -> None:
        path = QFileDialog.getExistingDirectory(
            self, t("settings_dl_folder"), self._path_edit.text()
        )
        if path:
            self._path_edit.setText(path)

    def _save_and_accept(self) -> None:
        self._config.set_download_path(self._path_edit.text())
        self._config.set_speed_limit_kb(self._speed_spin.value())
        self._config.set_minimize_to_tray(self._tray_check.isChecked())
        self._config.set_show_notifications(self._notify_check.isChecked())

        # Theme
        new_theme = self._theme_combo.currentText()
        old_theme = self._config.get_theme()
        self._config.set_theme(new_theme)
        if new_theme != old_theme:
            apply_theme(self._app, new_theme)

        # Language
        new_lang = self._lang_combo.currentData()
        old_lang = self._config.get_language()
        if new_lang and new_lang != old_lang:
            self._config.set_language(new_lang)
            i18n.set_language(new_lang)
            if hasattr(self.parent(), "retranslate_ui"):
                self.parent().retranslate_ui()

        self.accept()
