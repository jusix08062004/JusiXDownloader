import os
import sys
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from PyQt6.QtCore import QSettings
from PyQt6.QtWidgets import QApplication

from core.config_manager import ConfigManager
from gui.main_window import MainWindow, _preset_merge_format
from gui.settings_dialog import SettingsDialog
from gui.tray_icon import TrayIcon
from utils.format_parser import FormatParser, _fmt_size
from utils.helpers import apply_theme, icon_path, is_dark_theme
import utils.i18n as i18n


def _ensure_app() -> QApplication:
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app


class TestI18nAndHelpers(unittest.TestCase):
    def test_all_languages_have_identical_keys(self) -> None:
        ru_keys = set(i18n._STRINGS["ru"].keys())
        for lang in i18n.LANG_CODES:
            lang_keys = set(i18n._STRINGS[lang].keys())
            self.assertEqual(
                lang_keys,
                ru_keys,
                f"Key mismatch for language '{lang}': missing={ru_keys - lang_keys}, extra={lang_keys - ru_keys}",
            )

    def test_helpers_themes_and_icons(self) -> None:
        app = _ensure_app()
        self.assertTrue(is_dark_theme("Fusion Dark"))
        self.assertTrue(is_dark_theme("Windows 11 Dark"))
        self.assertFalse(is_dark_theme("Fusion Light"))

        for icon_name in (
            "settings", "exit", "update", "about",
            "paste", "formats", "folder", "folder-open",
            "download", "cancel", "restore", "trash", "save",
        ):
            self.assertTrue(os.path.exists(icon_path(icon_name, "Fusion Light")), icon_name)
            self.assertTrue(os.path.exists(icon_path(icon_name, "Fusion Dark")), icon_name)

        for theme in ("Fusion Light", "Fusion Dark", "Windows 11 Light", "Windows 11 Dark"):
            apply_theme(app, theme)


class TestFormatParser(unittest.TestCase):
    def test_parse_formats_groups_and_deduplicates(self) -> None:
        i18n.set_language("en")
        info = {
            "formats": [
                {"format_id": "18", "vcodec": "avc1.42001E", "acodec": "mp4a.40.2", "height": 360, "ext": "mp4", "filesize": 10_485_760},
                {"format_id": "137", "vcodec": "avc1.640028", "acodec": "none", "height": 1080, "ext": "mp4", "tbr": 2500, "filesize": 52_428_800},
                {"format_id": "137_low", "vcodec": "avc1.640028", "acodec": "none", "height": 1080, "ext": "mp4", "tbr": 1500, "filesize": 30_000_000},
                {"format_id": "248", "vcodec": "vp9", "acodec": "none", "height": 1080, "ext": "webm", "tbr": 2000},
                {"format_id": "251", "vcodec": "none", "acodec": "opus", "abr": 160, "ext": "webm", "filesize": 3_145_728},
            ]
        }
        parsed = FormatParser._parse_formats(info)
        labels = [item["label"] for item in parsed if not item.get("separator")]
        self.assertEqual(len(labels), 4)
        # Higher bitrate H.264 stream (format_id 137) kept over 137_low
        fmt_strs = [item["fmt_str"] for item in parsed if not item.get("separator")]
        self.assertIn("137+bestaudio/best", fmt_strs)
        self.assertNotIn("137_low+bestaudio/best", fmt_strs)

    def test_fmt_size(self) -> None:
        self.assertEqual(_fmt_size(None), "?")
        self.assertEqual(_fmt_size(512), "512 B")
        self.assertEqual(_fmt_size(2048), "2.0 KB")
        self.assertEqual(_fmt_size(1_048_576 * 5), "5.0 MB")
        self.assertEqual(_fmt_size(1_073_741_824 * 2), "2.0 GB")


class TestGuiSmoke(unittest.TestCase):
    def setUp(self) -> None:
        self.app = _ensure_app()
        self.tmpdir = tempfile.TemporaryDirectory()
        settings = QSettings(os.path.join(self.tmpdir.name, "gui.ini"), QSettings.Format.IniFormat)
        self.cfg = ConfigManager(settings=settings)
        i18n.set_language("ru")

    def tearDown(self) -> None:
        self.tmpdir.cleanup()

    def test_preset_merge_format(self) -> None:
        self.assertEqual(_preset_merge_format("preset_best_mp4"), "mp4")
        self.assertEqual(_preset_merge_format("preset_best_mkv"), "mkv")
        self.assertEqual(_preset_merge_format("preset_av1"), "mkv")
        self.assertIsNone(_preset_merge_format("preset_audio_mp3"))
        self.assertIsNone(_preset_merge_format("preset_video_1080p"))

    def test_main_window_formats_and_retranslate(self) -> None:
        win = MainWindow(self.app, self.cfg)
        tray = TrayIcon(self.app, win, self.cfg)
        win.set_tray_icon(tray)

        # Simulate parsed formats ready
        win._parse_seq = 1
        formats = [
            {"label": "Video", "separator": True},
            {"label": "  1080p — H.264 (MP4, 50.0 MB)", "fmt_str": "137+bestaudio/best", "merge_format": "mkv"},
        ]
        meta = {"title": "Test Video", "duration": 125, "uploader": "Tester", "thumbnail_bytes": b""}
        win._on_formats_ready(formats, meta, seq=1)

        self.assertTrue(win._using_parsed)
        self.assertEqual(win._last_title, "Test Video")
        self.assertEqual(win._format_combo.currentData()["fmt_str"], "137+bestaudio/best")

        # Stale seq should be ignored
        win._on_formats_ready([], {"title": "Stale"}, seq=0)
        self.assertEqual(win._last_title, "Test Video")

        # Changing URL resets back to presets and clears last title
        win._url_input.setText("https://example.com/other")
        self.assertFalse(win._using_parsed)
        self.assertEqual(win._last_title, "")

        # Cancelling a non-running or mocked download does not freeze UI
        win._cancel_download()
        self.assertEqual(win._status_lbl.text(), i18n.t("status_cancelled"))

        # Retranslate across supported languages
        for lang_code in ("tk", "uz", "en", "tr", "kk", "az", "ky", "de", "es"):
            i18n.set_language(lang_code)
            win.retranslate_ui()
            self.assertEqual(win._download_btn.text(), i18n.t("download"))

        # Settings dialog builds cleanly across themes
        dlg = SettingsDialog(self.cfg, self.app, win)
        self.assertIsNotNone(dlg)
        dlg.close()
        win._force_quit()


if __name__ == "__main__":
    unittest.main()
