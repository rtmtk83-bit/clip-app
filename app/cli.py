"""Command line entry point: run one clipping job without the web UI.

    python -m app.cli clip --input video.mp4 --clips 3 --style white_green
    python -m app.cli clip --url "https://youtu.be/..." --clips 2
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import db
from .config import get_settings
from .pipeline import run_job


def _cmd_clip(args: argparse.Namespace) -> int:
    settings = get_settings()
    db.init_db(settings.data_dir / "clipapp.sqlite3")
    job_id = db.new_id("job")
    work_dir = settings.jobs_dir / job_id
    work_dir.mkdir(parents=True, exist_ok=True)

    if args.url:
        source_kind, source_ref, source_name = "url", args.url, None
    else:
        if not args.input:
            print("Give --input <file> or --url <link>.", file=sys.stderr)
            return 2
        upload = Path(args.input).expanduser().resolve()
        if not upload.exists():
            print(f"No such file: {upload}", file=sys.stderr)
            return 2
        source_kind, source_ref, source_name = "upload", None, upload.name
        staged = settings.uploads_dir / f"{job_id}{upload.suffix.lower()}"
        settings.uploads_dir.mkdir(parents=True, exist_ok=True)
        staged.write_bytes(upload.read_bytes()) if upload.stat().st_size < 2_000_000 else None
        if not staged.exists():
            # Large files: copy rather than read into memory.
            import shutil
            shutil.copy2(upload, staged)
        upload_path = staged

    db.create_job(
        source_kind=source_kind, source_ref=source_ref, source_name=source_name,
        clips_requested=args.clips, caption_style=args.style, aspect_mode=args.mode,
        work_dir=str(work_dir),
    )
    # create_job makes its own id; use that one.
    job = db.list_jobs(limit=1)[0]
    job_id = job["id"]

    def progress(stage: str, pct: int) -> None:
        print(f"[{pct:3d}%] {stage}", file=sys.stderr, flush=True)

    try:
        result = run_job(
            job_id, settings,
            upload_path=locals().get("upload_path"),
            on_progress=progress,
        )
    except Exception as exc:
        print(f"Failed: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2))
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="clipapp", description="Turn a long video into vertical clips.")
    sub = parser.add_subparsers(dest="command", required=True)

    clip = sub.add_parser("clip", help="make clips from a file or a link")
    clip.add_argument("--input", help="path to a local video file")
    clip.add_argument("--url", help="link to a video (needs yt-dlp)")
    clip.add_argument("--clips", type=int, default=3, help="how many clips to make (default 3)")
    clip.add_argument("--style", default="white_green", help="caption style id (see README)")
    clip.add_argument("--mode", default="crop", choices=["crop", "blur"], help="how to fill the 9:16 frame")
    clip.set_defaults(func=_cmd_clip)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
