import io
import json
import os
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import MagicMock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from PyQt6.QtCore import QByteArray, QSettings
from PyQt6.QtNetwork import QNetworkReply
from PyQt6.QtWidgets import QApplication

from core.config_manager import ConfigManager
from core.downloader import DownloadCancelled, DownloadThread
import core.ffmpeg_manager as ffmpeg_manager
from core.ffmpeg_manager import FFmpegDownloadThread, _exe_name
from core.updater import CURRENT_VERSION, Updater
import utils.i18n as i18n


def _ensure_app() -> QApplication:
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app


class TestConfigManager(unittest.TestCase):
    def setUp(self) -> None:
        _ensure_app()
        self.tmpdir = tempfile.TemporaryDirectory()
        ini_path = os.path.join(self.tmpdir.name, "test.ini")
        settings = QSettings(ini_path, QSettings.Format.IniFormat)
        self.cfg = ConfigManager(settings=settings)

    def tearDown(self) -> None:
        self.tmpdir.cleanup()

    def test_defaults_and_persistence(self) -> None:
        self.assertEqual(self.cfg.get_theme(), "Fusion Light")
        self.assertEqual(self.cfg.get_language(), "ru")
        self.assertTrue(self.cfg.get_minimize_to_tray())
        self.assertTrue(self.cfg.get_show_notifications())
        self.assertEqual(self.cfg.get_speed_limit_kb(), 0)

        self.cfg.set_theme("Fusion Dark")
        self.cfg.set_language("en")
        self.cfg.set_minimize_to_tray(False)
        self.cfg.set_show_notifications(False)
        self.cfg.set_speed_limit_kb(512)

        self.assertEqual(self.cfg.get_theme(), "Fusion Dark")
        self.assertEqual(self.cfg.get_language(), "en")
        self.assertFalse(self.cfg.get_minimize_to_tray())
        self.assertFalse(self.cfg.get_show_notifications())
        self.assertEqual(self.cfg.get_speed_limit_kb(), 512)

    def test_download_path_validation(self) -> None:
        valid_dir = os.path.join(self.tmpdir.name, "downloads")
        os.makedirs(valid_dir, exist_ok=True)
        self.cfg.set_download_path(valid_dir)
        self.assertEqual(self.cfg.get_download_path(), valid_dir)

        # Non-existent path is ignored by setter
        self.cfg.set_download_path(os.path.join(self.tmpdir.name, "missing"))
        self.assertEqual(self.cfg.get_download_path(), valid_dir)


class TestUpdater(unittest.TestCase):
    def setUp(self) -> None:
        _ensure_app()
        i18n.set_language("en")

    def test_version_gt(self) -> None:
        self.assertTrue(Updater._version_gt("1.2.8", "1.2.7"))
        self.assertTrue(Updater._version_gt("v1.3.0", "1.2.7"))
        self.assertTrue(Updater._version_gt("1.2.8-rc1", "1.2.7"))
        self.assertTrue(Updater._version_gt("2026.08.20", "2026.08.19"))
        self.assertFalse(Updater._version_gt("1.2.7", "1.2.7"))
        self.assertFalse(Updater._version_gt("1.2.6", "1.2.7"))

    def _make_reply(self, payload: dict, error=QNetworkReply.NetworkError.NoError, err_str=""):
        reply = MagicMock(spec=QNetworkReply)
        reply.error.return_value = error
        reply.errorString.return_value = err_str
        reply.readAll.return_value = QByteArray(json.dumps(payload).encode("utf-8"))
        return reply

    def test_on_app_reply_update_available(self) -> None:
        updater = Updater()
        results = []
        updater.update_available.connect(lambda v, u: results.append((v, u)))

        reply = self._make_reply({
            "tag_name": "v9.9.9",
            "html_url": "https://github.com/jusix08062004/JusiXDownloader/releases/tag/v9.9.9",
        })
        updater._on_app_reply(reply)
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0][0], "9.9.9")
        self.assertIn("releases/tag/v9.9.9", results[0][1])

    def test_on_app_reply_up_to_date(self) -> None:
        updater = Updater()
        results = []
        updater.up_to_date.connect(lambda v: results.append(v))

        reply = self._make_reply({"tag_name": f"v{CURRENT_VERSION}", "html_url": ""})
        updater._on_app_reply(reply)
        self.assertEqual(results, [CURRENT_VERSION])

    def test_on_app_reply_network_error_localized(self) -> None:
        updater = Updater()
        errors = []
        updater.check_failed.connect(lambda msg: errors.append(msg))

        reply = self._make_reply({}, error=QNetworkReply.NetworkError.TimeoutError, err_str="Timed out")
        updater._on_app_reply(reply)
        self.assertEqual(errors, ["Network error: Timed out"])


