from __future__ import annotations

import re
import subprocess
from pathlib import Path

from app.pipeline.captions import Utterance, slice_utterances, utterances_to_srt
from app.pipeline.scoring import ScoredWindow

VERTICAL_W = 1080
VERTICAL_H = 1920


class ExportError(RuntimeError):
    pass


def safe_stem(title: str, fallback: str) -> str:
    cleaned = re.sub(r"[^\w\s-]", "", title, flags=re.U).strip()
    cleaned = re.sub(r"\s+", "-", cleaned)
    return (cleaned[:48] or fallback).strip("-") or fallback


def write_clip_srt(path: Path, utterances: list[Utterance], start: float, end: float) -> Path:
    sliced = slice_utterances(utterances, start, end)
    path.write_text(utterances_to_srt(sliced, offset=start), encoding="utf-8")
    return path


def vertical_filter(caption_path: Path | None) -> str:
    # Center-crop after covering 9:16. Captions sit in the lower third.
    vf = (
        f"scale={VERTICAL_W}:{VERTICAL_H}:force_original_aspect_ratio=increase,"
        f"crop={VERTICAL_W}:{VERTICAL_H}"
    )
    if caption_path and caption_path.exists() and caption_path.stat().st_size > 0:
        escaped = (
            str(caption_path.resolve())
            .replace("\\", "/")
            .replace(":", r"\:")
            .replace("'", r"\'")
        )
        style = (
            "FontName=DejaVu Sans,FontSize=16,PrimaryColour=&H00FFFFFF,"
            "OutlineColour=&H00000000,BorderStyle=1,Outline=2,Shadow=0,"
            "Alignment=2,MarginV=160"
        )
        vf += f",subtitles='{escaped}':force_style='{style}'"
    return vf


def export_clip(
    source: Path,
    dest: Path,
    window: ScoredWindow,
    utterances: list[Utterance],
) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    srt_path = dest.with_suffix(".srt")
    write_clip_srt(srt_path, utterances, window.start, window.end)
    vf = vertical_filter(srt_path)
    cmd = [
        "ffmpeg",
        "-y",
        "-ss",
        f"{window.start:.3f}",
        "-to",
        f"{window.end:.3f}",
        "-i",
        str(source),
        "-vf",
        vf,
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-crf",
        "23",
        "-c:a",
        "aac",
        "-ac",
        "2",
        "-movflags",
        "+faststart",
        str(dest),
    ]
    result = subprocess.run(cmd, check=False, capture_output=True, text=True)
    if result.returncode != 0:
        # Retry without burned captions if libass/fonts are missing.
        cmd_plain = [
            "ffmpeg",
            "-y",
            "-ss",
            f"{window.start:.3f}",
            "-to",
            f"{window.end:.3f}",
            "-i",
            str(source),
            "-vf",
            f"scale={VERTICAL_W}:{VERTICAL_H}:force_original_aspect_ratio=increase,crop={VERTICAL_W}:{VERTICAL_H}",
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-crf",
            "23",
            "-c:a",
            "aac",
            "-movflags",
            "+faststart",
            str(dest),
        ]
        retry = subprocess.run(cmd_plain, check=False, capture_output=True, text=True)
        if retry.returncode != 0:
            raise ExportError(retry.stderr[-500:] or result.stderr[-500:] or "ffmpeg export failed")
    return dest


def export_windows(
    source: Path,
    clips_dir: Path,
    windows: list[ScoredWindow],
    utterances: list[Utterance],
) -> list[tuple[ScoredWindow, Path]]:
    clips_dir.mkdir(parents=True, exist_ok=True)
    written: list[tuple[ScoredWindow, Path]] = []
    for index, window in enumerate(windows, start=1):
        stem = f"{index:02d}-{safe_stem(window.title, f'clip-{index}')}"
        dest = clips_dir / f"{stem}.mp4"
        export_clip(source, dest, window, utterances)
        written.append((window, dest))
    return written
