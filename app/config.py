"""Runtime settings, read from environment variables with safe defaults."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


def _env_str(name: str, default: str) -> str:
    raw = os.environ.get(name)
    return raw.strip() if raw and raw.strip() else default


def _env_int(name: str, default: int) -> int:
    raw = os.environ.get(name)
    if not raw:
        return default
    try:
        return int(float(raw))
    except ValueError:
        return default


@dataclass(frozen=True)
class Settings:
    data_dir: Path
    whisper_model: str
    whisper_device: str
    whisper_compute_type: str
    clip_min_seconds: int
    clip_max_seconds: int
    max_clips: int
    password: str
    ytdlp_cookies: str
    target_width: int = 1080
    target_height: int = 1920
    fps: int = 30
    crf: int = 20
    preset: str = "veryfast"
    max_upload_mb: int = 600
    default_caption_style: str = "white_green"
    default_clip_count: int = 3

    @property
    def uploads_dir(self) -> Path:
        return self.data_dir / "uploads"

    @property
    def jobs_dir(self) -> Path:
        return self.data_dir / "jobs"

    def ensure_dirs(self) -> None:
        for path in (self.data_dir, self.uploads_dir, self.jobs_dir):
            path.mkdir(parents=True, exist_ok=True)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    data_dir = Path(_env_str("CLIPAPP_DATA_DIR", str(BASE_DIR / "data"))).expanduser()
    settings = Settings(
        data_dir=data_dir,
        whisper_model=_env_str("CLIPAPP_WHISPER_MODEL", "small"),
        whisper_device=_env_str("CLIPAPP_WHISPER_DEVICE", "cpu"),
        whisper_compute_type=_env_str("CLIPAPP_WHISPER_COMPUTE_TYPE", "int8"),
        clip_min_seconds=_env_int("CLIPAPP_CLIP_MIN_SECONDS", 20),
        clip_max_seconds=_env_int("CLIPAPP_CLIP_MAX_SECONDS", 60),
        max_clips=_env_int("CLIPAPP_MAX_CLIPS", 11),
        password=_env_str("CLIPAPP_PASSWORD", ""),
        ytdlp_cookies=_env_str("CLIPAPP_YTDLP_COOKIES", ""),
        max_upload_mb=_env_int("CLIPAPP_MAX_UPLOAD_MB", 600),
        default_clip_count=_env_int("CLIPAPP_DEFAULT_CLIPS", 3),
    )
    settings.ensure_dirs()
    return settings
