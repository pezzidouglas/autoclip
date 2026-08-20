from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db import get_db
from app.schemas import SettingsIn, SettingsOut
from app.settings_store import get_raw_settings, mask_key, upsert_settings

router = APIRouter(prefix="/api/settings", tags=["settings"])


@router.get("", response_model=SettingsOut)
def read_settings(db: Session = Depends(get_db)) -> SettingsOut:
    raw = get_raw_settings(db)
    key = raw.get("llm_api_key") or ""
    return SettingsOut(
        llm_provider=raw["llm_provider"],
        llm_api_key_set=bool(key),
        llm_api_key_masked=mask_key(key),
        llm_model=raw["llm_model"],
        llm_base_url=raw["llm_base_url"],
        max_clips=int(float(raw["max_clips"])),
        min_clip_seconds=float(raw["min_clip_seconds"]),
        max_clip_seconds=float(raw["max_clip_seconds"]),
        stored_in="sqlite (local) + optional .env defaults",
    )


@router.put("", response_model=SettingsOut)
def update_settings(body: SettingsIn, db: Session = Depends(get_db)) -> SettingsOut:
    updates = {
        "llm_provider": body.llm_provider,
        "llm_model": body.llm_model,
        "llm_base_url": body.llm_base_url,
        "max_clips": str(body.max_clips),
        "min_clip_seconds": str(body.min_clip_seconds),
        "max_clip_seconds": str(body.max_clip_seconds),
    }
    if body.llm_api_key is not None and body.llm_api_key != "":
        updates["llm_api_key"] = body.llm_api_key
    upsert_settings(db, updates)
    return read_settings(db)
