"""The web app: upload a long video on a phone, get vertical clips back."""
from __future__ import annotations

import base64
import shutil
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from fastapi import Depends, FastAPI, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from . import db
from .captions import DEFAULT_STYLE, list_styles
from .config import get_settings
from .pipeline import run_job

settings = get_settings()
settings.ensure_dirs()
db.init_db(settings.data_dir / "clipapp.sqlite3")
db.mark_interrupted()

app = FastAPI(title="Clip App", docs_url=None, redoc_url=None)
app.mount("/static", StaticFiles(directory=str(Path(__file__).parent / "static")), name="static")
templates = Jinja2Templates(directory=str(Path(__file__).parent / "templates"))

EXECUTOR = ThreadPoolExecutor(max_workers=1, thread_name_prefix="clip-worker")
_QUEUE_LOCK = threading.Lock()


def _basic_auth_ok(request: Request) -> bool:
    if not settings.password:
        return True
    header = request.headers.get("authorization", "")
    if not header.startswith("Basic "):
        return False
    try:
        decoded = base64.b64decode(header.split(" ", 1)[1]).decode("utf-8", "replace")
    except Exception:
        return False
    _, _, supplied = decoded.partition(":")
    return supplied == settings.password


def require_auth(request: Request) -> None:
    if not _basic_auth_ok(request):
        raise HTTPException(status_code=401, detail="Password required",
                            headers={"WWW-Authenticate": 'Basic realm="Clip App"'})


def _index_context(style: str, clips: int, error: str | None = None) -> dict:
    return {
        "styles": list_styles(),
        "default_style": style,
        "default_clips": clips,
        "max_clips": settings.max_clips,
        "min_seconds": settings.clip_min_seconds,
        "max_seconds": settings.clip_max_seconds,
        "jobs": db.list_jobs(limit=6),
        "error": error,
    }


@app.get("/healthz")
def healthz() -> dict:
    return {"ok": True, "model": settings.whisper_model}


@app.get("/", response_class=HTMLResponse)
def index(request: Request, _: None = Depends(require_auth)) -> HTMLResponse:
    return templates.TemplateResponse(
        request, "index.html",
        _index_context(settings.default_caption_style or DEFAULT_STYLE, settings.default_clip_count))


@app.post("/jobs")
async def create_job(request: Request, video: UploadFile | None = None,
                     url: str = Form(""), clips: int = Form(3),
                     style: str = Form(DEFAULT_STYLE), mode: str = Form("crop"),
                     _: None = Depends(require_auth)):
    clips = max(1, min(int(clips), settings.max_clips))
    if mode not in {"face", "crop", "blur"}:
        mode = "face"
    if style not in {item["id"] for item in list_styles()}:
        style = DEFAULT_STYLE

    url = (url or "").strip()
    upload_path: Path | None = None
    if not video or not video.filename:
        if not url:
            return templates.TemplateResponse(
                request, "index.html",
                _index_context(style, clips, "Upload a video file or paste a link."),
                status_code=400)
        source_kind, source_ref, source_name = "url", url, None
    else:
        suffix = Path(video.filename).suffix.lower() or ".mp4"
        source_kind, source_ref, source_name = "upload", None, video.filename
        settings.uploads_dir.mkdir(parents=True, exist_ok=True)
        upload_path = settings.uploads_dir / f"{db.new_id('up')}{suffix}"
        with upload_path.open("wb") as handle:
            shutil.copyfileobj(video.file, handle, length=1024 * 1024)
        size_mb = upload_path.stat().st_size / (1024 * 1024)
        if size_mb > settings.max_upload_mb:
            upload_path.unlink(missing_ok=True)
            return templates.TemplateResponse(
                request, "index.html",
                _index_context(style, clips,
                               f"That file is {size_mb:.0f} MB. The limit is {settings.max_upload_mb} MB."),
                status_code=413)

    job_id = db.create_job(
        source_kind=source_kind, source_ref=source_ref, source_name=source_name,
        clips_requested=clips, caption_style=style, aspect_mode=mode,
        work_dir=str(settings.jobs_dir / "pending"),
    )
    work_dir = settings.jobs_dir / job_id
    work_dir.mkdir(parents=True, exist_ok=True)
    db.update_job(job_id, work_dir=str(work_dir))

    def progress(stage: str, pct: int) -> None:
        db.update_job(job_id, stage=stage, progress=pct)

    def task() -> None:
        try:
            run_job(job_id, settings, upload_path=upload_path, on_progress=progress)
        except Exception:
            pass

    with _QUEUE_LOCK:
        EXECUTOR.submit(task)
    return RedirectResponse(url=f"/jobs/{job_id}", status_code=303)


@app.get("/jobs/{job_id}", response_class=HTMLResponse)
def job_page(request: Request, job_id: str, _: None = Depends(require_auth)) -> HTMLResponse:
    job = db.get_job(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="No such job")
    return templates.TemplateResponse(request, "job.html", {
        "job": job,
        "clips": db.list_clips(job_id),
        "refresh": job["status"] in {"queued", "running"},
    })


@app.get("/api/jobs/{job_id}")
def job_json(job_id: str, _: None = Depends(require_auth)) -> JSONResponse:
    job = db.get_job(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="No such job")
    clips = db.list_clips(job_id)
    return JSONResponse({
        "job": {key: job[key] for key in (
            "id", "status", "stage", "progress", "duration_s", "language",
            "clips_requested", "caption_style", "aspect_mode", "error", "created_at")},
        "clips": [dict({key: clip[key] for key in (
            "id", "idx", "start_s", "end_s", "score", "title", "bytes", "words")},
            url=f"/clips/{clip['id']}.mp4") for clip in clips],
    })


@app.get("/clips/{clip_id}.mp4")
def clip_file(clip_id: str, _: None = Depends(require_auth)):
    clip = db.get_clip(clip_id)
    if clip is None:
        raise HTTPException(status_code=404, detail="No such clip")
    path = Path(clip["path"])
    if not path.exists():
        raise HTTPException(status_code=410, detail="That clip file is gone")
    return FileResponse(path, media_type="video/mp4", filename=f"{clip['id']}.mp4")


@app.get("/clips/{clip_id}.jpg")
def clip_poster(clip_id: str, _: None = Depends(require_auth)):
    clip = db.get_clip(clip_id)
    if clip is None or not clip.get("poster_path"):
        raise HTTPException(status_code=404, detail="No poster")
    path = Path(clip["poster_path"])
    if not path.exists():
        raise HTTPException(status_code=404, detail="No poster")
    return FileResponse(path, media_type="image/jpeg")


@app.get("/help", response_class=HTMLResponse)
def help_page(request: Request, _: None = Depends(require_auth)) -> HTMLResponse:
    return templates.TemplateResponse(request, "help.html", {
        "min_seconds": settings.clip_min_seconds,
        "max_seconds": settings.clip_max_seconds,
        "max_clips": settings.max_clips,
    })
