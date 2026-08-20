from pathlib import Path
import shutil
import subprocess

import pytest
from fastapi.testclient import TestClient

from app.config import get_settings
from app.db import init_db, reset_engine
from app.routers import projects as projects_router

ffmpeg = shutil.which("ffmpeg")


def _tiny_video(path: Path) -> Path:
    cmd = [
        "ffmpeg",
        "-y",
        "-f",
        "lavfi",
        "-i",
        "color=c=blue:s=640x360:d=14",
        "-f",
        "lavfi",
        "-i",
        "sine=frequency=330:duration=14",
        "-c:v",
        "libx264",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        "-shortest",
        str(path),
    ]
    result = subprocess.run(cmd, check=False, capture_output=True, text=True)
    if result.returncode != 0:
        pytest.fail(result.stderr[-400:])
    return path


@pytest.mark.skipif(not ffmpeg, reason="ffmpeg required")
def test_upload_creates_project_and_finishes_job(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path}/test.db")
    monkeypatch.setenv("LLM_PROVIDER", "none")
    get_settings.cache_clear()
    reset_engine()
    init_db()

    def inline(project_id: str) -> None:
        from app.worker.tasks import process_project

        process_project.apply(args=(project_id,))

    monkeypatch.setattr(projects_router, "_start_job", inline)

    fixture = _tiny_video(tmp_path / "talk.mp4")
    from app.main import create_app

    with TestClient(create_app()) as client:
        health = client.get("/health")
        assert health.status_code == 200
        settings = client.get("/api/settings")
        assert settings.status_code == 200
        with fixture.open("rb") as handle:
            response = client.post(
                "/api/projects",
                data={"title": "Fixture talk"},
                files={"file": ("talk.mp4", handle, "video/mp4")},
            )
        assert response.status_code == 201, response.text
        body = response.json()
        assert body["status"] in {"queued", "running", "done"}
        assert body["id"]

        detail = client.get(f"/api/projects/{body['id']}")
        assert detail.status_code == 200
        project = detail.json()
        assert project["status"] == "done", project.get("error")
        assert project["progress"] == 100
        assert len(project["clips"]) >= 1
        clip = project["clips"][0]
        assert clip["ready"] is True
        download = client.get(clip["download_url"])
        assert download.status_code == 200
        assert download.headers["content-type"].startswith("video/")

        monkeypatch.setattr(projects_router, "_start_job", lambda _id: None)
        created = client.post(
            "/api/projects",
            data={"url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ", "title": "From URL"},
        )
        assert created.status_code == 201
        queued = created.json()
        assert queued["source_type"] == "url"
        assert queued["status"] == "queued"
        status = client.get(f"/api/projects/{queued['id']}")
        assert status.status_code == 200
        assert status.json()["status"] == "queued"

        blocked = client.post("/api/projects", data={"url": "https://example.com/not-allowed"})
        assert blocked.status_code == 400
