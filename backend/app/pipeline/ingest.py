from __future__ import annotations

import shutil
import subprocess
from pathlib import Path
from urllib.parse import urlparse

ALLOWED_HOST_SUFFIXES = (
    "youtube.com",
    "youtu.be",
    "bilibili.com",
    "b23.tv",
)


class IngestError(RuntimeError):
    pass


def host_allowed(url: str) -> bool:
    host = (urlparse(url).hostname or "").lower()
    if host.startswith("www."):
        host = host[4:]
    return any(host == suffix or host.endswith("." + suffix) for suffix in ALLOWED_HOST_SUFFIXES)


def project_dir(data_dir: Path, project_id: str) -> Path:
    path = data_dir / "projects" / project_id
    path.mkdir(parents=True, exist_ok=True)
    (path / "clips").mkdir(exist_ok=True)
    return path


def probe_duration(video_path: Path) -> float:
    result = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(video_path),
        ],
        check=False,
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        raise IngestError(result.stderr.strip() or "ffprobe failed")
    try:
        return float(result.stdout.strip())
    except ValueError as exc:
        raise IngestError("Could not read duration") from exc


def ensure_mp4(src: Path, dest: Path) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    if src.suffix.lower() == ".mp4":
        if src.resolve() != dest.resolve():
            shutil.copy2(src, dest)
        return dest
    cmd = [
        "ffmpeg",
        "-y",
        "-i",
        str(src),
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-crf",
        "23",
        "-c:a",
        "aac",
        "-movflags",
        "+faststart",
        str(dest),
    ]
    result = subprocess.run(cmd, check=False, capture_output=True, text=True)
    if result.returncode != 0:
        raise IngestError(result.stderr[-400:] or "ffmpeg remux failed")
    return dest


def download_url(url: str, dest_dir: Path) -> tuple[Path, list[Path]]:
    if not host_allowed(url):
        raise IngestError("Only YouTube and Bilibili URLs are allowed")

    import yt_dlp

    dest_dir.mkdir(parents=True, exist_ok=True)
    outtmpl = str(dest_dir / "source.%(ext)s")
    options = {
        "format": "bv*[height<=1080]+ba/b[height<=1080]/b",
        "outtmpl": outtmpl,
        "merge_output_format": "mp4",
        "noplaylist": True,
        "writesubtitles": True,
        "writeautomaticsub": True,
        "subtitleslangs": ["en", "en-US", "en-GB", "zh", "zh-Hans", "zh-CN", "zh-Hant"],
        "subtitlesformat": "vtt",
        "quiet": True,
        "no_warnings": True,
    }
    try:
        with yt_dlp.YoutubeDL(options) as ydl:
            ydl.extract_info(url, download=True)
    except Exception as exc:  # yt-dlp raises many subclasses
        raise IngestError(f"Download failed: {exc}") from exc

    videos = [
        path
        for path in dest_dir.iterdir()
        if path.suffix.lower() in {".mp4", ".mkv", ".webm", ".mov"} and path.name.startswith("source")
    ]
    if not videos:
        raise IngestError("yt-dlp finished but no video file was written")
    video = videos[0]
    mp4 = dest_dir / "source.mp4"
    if video.resolve() != mp4.resolve():
        ensure_mp4(video, mp4)
    captions = [
        path
        for path in dest_dir.iterdir()
        if path.suffix.lower() in {".vtt", ".srt"}
    ]
    return mp4, captions
