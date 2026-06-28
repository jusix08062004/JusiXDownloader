import os
import re

import yt_dlp
from PyQt6.QtCore import QThread, pyqtSignal

from utils.helpers import check_ffmpeg
from utils.i18n import t

# Strips ANSI colour-escape sequences that yt-dlp embeds in its string fields.
_ANSI = re.compile(r'\x1b\[[0-9;:]*[A-Za-z]')


def _strip(s: str) -> str:
    return _ANSI.sub('', s).strip()


class DownloadThread(QThread):
    """
    Runs yt-dlp in a background thread.

    Signals
    -------
    progress(percent, status_text, speed_str, eta_str)
        percent == -1 means indeterminate (no total size known).
    finished()
    error(message)
    """

    finished = pyqtSignal()
    error = pyqtSignal(str)
    progress = pyqtSignal(float, str, str, str)

    def __init__(
        self,
        url: str,
        fmt: str,
        save_path: str,
        speed_limit_kb: int = 0,
    ) -> None:
        super().__init__()
        self.url = url
        self.fmt = fmt
        self.save_path = save_path
        self.speed_limit_kb = speed_limit_kb
        self.is_running = True

    # ------------------------------------------------------------------

    def run(self) -> None:
        opts: dict = {
            "format": self.fmt,
            "outtmpl": os.path.join(self.save_path, "%(title)s.%(ext)s"),
            "progress_hooks": [self._progress_hook],
            "quiet": True,
            "no_warnings": True,
        }

        if check_ffmpeg():
            opts["merge_output_format"] = "mkv"

        if self.speed_limit_kb > 0:
            opts["ratelimit"] = self.speed_limit_kb * 1024

        try:
            with yt_dlp.YoutubeDL(opts) as ydl:
                self.progress.emit(0.0, t("dl_fetching"), "", "")
                info = ydl.extract_info(self.url, download=False)
                title = info.get("title", t("fmt_unknown"))
                self.progress.emit(0.0, t("dl_found", title), "", "")
                self.progress.emit(0.0, t("dl_starting"), "", "")
                ydl.download([self.url])

            self.progress.emit(100.0, t("dl_complete"), "", "")
            self.finished.emit()

        except Exception as exc:
            if self.is_running:
                self.error.emit(str(exc))

    # ------------------------------------------------------------------

    def _progress_hook(self, d: dict) -> None:
        if not self.is_running:
            raise Exception(t("dl_aborted"))

        status = d.get("status")

        if status == "downloading":
            downloaded = d.get("downloaded_bytes") or 0
            total = d.get("total_bytes") or d.get("total_bytes_estimate")

            percent = -1.0
            if total and total > 0:
                percent = downloaded / total * 100.0

            speed_str = _strip(d.get("_speed_str") or "")
            eta_str   = _strip(d.get("_eta_str")   or "")
            text = t("dl_progress", percent) if percent >= 0 else t("dl_in_progress")
            self.progress.emit(percent, text, speed_str, eta_str)

        elif status == "finished":
            self.progress.emit(99.0, t("dl_merging"), "", "")

    # ------------------------------------------------------------------

    def stop(self) -> None:
        self.is_running = False
