from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.db import init_db
from app.routers import live, projects, settings as settings_router


@asynccontextmanager
async def lifespan(_app: FastAPI):
    get_settings().resolve_data_dir()
    init_db()
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    application = FastAPI(
        title="AutoClip",
        description=(
            "Local-first AI clipper. Paste a YouTube or Bilibili URL, or upload a file. "
            "Footage stays on this machine."
        ),
        version="0.1.0",
        lifespan=lifespan,
    )
    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list + ["http://localhost:3000"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    application.include_router(projects.router)
    application.include_router(settings_router.router)
    application.include_router(live.router)

    @application.get("/health")
    def health() -> dict:
        return {"ok": True, "service": "autoclip"}

    return application


app = create_app()
