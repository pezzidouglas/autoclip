from __future__ import annotations

import json

from sqlalchemy.orm import Session

from app.models import Project, utcnow

try:
    import redis
except ImportError:  # pragma: no cover
    redis = None  # type: ignore[assignment]


def _redis_client():
    from app.config import get_settings

    if redis is None:
        return None
    try:
        return redis.Redis.from_url(
            get_settings().redis_url,
            decode_responses=True,
            socket_connect_timeout=1,
            socket_timeout=1,
        )
    except Exception:
        return None


def publish_progress(db: Session, project: Project, **updates) -> None:
    for key, value in updates.items():
        setattr(project, key, value)
    project.updated_at = utcnow()
    db.add(project)
    db.commit()
    db.refresh(project)

    payload = {
        "project_id": project.id,
        "status": project.status,
        "stage": project.stage,
        "progress": project.progress,
        "message": project.message,
        "error": project.error,
        "clip_count": len(project.clips),
    }
    client = _redis_client()
    if client is None:
        return
    try:
        client.set(f"autoclip:progress:{project.id}", json.dumps(payload), ex=3600)
        client.publish(f"autoclip:events:{project.id}", json.dumps(payload))
    except Exception:
        pass


def read_cached_progress(project_id: str) -> dict | None:
    client = _redis_client()
    if client is None:
        return None
    try:
        raw = client.get(f"autoclip:progress:{project_id}")
    except Exception:
        return None
    if not raw:
        return None
    return json.loads(raw)
