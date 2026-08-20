from __future__ import annotations

import json
import traceback
import uuid
from pathlib import Path

from app.config import get_settings
from app.db import init_db, session
from app.models import Clip, Project
from app.pipeline.export import export_windows
from app.pipeline.ingest import download_url, ensure_mp4, probe_duration, project_dir
from app.pipeline.llm import LLMError, build_client, score_with_llm
from app.pipeline.scoring import (
    apply_llm_clips,
    build_windows,
    outline_from_windows,
    select_clips,
)
from app.pipeline.transcript import load_or_build_utterances
from app.progress import publish_progress
from app.settings_store import runtime_llm
from app.worker.celery_app import celery_app


def _fail(db, project: Project, message: str) -> None:
    publish_progress(
        db,
        project,
        status="failed",
        stage="failed",
        progress=project.progress,
        message="Processing failed",
        error=message[:800],
    )


@celery_app.task(name="autoclip.process_project", bind=True)
def process_project(self, project_id: str) -> dict:  # noqa: ARG001
    init_db()
    db = session()
    try:
        project = db.get(Project, project_id)
        if project is None:
            return {"ok": False, "error": "missing project"}

        settings = get_settings()
        data_dir = settings.resolve_data_dir()
        folder = project_dir(data_dir, project.id)
        llm = runtime_llm(db)

        publish_progress(
            db,
            project,
            status="running",
            stage="ingest",
            progress=8,
            message="Ingesting source video",
            error=None,
        )

        source = folder / "source.mp4"
        if not source.exists():
            if project.source_type == "url" and project.source_url:
                download_url(project.source_url, folder)
            elif project.source_filename:
                uploaded = data_dir / "uploads" / project.id / project.source_filename
                if not uploaded.exists():
                    raise RuntimeError("Uploaded file is missing")
                ensure_mp4(uploaded, source)
            else:
                raise RuntimeError("No URL or uploaded file on this project")

        duration = probe_duration(source)
        project.duration_seconds = duration
        db.add(project)
        db.commit()

        publish_progress(
            db,
            project,
            status="running",
            stage="transcript",
            progress=28,
            message="Building transcript / captions",
        )
        utterances, origin = load_or_build_utterances(
            folder,
            source,
            provider=llm["provider"],
            api_key=llm["api_key"],
            base_url=llm["base_url"],
        )
        project.transcript_json = json.dumps(
            [{"start": u.start, "end": u.end, "text": u.text} for u in utterances],
            ensure_ascii=False,
        )
        db.add(project)
        db.commit()

        publish_progress(
            db,
            project,
            status="running",
            stage="analyze",
            progress=52,
            message=f"Scoring moments ({origin})",
        )
        windows = build_windows(
            utterances,
            min_seconds=llm["min_clip_seconds"],
            max_seconds=llm["max_clip_seconds"],
        )
        clips = select_clips(windows, max_clips=llm["max_clips"])
        try:
            client = build_client(
                llm["provider"],
                llm["api_key"],
                llm["model"],
                llm["base_url"] or None,
            )
            if client is not None and clips:
                payload = score_with_llm(client, windows or clips, llm["max_clips"])
                clips = apply_llm_clips(
                    clips,
                    payload,
                    llm["min_clip_seconds"],
                    llm["max_clip_seconds"],
                    llm["max_clips"],
                )
        except LLMError as exc:
            publish_progress(
                db,
                project,
                status="running",
                stage="analyze",
                progress=60,
                message=f"Heuristic scoring (LLM skipped: {exc})",
            )

        if not clips:
            raise RuntimeError("No clip windows could be built from this video")

        project.outline_json = json.dumps(outline_from_windows(clips), ensure_ascii=False)
        db.add(project)
        db.commit()

        publish_progress(
            db,
            project,
            status="running",
            stage="export",
            progress=72,
            message="Cutting vertical shorts with FFmpeg",
        )
        for existing in list(project.clips):
            db.delete(existing)
        db.commit()

        written = export_windows(source, folder / "clips", clips, utterances)
        for rank, (window, path) in enumerate(written, start=1):
            db.add(
                Clip(
                    id=str(uuid.uuid4()),
                    project_id=project.id,
                    rank=rank,
                    title=window.title,
                    start_seconds=window.start,
                    end_seconds=window.end,
                    score=window.score,
                    hook=window.hook,
                    reasons_json=json.dumps(window.reasons, ensure_ascii=False),
                    file_name=path.name,
                )
            )
        db.commit()

        publish_progress(
            db,
            project,
            status="done",
            stage="done",
            progress=100,
            message=f"Ready — {len(written)} clip(s) in the project folder",
        )
        return {"ok": True, "clips": len(written)}
    except Exception as exc:
        db.rollback()
        project = db.get(Project, project_id)
        if project is not None:
            _fail(db, project, f"{exc}\n{traceback.format_exc()[-400:]}")
        return {"ok": False, "error": str(exc)}
    finally:
        db.close()


def enqueue_project(project_id: str) -> None:
    process_project.delay(project_id)


def run_inline(project_id: str) -> dict:
    """Used when Redis/Celery is unavailable (local fallback / tests)."""
    return process_project.apply(args=(project_id,)).get()


def source_path_for(project_id: str) -> Path:
    return get_settings().resolve_data_dir() / "projects" / project_id / "source.mp4"
