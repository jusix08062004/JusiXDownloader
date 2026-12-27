import json
import re

from PyQt6.QtCore import QObject, QUrl, pyqtSignal
from PyQt6.QtNetwork import QNetworkAccessManager, QNetworkRequest, QNetworkReply, QSslSocket

from utils.i18n import t

CURRENT_VERSION = "1.3.0"

# GitHub repository ("owner/repo") used by the Releases API update checker.
GITHUB_REPO = "jusix08062004/JusiXDownloader"


class Updater(QObject):
    """
    Async update checker.  Uses Qt's network stack so it never blocks the UI.

    Signals
    -------
    update_available(new_version, release_url)
    up_to_date(current_version)
    check_failed(error_message)
    ytdlp_update_available(new_yt_dlp_version)
    """

    update_available = pyqtSignal(str, str)
    up_to_date = pyqtSignal(str)
    check_failed = pyqtSignal(str)
    ytdlp_update_available = pyqtSignal(str)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._nam = QNetworkAccessManager(self)

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def check_app_update(self) -> None:
        """Checks GitHub Releases for a newer app version (non-blocking)."""
        if not QSslSocket.supportsSsl():
            self.check_failed.emit(t("update_ssl_unavailable"))
            return
        url = QUrl(f"https://api.github.com/repos/{GITHUB_REPO}/releases/latest")
        request = QNetworkRequest(url)
        request.setHeader(
            QNetworkRequest.KnownHeaders.UserAgentHeader,
            "JusiXDownloader-UpdateChecker",
        )
        request.setRawHeader(b"Accept", b"application/vnd.github+json")
        request.setTransferTimeout(10_000)
        reply = self._nam.get(request)
        reply.finished.connect(lambda r=reply: self._on_app_reply(r))

    def check_ytdlp_update(self) -> None:
        """Checks PyPI for a newer yt-dlp (non-blocking, fails silently)."""
        if not QSslSocket.supportsSsl():
            return
        url = QUrl("https://pypi.org/pypi/yt-dlp/json")
        request = QNetworkRequest(url)
        request.setHeader(
            QNetworkRequest.KnownHeaders.UserAgentHeader,
            "JusiXDownloader-UpdateChecker",
        )
        request.setTransferTimeout(10_000)
        reply = self._nam.get(request)
        reply.finished.connect(lambda r=reply: self._on_ytdlp_reply(r))

    # ------------------------------------------------------------------
    # Private slots
    # ------------------------------------------------------------------

    def _on_app_reply(self, reply: QNetworkReply) -> None:
        reply.deleteLater()
        if reply.error() != QNetworkReply.NetworkError.NoError:
            self.check_failed.emit(t("update_net_error", reply.errorString()))
            return

        try:
            data = json.loads(reply.readAll().data().decode("utf-8"))
            latest: str = (data.get("tag_name") or "").lstrip("vV").strip()
            html_url: str = data.get("html_url") or ""
            if not latest:
                self.check_failed.emit(t("update_parse_error", "empty tag_name"))
                return
            if self._version_gt(latest, CURRENT_VERSION):
                self.update_available.emit(latest, html_url)
            else:
                self.up_to_date.emit(CURRENT_VERSION)
        except Exception as exc:
            self.check_failed.emit(t("update_parse_error", str(exc)))

    def _on_ytdlp_reply(self, reply: QNetworkReply) -> None:
        reply.deleteLater()
        if reply.error() != QNetworkReply.NetworkError.NoError:
            return

        try:
            import yt_dlp
            data = json.loads(reply.readAll().data().decode("utf-8"))
            latest: str = data["info"]["version"]
            current: str = yt_dlp.version.__version__
            if self._version_gt(latest, current):
                self.ytdlp_update_available.emit(latest)
        except Exception:
            pass

    # ------------------------------------------------------------------

    @staticmethod
    def _version_gt(v1: str, v2: str) -> bool:
        def to_tuple(v: str) -> tuple[int, ...]:
            parts: list[int] = []
            for segment in v.strip().lstrip("vV").split("."):
                m = re.match(r"(\d+)", segment)
                if m:
                    parts.append(int(m.group(1)))
                else:
                    parts.append(0)
            return tuple(parts) or (0,)

        return to_tuple(v1) > to_tuple(v2)
