from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class ClipOut(BaseModel):
    id: str
    rank: int
    title: str
    start_seconds: float
    end_seconds: float
    score: float
    hook: str
    reasons: list[str] = Field(default_factory=list)
    download_url: str | None = None
    ready: bool = False


class ProjectOut(BaseModel):
    id: str
    title: str
    source_type: str
    source_url: str | None
    source_filename: str | None
    status: str
    stage: str
    progress: int
    message: str
    error: str | None
    duration_seconds: float | None
    created_at: datetime
    updated_at: datetime
    outline: list[dict] = Field(default_factory=list)
    transcript: list[dict] = Field(default_factory=list)
    clips: list[ClipOut] = Field(default_factory=list)


class ProgressEvent(BaseModel):
    project_id: str
    status: str
    stage: str
    progress: int
    message: str
    error: str | None = None
    clip_count: int = 0


class SettingsIn(BaseModel):
    llm_provider: Literal["none", "openai", "gemini", "qwen", "siliconflow"] = "none"
    llm_api_key: str | None = None
    llm_model: str = ""
    llm_base_url: str = ""
    max_clips: int = Field(default=6, ge=1, le=20)
    min_clip_seconds: float = Field(default=12, ge=5, le=60)
    max_clip_seconds: float = Field(default=58, ge=10, le=90)


class SettingsOut(BaseModel):
    llm_provider: str
    llm_api_key_set: bool
    llm_api_key_masked: str
    llm_model: str
    llm_base_url: str
    max_clips: int
    min_clip_seconds: float
    max_clip_seconds: float
    stored_in: str
