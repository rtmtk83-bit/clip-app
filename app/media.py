"""ffmpeg/ffprobe helpers: probing, audio extraction, frame grabs."""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path


class MediaError(RuntimeError):
    pass


def require_ffmpeg() -> None:
    for binary in ("ffmpeg", "ffprobe"):
        if shutil.which(binary) is None:
            raise MediaError(
                f"{binary} was not found on PATH. Install ffmpeg first "
                "(Ubuntu: sudo apt install ffmpeg, macOS: brew install ffmpeg)."
            )


def run(cmd: list[str], *, timeout: int | None = None) -> subprocess.CompletedProcess:
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    if proc.returncode != 0:
        tail = (proc.stderr or "").strip().splitlines()[-6:]
        raise MediaError("command failed: " + " ".join(cmd[:6]) + " ... " + " | ".join(tail))
    return proc


def probe(media_path: Path) -> dict:
    """Return duration, size, fps and whether the file has audio."""
    require_ffmpeg()
    proc = run([
        "ffprobe", "-v", "error", "-print_format", "json",
        "-show_format", "-show_streams", str(media_path),
    ])
    data = json.loads(proc.stdout or "{}")
    streams = data.get("streams", [])
    video = next((s for s in streams if s.get("codec_type") == "video"), None)
    audio = next((s for s in streams if s.get("codec_type") == "audio"), None)
    if video is None:
        raise MediaError("That file has no video stream.")
    duration = 0.0
    for candidate in (data.get("format", {}).get("duration"), video.get("duration")):
        try:
            duration = float(candidate)
            break
        except (TypeError, ValueError):
            continue
    fps = 0.0
    rate = video.get("avg_frame_rate") or video.get("r_frame_rate") or "0/1"
    try:
        num, den = rate.split("/")
        fps = float(num) / float(den) if float(den) else 0.0
    except (ValueError, ZeroDivisionError):
        fps = 0.0
    return {
        "duration": duration,
        "width": int(video.get("width") or 0),
        "height": int(video.get("height") or 0),
        "fps": round(fps, 3),
        "has_audio": audio is not None,
        "video_codec": video.get("codec_name"),
        "audio_codec": (audio or {}).get("codec_name"),
        "bytes": int(data.get("format", {}).get("size") or 0),
    }


def extract_audio(media_path: Path, wav_path: Path) -> Path:
    """16 kHz mono WAV, which is what Whisper wants."""
    wav_path.parent.mkdir(parents=True, exist_ok=True)
    run([
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-i", str(media_path), "-vn", "-ac", "1", "-ar", "16000",
        "-c:a", "pcm_s16le", str(wav_path),
    ])
    return wav_path


def grab_frame(media_path: Path, at_seconds: float, out_path: Path) -> Path | None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        run([
            "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
            "-ss", f"{max(at_seconds, 0):.2f}", "-i", str(media_path),
            "-frames:v", "1", "-q:v", "3", str(out_path),
        ])
    except MediaError:
        return None
    return out_path if out_path.exists() else None
