from __future__ import annotations

import json
from pathlib import Path

from app.pipeline.captions import Utterance, load_caption_file
from app.pipeline.ingest import IngestError, probe_duration
from app.pipeline.scoring import fallback_even_windows


class TranscriptError(RuntimeError):
    pass


def find_caption_files(folder: Path) -> list[Path]:
    files = [path for path in folder.iterdir() if path.suffix.lower() in {".vtt", ".srt"}]
    files.sort(key=lambda path: (0 if "en" in path.name.lower() else 1, path.name))
    return files


def utterances_from_folder(folder: Path) -> list[Utterance]:
    for path in find_caption_files(folder):
        items = load_caption_file(path)
        if items:
            return items
    return []


def transcribe_openai_whisper(audio_or_video: Path, api_key: str, base_url: str | None = None) -> list[Utterance]:
    url = (base_url or "https://api.openai.com/v1").rstrip("/") + "/audio/transcriptions"
    import httpx

    try:
        with audio_or_video.open("rb") as handle:
            response = httpx.post(
                url,
                headers={"Authorization": f"Bearer {api_key}"},
                files={"file": (audio_or_video.name, handle, "application/octet-stream")},
                data={"model": "whisper-1", "response_format": "verbose_json"},
                timeout=180.0,
            )
    except httpx.HTTPError as exc:
        raise TranscriptError(f"Whisper request failed: {exc}") from exc
    if response.status_code >= 400:
        raise TranscriptError(f"Whisper HTTP {response.status_code}: {response.text[:240]}")
    payload = response.json()
    segments = payload.get("segments") or []
    utterances = [
        Utterance(start=float(row["start"]), end=float(row["end"]), text=str(row.get("text", "")).strip())
        for row in segments
        if row.get("text")
    ]
    if not utterances and payload.get("text"):
        duration = probe_duration(audio_or_video)
        utterances = [Utterance(start=0.0, end=duration, text=str(payload["text"]).strip())]
    return utterances


def persist_transcript(folder: Path, utterances: list[Utterance]) -> Path:
    path = folder / "transcript.json"
    payload = [{"start": u.start, "end": u.end, "text": u.text} for u in utterances]
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def load_or_build_utterances(
    folder: Path,
    video_path: Path,
    *,
    provider: str,
    api_key: str,
    base_url: str,
) -> tuple[list[Utterance], str]:
    """Prefer sidecar captions, then Whisper if a key exists, else even splits."""
    captions = utterances_from_folder(folder)
    if captions:
        persist_transcript(folder, captions)
        return captions, "subtitles"

    if provider == "openai" and api_key:
        try:
            spoken = transcribe_openai_whisper(video_path, api_key, base_url or None)
            if spoken:
                persist_transcript(folder, spoken)
                return spoken, "openai_whisper"
        except (TranscriptError, IngestError):
            pass

    duration = probe_duration(video_path)
    windows = fallback_even_windows(duration)
    synthetic = [
        Utterance(start=window.start, end=window.end, text=window.title) for window in windows
    ]
    persist_transcript(folder, synthetic)
    return synthetic, "silence_fallback"
