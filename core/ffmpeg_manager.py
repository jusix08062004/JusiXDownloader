import os
import platform
import shutil
import stat
import sys
import tarfile
import tempfile
import urllib.request
import zipfile
from pathlib import Path
from typing import Optional

from PyQt6.QtCore import QStandardPaths, QThread, pyqtSignal

from utils.helpers import get_resource_path, get_ssl_context
from utils.i18n import t

_FFMPEG_URLS: dict[tuple[str, str], tuple[str, str]] = {
    ("win32", "64"): (
        "https://github.com/yt-dlp/FFmpeg-Builds/releases/download/latest/ffmpeg-master-latest-win64-gpl.zip",
        "zip",
    ),
    ("win32", "32"): (
        "https://github.com/yt-dlp/FFmpeg-Builds/releases/download/latest/ffmpeg-master-latest-win32-gpl.zip",
        "zip",
    ),
    ("linux", "64"): (
        "https://github.com/yt-dlp/FFmpeg-Builds/releases/download/latest/ffmpeg-master-latest-linux64-gpl.tar.xz",
        "tar.xz",
    ),
    ("linux", "arm64"): (
        "https://github.com/yt-dlp/FFmpeg-Builds/releases/download/latest/ffmpeg-master-latest-linuxarm64-gpl.tar.xz",
        "tar.xz",
    ),
}


def _exe_name(base: str) -> str:
    return f"{base}.exe" if sys.platform == "win32" else base


def get_ffmpeg_dir() -> str:
    """Return the local directory used to store managed ffmpeg binaries."""
    base = QStandardPaths.writableLocation(
        QStandardPaths.StandardLocation.AppLocalDataLocation
    )
    if not base:
        base = str(Path.home() / ".jusix_downloader")
    return os.path.normpath(os.path.join(base, "ffmpeg"))


def _platform_arch() -> str:
    machine = platform.machine().lower()
    if machine in ("arm64", "aarch64"):
        return "arm64"
    if sys.maxsize > 2**32:
        return "64"
    return "32"


def get_ffmpeg_download_spec() -> Optional[tuple[str, str]]:
    """Return (url, archive_type) for the current OS/architecture, or None."""
    plat = "win32" if sys.platform == "win32" else ("linux" if sys.platform.startswith("linux") else sys.platform)
    return _FFMPEG_URLS.get((plat, _platform_arch()))


def detect_ffmpeg() -> tuple[bool, str, str]:
    """
    Automatically detect ffmpeg.

    Returns (found, source, path):
      - source: 'system' | 'local' | 'bundled' | 'missing'
      - path:   full path to the ffmpeg executable (or '' if missing)
    """
    sys_path = shutil.which("ffmpeg")
    if sys_path:
        return True, "system", os.path.normpath(sys_path)

    exe = _exe_name("ffmpeg")

    local_path = os.path.normpath(os.path.join(get_ffmpeg_dir(), exe))
    if os.path.isfile(local_path):
        return True, "local", local_path

    bundled_candidates = [
        get_resource_path(exe),
        get_resource_path(os.path.join("ffmpeg", exe)),
        get_resource_path(os.path.join("bin", exe)),
    ]
    for candidate in bundled_candidates:
        norm = os.path.normpath(candidate)
        if os.path.isfile(norm):
            return True, "bundled", norm

    return False, "missing", ""


def is_local_ffmpeg_installed() -> bool:
    """Return True if a locally managed ffmpeg binary exists in get_ffmpeg_dir()."""
    return os.path.isfile(os.path.join(get_ffmpeg_dir(), _exe_name("ffmpeg")))


def remove_local_ffmpeg() -> bool:
    """
    Remove locally managed ffmpeg/ffprobe binaries.
    Never modifies system PATH or external installations.
    Returns True if any local file was removed.
    """
    target_dir = get_ffmpeg_dir()
    removed = False
    for name in (_exe_name("ffmpeg"), _exe_name("ffprobe")):
        path = os.path.join(target_dir, name)
        if os.path.isfile(path):
            os.remove(path)
            removed = True
    try:
        if os.path.isdir(target_dir) and not os.listdir(target_dir):
            os.rmdir(target_dir)
    except OSError:
        pass
    return removed


class FFmpegCancelled(Exception):
    """Raised internally when the user cancels ffmpeg download."""


