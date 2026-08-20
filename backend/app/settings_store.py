from __future__ import annotations

from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import AppSetting

SETTING_KEYS = (
    "llm_provider",
    "llm_api_key",
    "llm_model",
    "llm_base_url",
    "max_clips",
    "min_clip_seconds",
    "max_clip_seconds",
)


def _row(db: Session, key: str) -> AppSetting | None:
    return db.get(AppSetting, key)


def get_raw_settings(db: Session) -> dict[str, str]:
    env = get_settings()
    defaults = {
        "llm_provider": env.llm_provider,
        "llm_api_key": env.llm_api_key,
        "llm_model": env.llm_model,
        "llm_base_url": env.llm_base_url,
        "max_clips": str(env.max_clips),
        "min_clip_seconds": str(env.min_clip_seconds),
        "max_clip_seconds": str(env.max_clip_seconds),
    }
    for key in SETTING_KEYS:
        row = _row(db, key)
        if row is not None:
            defaults[key] = row.value
    return defaults


def mask_key(value: str) -> str:
    if not value:
        return ""
    if len(value) <= 8:
        return "•" * len(value)
    return value[:3] + "•" * 6 + value[-2:]


def upsert_settings(db: Session, updates: dict[str, str]) -> dict[str, str]:
    current = get_raw_settings(db)
    for key, value in updates.items():
        if key not in SETTING_KEYS:
            continue
        if key == "llm_api_key" and value == "":
            continue
        current[key] = value
        row = _row(db, key)
        if row is None:
            db.add(AppSetting(key=key, value=value))
        else:
            row.value = value
    db.commit()
    return get_raw_settings(db)


def runtime_llm(db: Session) -> dict:
    raw = get_raw_settings(db)
    return {
        "provider": raw["llm_provider"],
        "api_key": raw["llm_api_key"],
        "model": raw["llm_model"],
        "base_url": raw["llm_base_url"],
        "max_clips": int(float(raw["max_clips"])),
        "min_clip_seconds": float(raw["min_clip_seconds"]),
        "max_clip_seconds": float(raw["max_clip_seconds"]),
    }
