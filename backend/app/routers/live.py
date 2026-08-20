from __future__ import annotations

import asyncio

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from sqlalchemy.orm import Session

from app.db import session
from app.models import Project
from app.progress import read_cached_progress
from app.routers.projects import serialize_project

router = APIRouter(tags=["live"])


def _snapshot(db: Session, project_id: str) -> dict | None:
    cached = read_cached_progress(project_id)
    project = db.get(Project, project_id)
    if project is None:
        return None
    payload = serialize_project(project).model_dump(mode="json")
    if cached:
        payload.update({k: cached.get(k, payload.get(k)) for k in ("status", "stage", "progress", "message", "error")})
    return payload


@router.websocket("/api/projects/{project_id}/live")
async def project_live(websocket: WebSocket, project_id: str) -> None:
    await websocket.accept()
    try:
        while True:
            db = session()
            try:
                payload = _snapshot(db, project_id)
            finally:
                db.close()
            if payload is None:
                await websocket.send_json({"error": "not_found"})
                break
            await websocket.send_json(payload)
            if payload.get("status") in {"done", "failed"}:
                break
            await asyncio.sleep(0.8)
    except WebSocketDisconnect:
        return