class FFmpegDownloadThread(QThread):
    """
    Downloads and extracts ffmpeg + ffprobe into get_ffmpeg_dir().

    Signals
    -------
    progress(percent, status_text)
        percent == -1 means indeterminate.
    finished(installed_path)
    error(message)
    """

    progress = pyqtSignal(int, str)
    finished = pyqtSignal(str)
    error = pyqtSignal(str)

    def __init__(self, target_dir: Optional[str] = None) -> None:
        super().__init__()
        self._target_dir = target_dir or get_ffmpeg_dir()
        self._is_running = True

    def stop(self) -> None:
        self._is_running = False
        self.requestInterruption()

    def _check_cancelled(self) -> None:
        if not self._is_running or self.isInterruptionRequested():
            raise FFmpegCancelled()

    def run(self) -> None:
        spec = get_ffmpeg_download_spec()
        if not spec:
            self.error.emit(t("ffmpeg_unsupported_os"))
            return

        url, archive_type = spec
        suffix = ".zip" if archive_type == "zip" else ".tar.xz"
        tmp_archive = ""

        try:
            os.makedirs(self._target_dir, exist_ok=True)
            fd, tmp_archive = tempfile.mkstemp(prefix="jusix_ffmpeg_", suffix=suffix)
            os.close(fd)

            self.progress.emit(0, t("ffmpeg_downloading", 0))
            self._download_file(url, tmp_archive)
            self._check_cancelled()

            self.progress.emit(95, t("ffmpeg_extracting"))
            self._extract_binaries(tmp_archive, archive_type, self._target_dir)
            self._check_cancelled()

            ffmpeg_exe = os.path.join(self._target_dir, _exe_name("ffmpeg"))
            if not os.path.isfile(ffmpeg_exe):
                raise RuntimeError(t("ffmpeg_extract_missing"))

            self.progress.emit(100, t("ffmpeg_installed"))
            self.finished.emit(ffmpeg_exe)

        except FFmpegCancelled:
            return
        except Exception as exc:
            if self._is_running and not self.isInterruptionRequested():
                self.error.emit(str(exc))
        finally:
            if tmp_archive and os.path.exists(tmp_archive):
                try:
                    os.remove(tmp_archive)
                except OSError:
                    pass

    def _download_file(self, url: str, dest_path: str) -> None:
        req = urllib.request.Request(
            url,
            headers={"User-Agent": "JusiXDownloader-FFmpegInstaller"},
        )
        with urllib.request.urlopen(req, timeout=30, context=get_ssl_context()) as resp:
            total_hdr = resp.headers.get("Content-Length")
            total = int(total_hdr) if total_hdr and total_hdr.isdigit() else 0
            downloaded = 0
            chunk_size = 65536

            with open(dest_path, "wb") as out:
                while True:
                    self._check_cancelled()
                    chunk = resp.read(chunk_size)
                    if not chunk:
                        break
                    out.write(chunk)
                    downloaded += len(chunk)
                    if total > 0:
                        pct = min(94, int(downloaded * 94 / total))
                        self.progress.emit(pct, t("ffmpeg_downloading", pct))
                    else:
                        self.progress.emit(-1, t("ffmpeg_downloading_indet"))

    @staticmethod
    def _extract_binaries(archive_path: str, archive_type: str, target_dir: str) -> None:
        wanted = {_exe_name("ffmpeg"), _exe_name("ffprobe")}
        os.makedirs(target_dir, exist_ok=True)

        if archive_type == "zip":
            with zipfile.ZipFile(archive_path, "r") as zf:
                for info in zf.infolist():
                    if info.is_dir():
                        continue
                    base = os.path.basename(info.filename)
                    if base not in wanted:
                        continue
                    with zf.open(info, "r") as src:
                        _write_binary_atomically(src, os.path.join(target_dir, base))
        elif archive_type == "tar.xz":
            with tarfile.open(archive_path, "r:xz") as tf:
                for member in tf.getmembers():
                    if not member.isfile():
                        continue
                    base = os.path.basename(member.name)
                    if base not in wanted:
                        continue
                    src = tf.extractfile(member)
                    if src is not None:
                        with src:
                            _write_binary_atomically(src, os.path.join(target_dir, base))
        else:
            raise ValueError(f"Unsupported archive type: {archive_type}")


def _write_binary_atomically(src_stream, dest_path: str) -> None:
    tmp_dest = f"{dest_path}.tmp"
    try:
        with open(tmp_dest, "wb") as dst:
            shutil.copyfileobj(src_stream, dst, length=65536)
        if sys.platform != "win32":
            os.chmod(
                tmp_dest,
                stat.S_IRWXU | stat.S_IRGRP | stat.S_IXGRP | stat.S_IROTH | stat.S_IXOTH,
            )
        os.replace(tmp_dest, dest_path)
    except Exception:
        if os.path.exists(tmp_dest):
            try:
                os.remove(tmp_dest)
            except OSError:
                pass
        raise
