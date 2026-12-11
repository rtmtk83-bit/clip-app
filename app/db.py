"""Tiny SQLite store for jobs and their clips. One file, no server."""
from __future__ import annotations

import sqlite3
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

_LOCK = threading.Lock()
_DB_PATH: Path | None = None

SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
    id TEXT PRIMARY KEY,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    status TEXT NOT NULL,
    stage TEXT NOT NULL,
    progress INTEGER NOT NULL DEFAULT 0,
    source_kind TEXT NOT NULL,
    source_ref TEXT,
    source_name TEXT,
    duration_s REAL,
    language TEXT,
    clips_requested INTEGER NOT NULL,
    caption_style TEXT NOT NULL,
    aspect_mode TEXT NOT NULL,
    error TEXT,
    work_dir TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS clips (
    id TEXT PRIMARY KEY,
    job_id TEXT NOT NULL,
    idx INTEGER NOT NULL,
    start_s REAL NOT NULL,
    end_s REAL NOT NULL,
    score REAL NOT NULL,
    title TEXT,
    path TEXT NOT NULL,
    poster_path TEXT,
    bytes INTEGER,
    words INTEGER,
    FOREIGN KEY (job_id) REFERENCES jobs(id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS clips_job_idx ON clips(job_id, idx);
"""


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def init_db(db_path: Path) -> None:
    global _DB_PATH
    _DB_PATH = Path(db_path)
    _DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    with _LOCK, _connect() as conn:
        conn.executescript(SCHEMA)


def _connect() -> sqlite3.Connection:
    if _DB_PATH is None:
        raise RuntimeError("db.init_db() has not been called")
    conn = sqlite3.connect(_DB_PATH, timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def new_id(prefix: str) -> str:
    return f"{prefix}-{uuid.uuid4().hex[:12]}"


def create_job(*, source_kind: str, source_ref: str | None, source_name: str | None,
               clips_requested: int, caption_style: str, aspect_mode: str,
               work_dir: str) -> str:
    job_id = new_id("job")
    ts = now_iso()
    with _LOCK, _connect() as conn:
        conn.execute(
            "INSERT INTO jobs (id, created_at, updated_at, status, stage, progress,"
            " source_kind, source_ref, source_name, clips_requested, caption_style,"
            " aspect_mode, work_dir) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (job_id, ts, ts, "queued", "queued", 0, source_kind, source_ref,
             source_name, clips_requested, caption_style, aspect_mode, work_dir),
        )
    return job_id


def update_job(job_id: str, **fields: Any) -> None:
    if not fields:
        return
    fields["updated_at"] = now_iso()
    cols = ", ".join(f"{key} = ?" for key in fields)
    values = list(fields.values()) + [job_id]
    with _LOCK, _connect() as conn:
        conn.execute(f"UPDATE jobs SET {cols} WHERE id = ?", values)


def add_clip(*, job_id: str, idx: int, start_s: float, end_s: float, score: float,
             title: str, path: str, poster_path: str | None, size_bytes: int,
             words: int) -> str:
    clip_id = new_id("clip")
    with _LOCK, _connect() as conn:
        conn.execute(
            "INSERT INTO clips (id, job_id, idx, start_s, end_s, score, title, path,"
            " poster_path, bytes, words) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (clip_id, job_id, idx, start_s, end_s, score, title, path, poster_path,
             size_bytes, words),
        )
    return clip_id


def get_job(job_id: str) -> dict[str, Any] | None:
    with _LOCK, _connect() as conn:
        row = conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
    return dict(row) if row else None


def list_jobs(limit: int = 25) -> list[dict[str, Any]]:
    with _LOCK, _connect() as conn:
        rows = conn.execute(
            "SELECT * FROM jobs ORDER BY created_at DESC LIMIT ?", (limit,)
        ).fetchall()
    return [dict(row) for row in rows]


def list_clips(job_id: str) -> list[dict[str, Any]]:
    with _LOCK, _connect() as conn:
        rows = conn.execute(
            "SELECT * FROM clips WHERE job_id = ? ORDER BY idx ASC", (job_id,)
        ).fetchall()
    return [dict(row) for row in rows]


def get_clip(clip_id: str) -> dict[str, Any] | None:
    with _LOCK, _connect() as conn:
        row = conn.execute("SELECT * FROM clips WHERE id = ?", (clip_id,)).fetchone()
    return dict(row) if row else None


def mark_interrupted() -> int:
    """Jobs left running by a restart can never finish; flag them."""
    with _LOCK, _connect() as conn:
        cur = conn.execute(
            "UPDATE jobs SET status='error', stage='interrupted', updated_at=?,"
            " error='The server restarted while this job was running. Start it again.'"
            " WHERE status IN ('queued','running')",
            (now_iso(),),
        )
    return cur.rowcount