class TestDownloadThread(unittest.TestCase):
    def setUp(self) -> None:
        _ensure_app()
        i18n.set_language("en")
        self.tmpdir = tempfile.TemporaryDirectory()

    def tearDown(self) -> None:
        self.tmpdir.cleanup()

    @patch("core.downloader.get_ffmpeg_path", return_value="C:/fake/ffmpeg/ffmpeg.exe")
    def test_build_ydl_options_respects_merge_format(self, _mock_ffmpeg) -> None:
        dl_mp4 = DownloadThread("https://example.com/v", "best", self.tmpdir.name, 100, merge_format="mp4")
        opts_mp4 = dl_mp4.build_ydl_options()
        self.assertEqual(opts_mp4["merge_output_format"], "mp4")
        self.assertEqual(opts_mp4["ffmpeg_location"], "C:/fake/ffmpeg")
        self.assertEqual(opts_mp4["ratelimit"], 100 * 1024)
        self.assertTrue(opts_mp4["noplaylist"])
        self.assertNotIn("postprocessors", opts_mp4)

        pp = [{"key": "FFmpegExtractAudio", "preferredcodec": "mp3", "preferredquality": "192"}]
        dl_audio = DownloadThread(
            "https://example.com/v", "bestaudio", self.tmpdir.name, 0, merge_format=None, postprocessors=pp
        )
        opts_audio = dl_audio.build_ydl_options()
        self.assertNotIn("merge_output_format", opts_audio)
        self.assertEqual(opts_audio["ffmpeg_location"], "C:/fake/ffmpeg")
        self.assertEqual(opts_audio["postprocessors"], pp)
        self.assertNotIn("ratelimit", opts_audio)

    @patch("core.downloader.get_ffmpeg_path", return_value="")
    def test_build_ydl_options_without_ffmpeg(self, _mock_ffmpeg) -> None:
        dl = DownloadThread("https://example.com/v", "best", self.tmpdir.name, 0, merge_format="mp4")
        opts = dl.build_ydl_options()
        self.assertNotIn("merge_output_format", opts)
        self.assertNotIn("ffmpeg_location", opts)

    def test_progress_hook_strips_ansi_and_cancels(self) -> None:
        dl = DownloadThread("https://example.com/v", "best", self.tmpdir.name)
        emitted = []
        dl.progress.connect(lambda p, s, sp, eta: emitted.append((p, s, sp, eta)))

        dl._progress_hook({
            "status": "downloading",
            "downloaded_bytes": 50,
            "total_bytes": 100,
            "_speed_str": "\x1b[32m1.2MiB/s\x1b[0m",
            "_eta_str": "\x1b[33m00:05\x1b[0m",
        })
        self.assertEqual(len(emitted), 1)
        self.assertAlmostEqual(emitted[0][0], 50.0)
        self.assertEqual(emitted[0][2], "1.2MiB/s")
        self.assertEqual(emitted[0][3], "00:05")

        dl.stop()
        with self.assertRaises(DownloadCancelled):
            dl._progress_hook({"status": "downloading"})


class TestFFmpegManager(unittest.TestCase):
    def setUp(self) -> None:
        _ensure_app()
        i18n.set_language("en")
        self.tmpdir = tempfile.TemporaryDirectory()
        self.local_dir = os.path.join(self.tmpdir.name, "ffmpeg")

    def tearDown(self) -> None:
        self.tmpdir.cleanup()

    def test_detect_system_local_and_missing(self) -> None:
        with patch("core.ffmpeg_manager.shutil.which", return_value="/usr/bin/ffmpeg"):
            found, src, path = ffmpeg_manager.detect_ffmpeg()
            self.assertEqual((found, src, path), (True, "system", os.path.normpath("/usr/bin/ffmpeg")))

        os.makedirs(self.local_dir, exist_ok=True)
        local_exe = os.path.join(self.local_dir, _exe_name("ffmpeg"))
        with open(local_exe, "wb") as f:
            f.write(b"fake-ffmpeg")

        with patch("core.ffmpeg_manager.shutil.which", return_value=None), \
             patch("core.ffmpeg_manager.get_ffmpeg_dir", return_value=self.local_dir):
            found, src, path = ffmpeg_manager.detect_ffmpeg()
            self.assertEqual((found, src, path), (True, "local", local_exe))
            self.assertTrue(ffmpeg_manager.is_local_ffmpeg_installed())

            removed = ffmpeg_manager.remove_local_ffmpeg()
            self.assertTrue(removed)
            self.assertFalse(ffmpeg_manager.is_local_ffmpeg_installed())

            found2, src2, path2 = ffmpeg_manager.detect_ffmpeg()
            self.assertEqual((found2, src2, path2), (False, "missing", ""))

    def test_download_and_extract_zip_safely(self) -> None:
        buf = io.BytesIO()
        ffmpeg_bin = _exe_name("ffmpeg")
        ffprobe_bin = _exe_name("ffprobe")
        with zipfile.ZipFile(buf, "w") as zf:
            zf.writestr(f"ffmpeg-master/bin/{ffmpeg_bin}", b"FFMPEG-BIN")
            zf.writestr(f"ffmpeg-master/bin/{ffprobe_bin}", b"FFPROBE-BIN")
            zf.writestr("../../evil.exe", b"MALICIOUS")
            zf.writestr("ffmpeg-master/README.txt", b"readme")
        zip_bytes = buf.getvalue()

        mock_resp = MagicMock()
        mock_resp.headers = {"Content-Length": str(len(zip_bytes))}
        mock_resp.read = MagicMock(side_effect=[zip_bytes[:64], zip_bytes[64:], b""])
        mock_resp.__enter__ = MagicMock(return_value=mock_resp)
        mock_resp.__exit__ = MagicMock(return_value=False)

        installed_paths = []
        errors = []
        thread = FFmpegDownloadThread(target_dir=self.local_dir)
        thread.finished.connect(installed_paths.append)
        thread.error.connect(errors.append)

        with patch("core.ffmpeg_manager.get_ffmpeg_download_spec", return_value=("https://example.com/ffmpeg.zip", "zip")), \
             patch("core.ffmpeg_manager.urllib.request.urlopen", return_value=mock_resp):
            thread.run()

        self.assertEqual(errors, [])
        self.assertEqual(len(installed_paths), 1)
        self.assertTrue(os.path.isfile(os.path.join(self.local_dir, ffmpeg_bin)))
        self.assertTrue(os.path.isfile(os.path.join(self.local_dir, ffprobe_bin)))
        self.assertFalse(os.path.exists(os.path.join(self.tmpdir.name, "evil.exe")))
        self.assertFalse(os.path.exists(os.path.join(self.local_dir, "README.txt")))


if __name__ == "__main__":
    unittest.main()
