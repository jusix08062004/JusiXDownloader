import urllib.request
import yt_dlp
from PyQt6.QtCore import QThread, pyqtSignal

from utils.helpers import get_ssl_context
from utils.i18n import t


class FormatParser(QThread):
    """
    Fetches available formats and thumbnail for a URL (no download).
    Runs in a background thread.

    Signals
    -------
    formats_ready(formats_list, video_meta)
    error(message)
    """

    formats_ready = pyqtSignal(list, dict)
    error = pyqtSignal(str)

    def __init__(self, url: str) -> None:
        super().__init__()
        self.url = url

    def run(self) -> None:
        opts = {
            "quiet": True,
            "no_warnings": True,
            "skip_download": True,
            "noplaylist": True,
        }
        try:
            with yt_dlp.YoutubeDL(opts) as ydl:
                info = ydl.extract_info(self.url, download=False)

            if self.isInterruptionRequested():
                return

            if info and "entries" in info and not info.get("formats"):
                entries = [e for e in (info.get("entries") or []) if e]
                info = entries[0] if entries else None

            if not info:
                raise ValueError(t("fmt_unknown"))

            formats = self._parse_formats(info)

            thumbnail_url: str = info.get("thumbnail") or ""
            thumbnail_bytes: bytes = _fetch_thumbnail(thumbnail_url)

            if self.isInterruptionRequested():
                return

            meta = {
                "title":           info.get("title") or t("fmt_unknown"),
                "duration":        info.get("duration") or 0,
                "uploader":        info.get("uploader") or "",
                "thumbnail_url":   thumbnail_url,
                "thumbnail_bytes": thumbnail_bytes,
            }
            self.formats_ready.emit(formats, meta)

        except Exception as exc:
            if not self.isInterruptionRequested():
                self.error.emit(str(exc))

    # ------------------------------------------------------------------

    @staticmethod
    def _parse_formats(info: dict) -> list:
        raw = info.get("formats") or []

        video_by_key: dict = {}
        audio_by_key: dict = {}
        combined: list = []

        for fmt in raw:
            vcodec = (fmt.get("vcodec") or "none").lower()
            acodec = (fmt.get("acodec") or "none").lower()
            has_video = vcodec != "none"
            has_audio = acodec != "none"
            height = fmt.get("height")

            if has_video and has_audio:
                combined.append(fmt)
                continue

            if has_video and height:
                cf = _video_codec_family(vcodec)
                key = (height, cf)
                tbr = fmt.get("tbr") or 0
                existing = video_by_key.get(key)
                if not existing or tbr > (existing.get("tbr") or 0):
                    video_by_key[key] = {**fmt, "_cf": cf}

            elif has_audio and not has_video:
                af = _audio_codec_family(acodec, fmt.get("ext") or "")
                abr = fmt.get("abr") or 0
                existing = audio_by_key.get(af)
                if not existing or abr > (existing.get("abr") or 0):
                    audio_by_key[af] = {**fmt, "_af": af}

        result: list = []

        if combined:
            result.append({"label": t("fmt_combined"), "separator": True})
            for fmt in sorted(combined, key=lambda f: -(f.get("height") or 0)):
                height = fmt.get("height") or 0
                ext    = (fmt.get("ext") or "?").upper()
                size   = _fmt_size(fmt.get("filesize") or fmt.get("filesize_approx"))
                result.append({
                    "label":        f"  {height}p ({ext}, {size})",
                    "fmt_str":      str(fmt.get("format_id")),
                    "merge_format": None,
                    "has_video":    True,
                    "has_audio":    True,
                    "height":       height,
                })

        sorted_video = sorted(
            video_by_key.items(),
            key=lambda x: (-x[0][0], -(x[1].get("tbr") or 0)),
        )
        if sorted_video:
            result.append({"label": t("fmt_video"), "separator": True})
            for (height, cf), fmt in sorted_video:
                ext  = (fmt.get("ext") or "?").upper()
                size = _fmt_size(fmt.get("filesize") or fmt.get("filesize_approx"))
                fid  = str(fmt.get("format_id"))
                result.append({
                    "label":        f"  {height}p — {cf} ({ext}, {size})",
                    "fmt_str":      f"{fid}+bestaudio/best",
                    "merge_format": "mkv",
                    "has_video":    True,
                    "has_audio":    False,
                    "height":       height,
                })

        sorted_audio = sorted(
            audio_by_key.items(), key=lambda x: -(x[1].get("abr") or 0)
        )
        if sorted_audio:
            result.append({"label": t("fmt_audio_only"), "separator": True})
            for af, fmt in sorted_audio:
                abr  = fmt.get("abr") or 0
                ext  = (fmt.get("ext") or "?").upper()
                size = _fmt_size(fmt.get("filesize") or fmt.get("filesize_approx"))
                result.append({
                    "label":        f"{t('fmt_audio_prefix')} {af} {abr:.0f} kbps ({ext}, {size})",
                    "fmt_str":      str(fmt.get("format_id")),
                    "merge_format": None,
                    "has_video":    False,
                    "has_audio":    True,
                    "height":       None,
                })

        if not result and info.get("url"):
            ext = (info.get("ext") or "mp4").upper()
            result.append({
                "label":        f"  {t('preset_best_mp4')} ({ext})",
                "fmt_str":      "best",
                "merge_format": None,
                "has_video":    True,
                "has_audio":    True,
                "height":       info.get("height") or 0,
            })

        return result


# ------------------------------------------------------------------

def _fetch_thumbnail(url: str) -> bytes:
    if not url:
        return b""
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=8, context=get_ssl_context()) as resp:
            return resp.read()
    except Exception:
        return b""


def _video_codec_family(vcodec: str) -> str:
    if vcodec.startswith("av01"):        return "AV1"
    if vcodec.startswith(("vp9","vp09")): return "VP9"
    if vcodec.startswith(("avc1","h264")): return "H.264"
    return vcodec.split(".")[0].upper()[:6]


def _audio_codec_family(acodec: str, ext: str) -> str:
    if "mp4a"   in acodec: return "AAC"
    if "opus"   in acodec: return "Opus"
    if "mp3"    in acodec or ext == "mp3": return "MP3"
    if "vorbis" in acodec: return "Vorbis"
    return acodec.split(".")[0].upper()[:8]


def _fmt_size(size) -> str:
    if not size: return "?"
    size = int(size)
    if size >= 1_073_741_824: return f"{size / 1_073_741_824:.1f} GB"
    if size >= 1_048_576:     return f"{size / 1_048_576:.1f} MB"
    if size >= 1024:          return f"{size / 1024:.1f} KB"
    return f"{size} B"
