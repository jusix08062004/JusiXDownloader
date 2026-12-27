import os
from pathlib import Path
from PyQt6.QtCore import QSettings


class ConfigManager:
    """Persists application settings using QSettings (INI format)."""

    _DEFAULTS: dict = {
        "download_path": str(Path.home() / "Downloads"),
        "theme":         "Fusion Light",
        "language":      "ru",
        "format":        "preset_best_mp4",
        "minimize_to_tray":    True,
        "show_notifications":  True,
        "speed_limit_kb":      0,
    }

    def __init__(self, settings: QSettings | None = None) -> None:
        self._s = settings or QSettings(
            QSettings.Format.IniFormat,
            QSettings.Scope.UserScope,
            "JusiX",
            "JusiXDownloader",
        )

    def _get(self, key: str):
        return self._s.value(key, self._DEFAULTS[key])

    def _set(self, key: str, value) -> None:
        self._s.setValue(key, value)
        self._s.sync()

    # -- download path ---------------------------------------------------

    def get_download_path(self) -> str:
        path = os.path.normpath(str(self._get("download_path")))
        if not os.path.isdir(path):
            fallback = os.path.normpath(self._DEFAULTS["download_path"])
            os.makedirs(fallback, exist_ok=True)
            return fallback
        return path

    def set_download_path(self, path: str) -> None:
        if path and os.path.isdir(path):
            self._set("download_path", os.path.normpath(path))

    # -- theme -----------------------------------------------------------

    def get_theme(self) -> str:
        return str(self._get("theme"))

    def set_theme(self, theme: str) -> None:
        self._set("theme", theme)

    # -- language --------------------------------------------------------

    def get_language(self) -> str:
        return str(self._get("language"))

    def set_language(self, lang: str) -> None:
        self._set("language", lang)

    # -- last-used format ------------------------------------------------

    def get_format(self) -> str:
        return str(self._get("format"))

    def set_format(self, fmt: str) -> None:
        self._set("format", fmt)

    # -- tray behavior ---------------------------------------------------

    def get_minimize_to_tray(self) -> bool:
        v = self._get("minimize_to_tray")
        return v if isinstance(v, bool) else str(v).lower() == "true"

    def set_minimize_to_tray(self, value: bool) -> None:
        self._set("minimize_to_tray", value)

    # -- notifications ---------------------------------------------------

    def get_show_notifications(self) -> bool:
        v = self._get("show_notifications")
        return v if isinstance(v, bool) else str(v).lower() == "true"

    def set_show_notifications(self, value: bool) -> None:
        self._set("show_notifications", value)

    # -- speed limit -----------------------------------------------------

    def get_speed_limit_kb(self) -> int:
        try:
            return int(self._get("speed_limit_kb"))
        except (ValueError, TypeError):
            return 0

    def set_speed_limit_kb(self, kb: int) -> None:
        self._set("speed_limit_kb", kb)
