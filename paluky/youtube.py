"""Fetching a video from a YouTube link, with yt-dlp. Only YouTube addresses are accepted.

YouTube changes often. If links stop working, update the downloader:
    pip install -U "yt-dlp[default]" deno
"""
import re
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from . import config, media

HOSTS = {"youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com", "youtu.be"}
_ID = re.compile(r"[A-Za-z0-9_-]{11}")


class LinkError(RuntimeError):
    pass


def clean(link: str) -> str:
    """The plain address of one video. LinkError for anything that isn't a YouTube video link."""
    link = (link or "").strip()
    if link and "://" not in link:
        link = "https://" + link
    try:
        parts = urlsplit(link)
        host = (parts.hostname or "").lower()
    except ValueError:
        raise LinkError("That isn't a YouTube video link.") from None
    if parts.scheme not in ("http", "https") or host not in HOSTS or "@" in parts.netloc:
        raise LinkError("That isn't a YouTube video link.")
    pieces = [p for p in parts.path.split("/") if p]
    video = ""
    if host == "youtu.be" and pieces:
        video = pieces[0]
    elif pieces[:1] == ["watch"]:
        video = (parse_qs(parts.query).get("v") or [""])[0]
    elif len(pieces) >= 2 and pieces[0] in ("shorts", "live", "embed"):
        video = pieces[1]
    if not _ID.fullmatch(video):
        raise LinkError("That isn't a link to one YouTube video.")
    return f"https://www.youtube.com/watch?v={video}"


def _explain(text: str) -> str:
    low = text.lower()
    if "private" in low:
        return "That video is private."
    if "sign in" in low or "bot" in low:
        return ("YouTube refused the download and asked for a sign-in. Try again later, or download the video "
                "yourself and drop the file in.")
    if "unavailable" in low:
        return "YouTube says that video is unavailable."
    return f"YouTube download failed: {text.replace('ERROR: ', '')[:240]}"


def download(link: str, folder: Path, progress=lambda p: None, stop=lambda: False) -> tuple:
    """Saves the video into `folder`. Returns (file, title)."""
    import yt_dlp
    from yt_dlp.utils import DownloadCancelled, DownloadError

    def hook(d):
        if stop():
            raise DownloadCancelled("Stopped.")
        if d.get("status") == "downloading":
            total = d.get("total_bytes") or d.get("total_bytes_estimate")
            if total:
                progress(min(0.99, d.get("downloaded_bytes", 0) / total))

    refused = []

    def suitable(info, *, incomplete=False):
        if info.get("is_live"):
            refused.append("Live streams can't be captioned. Try again when it has ended.")
        elif (info.get("duration") or 0) > config.MAX_SECONDS:
            refused.append(f"That video is longer than {config.MAX_SECONDS // 3600} hours.")
        return refused[-1] if refused else None

    options = {
        "format": "bv*[height<=1080][vcodec^=avc1]+ba[ext=m4a]/bv*[height<=1080]+ba/b[height<=1080]/b",
        "merge_output_format": "mp4", "outtmpl": str(folder / "source.%(ext)s"), "noplaylist": True,
        "ffmpeg_location": media.ffmpeg(), "progress_hooks": [hook], "match_filter": suitable,
        "quiet": True, "no_warnings": True, "noprogress": True, "max_filesize": config.MAX_BYTES,
        "overwrites": True, "retries": 5, "socket_timeout": 30,
    }
    try:
        with yt_dlp.YoutubeDL(options) as ydl:
            info = ydl.extract_info(clean(link), download=True)
    except DownloadCancelled:
        raise LinkError("Stopped.") from None
    except DownloadError as e:
        raise LinkError("Stopped." if stop() else _explain(str(e))) from None
    if refused:
        raise LinkError(refused[-1])
    found = [p for p in folder.glob("source.*") if p.suffix.lower() in (".mp4", ".mkv", ".webm", ".mov")]
    if not found:
        raise LinkError("The download finished without a video file.")
    return max(found, key=lambda p: p.stat().st_size), str(info.get("title") or "YouTube video")
