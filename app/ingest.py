"""Get the source video into the job folder: an upload, or a URL via yt-dlp."""
from __future__ import annotations

import shutil
from pathlib import Path

VIDEO_EXTS = {".mp4", ".mov", ".mkv", ".webm", ".m4v", ".avi", ".mpeg", ".mpg"}


class IngestError(RuntimeError):
    """Something the person running the app can act on."""


def save_upload(upload_path: Path, work_dir: Path, original_name: str | None) -> Path:
    suffix = Path(original_name or upload_path.name).suffix.lower()
    if suffix and suffix not in VIDEO_EXTS:
        raise IngestError(f"Unsupported file type {suffix}. Upload mp4, mov, mkv or webm.")
    target = work_dir / f"source{suffix or '.mp4'}"
    work_dir.mkdir(parents=True, exist_ok=True)
    shutil.move(str(upload_path), target)
    return target


def download_url(url: str, work_dir: Path, cookies_file: str | None = None) -> Path:
    """Pull a video from a link with yt-dlp. Falls back with a clear message."""
    try:
        from yt_dlp import YoutubeDL
    except ImportError as exc:  # pragma: no cover - dependency is in requirements
        raise IngestError(
            "Link downloads need yt-dlp: pip install yt-dlp. "
            "Uploading a file works without it."
        ) from exc

    work_dir.mkdir(parents=True, exist_ok=True)
    outtmpl = str(work_dir / "source.%(ext)s")
    options = {
        "outtmpl": outtmpl,
        "format": "bv*[height<=1080][ext=mp4]+ba[ext=m4a]/b[height<=1080]/bv*+ba/b",
        "merge_output_format": "mp4",
        "quiet": True,
        "noprogress": True,
        "noplaylist": True,
        "restrictfilenames": True,
        "socket_timeout": 30,
        "retries": 2,
    }
    if cookies_file:
        options["cookiefile"] = cookies_file
    try:
        with YoutubeDL(options) as ydl:
            ydl.download([url])
    except Exception as exc:  # yt-dlp raises its own error types
        message = str(exc).splitlines()[0] if str(exc) else exc.__class__.__name__
        raise IngestError(
            "Could not download that link: "
            f"{message}. YouTube often blocks downloads from servers; "
            "upload the video file instead."
        ) from exc

    candidates = sorted(work_dir.glob("source.*"), key=lambda p: p.stat().st_size, reverse=True)
    for candidate in candidates:
        if candidate.suffix.lower() in VIDEO_EXTS:
            return candidate
    raise IngestError("The download finished but no video file was produced.")
