from PyQt6.QtCore import QEventLoop, Qt
from PyQt6.QtWidgets import QMessageBox, QProgressDialog, QWidget

from core.ffmpeg_manager import FFmpegDownloadThread, detect_ffmpeg
from utils.helpers import apply_window_titlebar_theme
from utils.i18n import t


def format_ffmpeg_status() -> tuple[bool, str, str]:
    """Return (found, source, human_readable_status) for the current ffmpeg state."""
    found, source, path = detect_ffmpeg()
    if source == "system":
        return True, source, t("ffmpeg_status_system", path)
    if source == "local":
        return True, source, t("ffmpeg_status_local", path)
    if source == "bundled":
        return True, source, t("ffmpeg_status_bundled", path)
    return False, "missing", t("ffmpeg_status_missing")


def install_ffmpeg_with_dialog(parent: QWidget | None = None) -> bool:
    """
    Download and extract ffmpeg while displaying a modal progress dialog.
    Returns True if installation succeeded, False if cancelled or failed.
    """
    progress_dlg = QProgressDialog(
        t("ffmpeg_downloading", 0),
        t("ffmpeg_cancel"),
        0,
        100,
        parent,
    )
    progress_dlg.setWindowTitle(t("ffmpeg_dl_title"))
    progress_dlg.setWindowModality(Qt.WindowModality.WindowModal)
    progress_dlg.setMinimumDuration(0)
    progress_dlg.setAutoClose(False)
    progress_dlg.setAutoReset(False)
    progress_dlg.setMinimumWidth(400)
    progress_dlg.setValue(0)
    if parent is not None and hasattr(parent, "_config"):
        apply_window_titlebar_theme(progress_dlg, parent._config.get_theme())

    thread = FFmpegDownloadThread()
    loop = QEventLoop(progress_dlg)
    result = {"ok": False, "error": "", "cancelled": False}

    def _on_progress(pct: int, msg: str) -> None:
        progress_dlg.setLabelText(msg)
        if pct < 0:
            progress_dlg.setRange(0, 0)
        else:
            if progress_dlg.maximum() == 0:
                progress_dlg.setRange(0, 100)
            progress_dlg.setValue(pct)

    def _on_finished(_path: str) -> None:
        result["ok"] = True
        loop.quit()

    def _on_error(msg: str) -> None:
        result["error"] = msg
        loop.quit()

    def _on_cancelled() -> None:
        result["cancelled"] = True
        thread.stop()
        loop.quit()

    thread.progress.connect(_on_progress)
    thread.finished.connect(_on_finished)
    thread.error.connect(_on_error)
    progress_dlg.canceled.connect(_on_cancelled)

    progress_dlg.show()
    thread.start()
    loop.exec()

    if thread.isRunning():
        thread.stop()
        thread.wait()
    thread.deleteLater()
    progress_dlg.close()
    progress_dlg.deleteLater()

    if result["ok"]:
        QMessageBox.information(parent, t("ffmpeg_dl_title"), t("ffmpeg_installed"))
        return True
    if result["error"] and not result["cancelled"]:
        QMessageBox.critical(
            parent,
            t("ffmpeg_dl_title"),
            t("ffmpeg_install_fail", result["error"]),
        )
    return False
