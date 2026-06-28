import json

from PyQt6.QtCore import QObject, QUrl, pyqtSignal
from PyQt6.QtNetwork import QNetworkAccessManager, QNetworkRequest, QNetworkReply, QSslSocket

CURRENT_VERSION = "1.2.6"

# Replace with your actual GitHub repository ("owner/repo") when you publish.
# The updater calls the GitHub Releases API to find the latest tag.
GITHUB_REPO = "JusiX/JusiXDownloader"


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
            self.check_failed.emit("SSL not available")
            return
        url = QUrl(f"https://api.github.com/repos/{GITHUB_REPO}/releases/latest")
        request = QNetworkRequest(url)
        request.setHeader(
            QNetworkRequest.KnownHeaders.UserAgentHeader,
            "JusiXDownloader-UpdateChecker",
        )
        request.setTransferTimeout(10_000)
        reply = self._nam.get(request)
        reply.sslErrors.connect(reply.ignoreSslErrors)
        reply.finished.connect(lambda: self._on_app_reply(reply))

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
        reply.sslErrors.connect(reply.ignoreSslErrors)
        reply.finished.connect(lambda: self._on_ytdlp_reply(reply))

    # ------------------------------------------------------------------
    # Private slots
    # ------------------------------------------------------------------

    def _on_app_reply(self, reply: QNetworkReply) -> None:
        reply.deleteLater()
        if reply.error() != QNetworkReply.NetworkError.NoError:
            self.check_failed.emit(f"Ошибка сети: {reply.errorString()}")
            return

        try:
            data = json.loads(reply.readAll().data().decode("utf-8"))
            latest: str = data.get("tag_name", "").lstrip("v")
            html_url: str = data.get("html_url", "")
            if self._version_gt(latest, CURRENT_VERSION):
                self.update_available.emit(latest, html_url)
            else:
                self.up_to_date.emit(CURRENT_VERSION)
        except Exception as exc:
            self.check_failed.emit(f"Ошибка разбора ответа: {exc}")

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
        def to_tuple(v: str):
            try:
                return tuple(int(x) for x in v.split("."))
            except ValueError:
                return (0,)
        return to_tuple(v1) > to_tuple(v2)
