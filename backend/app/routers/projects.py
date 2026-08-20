from __future__ import annotations

import json
import re
import threading
import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db
from app.models import Clip, Project
from app.pipeline.ingest import host_allowed, project_dir
from app.schemas import ClipOut, ProjectOut

router = APIRouter(prefix="/api/projects", tags=["projects"])

VIDEO_SUFFIXES = {".mp4", ".mov", ".mkv", ".webm", ".m4v"}


def _reasons(clip: Clip) -> list[str]:
    try:
        data = json.loads(clip.reasons_json or "[]")
        return data if isinstance(data, list) else []
    except json.JSONDecodeError:
        return []


def _clip_out(clip: Clip) -> ClipOut:
    ready = bool(clip.file_name)
    return ClipOut(
        id=clip.id,
        rank=clip.rank,
        title=clip.title,
        start_seconds=clip.start_seconds,
        end_seconds=clip.end_seconds,
        score=clip.score,
        hook=clip.hook,
        reasons=_reasons(clip),
        download_url=f"/api/projects/{clip.project_id}/clips/{clip.id}/file" if ready else None,
        ready=ready,
    )


def serialize_project(project: Project) -> ProjectOut:
    transcript = []
    outline = []
    if project.transcript_json:
        try:
            transcript = json.loads(project.transcript_json)
        except json.JSONDecodeError:
            transcript = []
    if project.outline_json:
        try:
            outline = json.loads(project.outline_json)
        except json.JSONDecodeError:
            outline = []
    return ProjectOut(
        id=project.id,
        title=project.title,
        source_type=project.source_type,
        source_url=project.source_url,
        source_filename=project.source_filename,
        status=project.status,
        stage=project.stage,
        progress=project.progress,
        message=project.message,
        error=project.error,
        duration_seconds=project.duration_seconds,
        created_at=project.created_at,
        updated_at=project.updated_at,
        outline=outline if isinstance(outline, list) else [],
        transcript=transcript if isinstance(transcript, list) else [],
        clips=[_clip_out(clip) for clip in project.clips],
    )


def _guess_title(url: str | None, filename: str | None) -> str:
    if filename:
        return Path(filename).stem
    if url:
        return re.sub(r"https?://", "", url)[:80]
    return "Untitled project"


def _start_job(project_id: str) -> None:
    try:
        import redis as redis_lib

        from app.config import get_settings
        from app.worker.tasks import process_project

        client = redis_lib.Redis.from_url(get_settings().redis_url, socket_connect_timeout=1)
        client.ping()
        process_project.delay(project_id)
        return
    except Exception:
        pass

    def _run() -> None:
        from app.worker.tasks import process_project

        process_project.apply(args=(project_id,))

    threading.Thread(target=_run, daemon=True).start()


@router.get("", response_model=list[ProjectOut])
def list_projects(db: Session = Depends(get_db)) -> list[ProjectOut]:
    rows = db.query(Project).order_by(Project.created_at.desc()).all()
    return [serialize_project(row) for row in rows]


@router.post("", response_model=ProjectOut, status_code=201)
async def create_project(
    url: str | None = Form(default=None),
    title: str | None = Form(default=None),
    file: UploadFile | None = File(default=None),
    db: Session = Depends(get_db),
) -> ProjectOut:
    clean_url = (url or "").strip() or None
    has_file = file is not None and file.filename
    if not clean_url and not has_file:
        raise HTTPException(400, "Paste a YouTube/Bilibili URL or upload a video file")
    if clean_url and not host_allowed(clean_url):
        raise HTTPException(400, "Only YouTube and Bilibili URLs are accepted")

    project_id = str(uuid.uuid4())
    settings = get_settings()
    data_dir = settings.resolve_data_dir()
    project_dir(data_dir, project_id)

    filename = None
    source_type = "url"
    if has_file and file is not None:
        suffix = Path(file.filename or "upload.mp4").suffix.lower() or ".mp4"
        if suffix not in VIDEO_SUFFIXES:
            raise HTTPException(400, f"Unsupported file type: {suffix}")
        filename = f"upload{suffix}"
        upload_path = data_dir / "uploads" / project_id / filename
        upload_path.parent.mkdir(parents=True, exist_ok=True)
        with upload_path.open("wb") as handle:
            while True:
                chunk = await file.read(1024 * 1024)
                if not chunk:
                    break
                handle.write(chunk)
        source_type = "upload" if not clean_url else "url"

    project = Project(
        id=project_id,
        title=(title or "").strip() or _guess_title(clean_url, filename),
        source_type=source_type if not clean_url else "url",
        source_url=clean_url,
        source_filename=filename,
        status="queued",
        stage="queued",
        progress=1,
        message="Queued for ingest",
    )
    db.add(project)
    db.commit()
    db.refresh(project)
    _start_job(project.id)
    return serialize_project(project)


@router.get("/{project_id}", response_model=ProjectOut)
def get_project(project_id: str, db: Session = Depends(get_db)) -> ProjectOut:
    project = db.get(Project, project_id)
    if project is None:
        raise HTTPException(404, "Project not found")
    return serialize_project(project)


@router.get("/{project_id}/clips/{clip_id}/file")
def download_clip(project_id: str, clip_id: str, db: Session = Depends(get_db)) -> FileResponse:
    clip = db.get(Clip, clip_id)
    if clip is None or clip.project_id != project_id or not clip.file_name:
        raise HTTPException(404, "Clip file not found")
    folder = (get_settings().resolve_data_dir() / "projects" / project_id / "clips").resolve()
    path = (folder / clip.file_name).resolve()
    if path.parent != folder:
        raise HTTPException(400, "Invalid clip path")
    if not path.exists():
        raise HTTPException(404, "Clip file missing on disk")
    return FileResponse(path, media_type="video/mp4", filename=path.name)
