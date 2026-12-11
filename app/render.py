"""Cut, reframe to 9:16, burn captions and normalise loudness with ffmpeg."""
from __future__ import annotations

from pathlib import Path

from .media import MediaError, probe, run


def _filter_graph(*, mode: str, width: int, height: int, fps: int,
                  ass_name: str | None, has_audio: bool,
                  crop_x: str | None = None) -> str:
    if mode == "blur":
        video = (
            f"[0:v]split=2[bg][fg];"
            f"[bg]scale={width}:{height}:force_original_aspect_ratio=increase,"
            f"crop={width}:{height},boxblur=24:2[bgb];"
            f"[fg]scale={width}:-2:force_original_aspect_ratio=decrease[fgs];"
            f"[bgb][fgs]overlay=(W-w)/2:(H-h)/2"
        )
    elif mode == "face" and crop_x:
        # Fill the frame, then pan the crop window so the face stays centred.
        video = (
            f"[0:v]scale={width}:{height}:force_original_aspect_ratio=increase,"
            f"crop=w={width}:h={height}:x='{crop_x}':y=0"
        )
    else:  # crop: fill the frame, centre crop. Best for talking heads.
        video = (
            f"[0:v]scale={width}:{height}:force_original_aspect_ratio=increase,"
            f"crop={width}:{height}"
        )
    video += ",setsar=1"
    if ass_name:
        video += f",ass={ass_name}"
    video += f",fps={fps}[v]"
    if has_audio:
        return f"{video};[0:a]loudnorm=I=-16:TP=-1.5:LRA=11,aresample=48000[a]"
    return video


def render_clip(source: Path, out_path: Path, *, start: float, end: float,
                ass_path: Path | None = None, mode: str = "crop",
                width: int = 1080, height: int = 1920, fps: int = 30,
                crf: int = 20, preset: str = "veryfast",
                source_info: dict | None = None, crop_x: str | None = None) -> dict:
    """Render one clip. The .ass file must sit beside out_path."""
    info = source_info or probe(source)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    duration = max(end - start, 0.5)
    ass_name = ass_path.name if ass_path else None
    has_audio = bool(info.get("has_audio"))
    graph = _filter_graph(mode=mode, width=width, height=height, fps=fps,
                          ass_name=ass_name, has_audio=has_audio, crop_x=crop_x)
    cmd = [
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-ss", f"{max(start, 0):.3f}", "-t", f"{duration:.3f}",
        "-i", str(source.resolve()),
        "-filter_complex", graph,
        "-map", "[v]",
    ]
    if has_audio:
        cmd += ["-map", "[a]", "-c:a", "aac", "-b:a", "192k", "-ar", "48000"]
    else:
        cmd += ["-an"]
    cmd += [
        "-c:v", "libx264", "-preset", preset, "-crf", str(crf),
        "-profile:v", "high", "-pix_fmt", "yuv420p", "-r", str(fps),
        "-movflags", "+faststart", "-shortest",
        str(out_path.resolve()),
    ]
    # Run inside the clip folder so the ASS filter only ever sees a bare filename.
    import subprocess
    proc = subprocess.run(cmd, capture_output=True, text=True, cwd=str(out_path.parent))
    if proc.returncode != 0:
        tail = (proc.stderr or "").strip().splitlines()[-6:]
        raise MediaError("ffmpeg could not render this clip: " + " | ".join(tail))
    if not out_path.exists() or out_path.stat().st_size == 0:
        raise MediaError("ffmpeg produced an empty clip file.")
    return {
        "path": str(out_path),
        "bytes": out_path.stat().st_size,
        "duration": round(duration, 3),
    }
