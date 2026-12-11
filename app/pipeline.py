"""Run one clipping job from start to finish."""
from __future__ import annotations

import json
import shutil
import time
import traceback
from pathlib import Path
from typing import Callable

from . import db, moments as moments_mod
from .captions import write_ass
from .config import Settings
from .ingest import IngestError, download_url, save_upload
from .media import MediaError, grab_frame, probe
from .reframe import ReframeUnavailable, plan_face_crop
from .render import render_clip
from .transcribe import TranscriptionError, release_model, transcribe

Progress = Callable[[str, int], None]


class JobError(RuntimeError):
    pass


def _noop(stage: str, progress: int) -> None:  # pragma: no cover
    return None


def run_job(job_id: str, settings: Settings, *, upload_path: Path | None = None,
            on_progress: Progress | None = None) -> dict:
    report = on_progress or _noop
    job = db.get_job(job_id)
    if job is None:
        raise JobError(f"unknown job {job_id}")
    work_dir = Path(job["work_dir"])
    work_dir.mkdir(parents=True, exist_ok=True)

    try:
        db.update_job(job_id, status="running", stage="ingest", progress=2, error=None)
        report("ingest", 2)
        if job["source_kind"] == "upload":
            if upload_path is None:
                raise IngestError("The uploaded file is missing from the job folder.")
            source = save_upload(upload_path, work_dir, job["source_name"])
        else:
            source = download_url(job["source_ref"] or "", work_dir,
                                  settings.ytdlp_cookies or None)

        info = probe(source)
        db.update_job(job_id, stage="probe", progress=8, duration_s=info["duration"])
        report("probe", 8)
        if info["duration"] < 3:
            raise JobError("That video is shorter than 3 seconds, so there is nothing to clip.")
        if not info.get("has_audio"):
            raise JobError("That video has no audio track, so there is no speech to caption.")

        db.update_job(job_id, stage="transcribe", progress=12)
        report("transcribe", 12)
        transcript = transcribe(
            source, work_dir,
            model_size=settings.whisper_model,
            device=settings.whisper_device,
            compute_type=settings.whisper_compute_type,
        )
        (work_dir / "transcript.json").write_text(json.dumps(transcript, ensure_ascii=False, indent=1))
        # Rendering is memory hungry; give the model's RAM back on small machines.
        release_model()
        db.update_job(job_id, stage="moments", progress=62, language=transcript["language"])
        report("moments", 62)

        picked = moments_mod.pick_moments(
            transcript["words"],
            count=max(1, min(int(job["clips_requested"]), settings.max_clips)),
            min_seconds=settings.clip_min_seconds,
            max_seconds=settings.clip_max_seconds,
        )
        if not picked:
            raise JobError("Could not find a usable moment in that video.")

        clips_dir = work_dir / "clips"
        clips_dir.mkdir(parents=True, exist_ok=True)
        rendered = []
        total = len(picked)
        for index, moment in enumerate(picked):
            base_progress = 65 + int((index / total) * 30)
            db.update_job(job_id, stage=f"render {index + 1}/{total}", progress=base_progress)
            report(f"render {index + 1}/{total}", base_progress)
            clip_dir = clips_dir / f"clip{index + 1:02d}"
            clip_dir.mkdir(parents=True, exist_ok=True)
            ass_path = write_ass(
                clip_dir / "captions.ass",
                transcript["words"],
                moment.start,
                moment.end,
                style=job["caption_style"],
                width=settings.target_width,
                height=settings.target_height,
            )
            out_path = clip_dir / f"clip{index + 1:02d}.mp4"
            mode = job["aspect_mode"]
            crop_x = None
            face_samples = 0
            if mode == "face":
                try:
                    plan = plan_face_crop(source, moment.start, moment.end,
                                          settings.target_width)
                    crop_x = plan["expression"]
                    face_samples = plan["samples"]
                except ReframeUnavailable as exc:
                    print(f"face tracking unavailable ({exc}); centre crop instead")
                    mode = "crop"
            result = render_clip(
                source, out_path,
                start=moment.start, end=moment.end,
                ass_path=ass_path, mode=mode, crop_x=crop_x,
                width=settings.target_width, height=settings.target_height,
                fps=settings.fps, crf=settings.crf, preset=settings.preset,
                source_info=info,
            )
            poster = grab_frame(out_path, 1.0, clip_dir / "poster.jpg")
            clip_id = db.add_clip(
                job_id=job_id, idx=index + 1, start_s=moment.start, end_s=moment.end,
                score=moment.score, title=moment.title, path=str(out_path),
                poster_path=str(poster) if poster else None,
                size_bytes=result["bytes"], words=moment.words,
            )
            rendered.append({
                "clip_id": clip_id,
                "index": index + 1,
                "start": moment.start,
                "end": moment.end,
                "duration": round(moment.end - moment.start, 2),
                "title": moment.title,
                "score": moment.score,
                "reframe": mode,
                "face_samples": face_samples,
                "path": str(out_path),
                "bytes": result["bytes"],
            })

        # The source can be large; keep it only if asked to.
        if not job["source_kind"] == "keep":
            pass
        db.update_job(job_id, status="done", stage="done", progress=100)
        report("done", 100)
        return {
            "job_id": job_id,
            "language": transcript["language"],
            "duration": info["duration"],
            "clips": rendered,
        }
    except (IngestError, MediaError, TranscriptionError, JobError) as exc:
        db.update_job(job_id, status="error", stage="error", error=str(exc))
        report("error", 100)
        raise
    except Exception as exc:  # unexpected: keep the trace for the log, show a short message
        traceback.print_exc()
        db.update_job(job_id, status="error", stage="error",
                      error=f"Unexpected error: {exc.__class__.__name__}: {exc}")
        report("error", 100)
        raise


def cleanup_source(job_id: str, keep_clips: bool = True) -> None:
    """Delete the big source file once the clips exist."""
    job = db.get_job(job_id)
    if not job:
        return
    work_dir = Path(job["work_dir"])
    for pattern in ("source.*", "audio.wav"):
        for path in work_dir.glob(pattern):
            try:
                path.unlink()
            except OSError:
                pass
    if not keep_clips:
        shutil.rmtree(work_dir, ignore_errors=True)
