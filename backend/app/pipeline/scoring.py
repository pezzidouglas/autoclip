from __future__ import annotations

import re
from dataclasses import dataclass, field

from app.pipeline.captions import Utterance

HOOK_TERMS = {
    "actually",
    "biggest",
    "crazy",
    "dont",
    "don't",
    "finally",
    "hack",
    "honest",
    "how",
    "insane",
    "mistake",
    "never",
    "nobody",
    "secret",
    "shocking",
    "stop",
    "truth",
    "wait",
    "warning",
    "why",
    "worst",
}

LIST_MARKERS = re.compile(
    r"\b(first|second|third|finally|number\s+\d+|step\s+\d+|tip\s+\d+)\b",
    re.I,
)
NUMBER = re.compile(r"\b\d+(?:\.\d+)?%?\b")
WORD = re.compile(r"[A-Za-z\u4e00-\u9fff']+")


@dataclass
class ScoredWindow:
    start: float
    end: float
    text: str
    score: float
    reasons: list[str] = field(default_factory=list)
    title: str = ""
    hook: str = ""

    @property
    def duration(self) -> float:
        return max(0.0, self.end - self.start)


def clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def score_utterance(utterance: Utterance) -> tuple[float, list[str]]:
    text = utterance.text.strip()
    lower = text.lower()
    words = WORD.findall(text)
    score = 38.0
    reasons: list[str] = []

    if "?" in text:
        score += 14
        reasons.append("asks a question")
    if "!" in text:
        score += 5
        reasons.append("high energy")
    hits = {term for term in HOOK_TERMS if re.search(rf"\b{re.escape(term)}\b", lower)}
    if hits:
        score += min(18.0, 6.0 * len(hits))
        reasons.append("hook language: " + ", ".join(sorted(hits)[:3]))
    if NUMBER.search(text):
        score += 6
        reasons.append("specific number")
    if LIST_MARKERS.search(text):
        score += 7
        reasons.append("list or step")
    if 6 <= len(words) <= 28:
        score += 8
        reasons.append("spoken density")
    elif len(words) < 3:
        score -= 16
        reasons.append("too short")
    if utterance.duration > 8:
        score -= 6
        reasons.append("long ramble")
    if text[:1].isupper() and len(words) >= 5:
        score += 3
    return clamp(score, 0.0, 100.0), reasons


def _window_text(items: list[Utterance]) -> str:
    return " ".join(item.text.strip() for item in items).strip()


def heuristic_title(text: str) -> str:
    cleaned = re.sub(r"\s+", " ", text).strip()
    if not cleaned:
        return "Untitled clip"
    sentence = re.split(r"(?<=[.!?])\s+", cleaned)[0]
    words = sentence.split()
    if len(words) > 10:
        sentence = " ".join(words[:10])
    if sentence[-1:] not in ".!?":
        pass
    return sentence[:80]


def build_windows(
    utterances: list[Utterance],
    min_seconds: float = 12.0,
    max_seconds: float = 58.0,
    target_seconds: float = 32.0,
) -> list[ScoredWindow]:
    if not utterances:
        return []

    scored = [score_utterance(item) for item in utterances]
    windows: list[ScoredWindow] = []

    for start_idx, start_item in enumerate(utterances):
        end_idx = start_idx
        while end_idx + 1 < len(utterances):
            nxt = utterances[end_idx + 1]
            if nxt.end - start_item.start > max_seconds:
                break
            end_idx += 1
            if nxt.end - start_item.start >= min_seconds and (
                nxt.end - start_item.start >= target_seconds
                or end_idx == len(utterances) - 1
            ):
                break

        chunk = utterances[start_idx : end_idx + 1]
        duration = chunk[-1].end - chunk[0].start
        if duration < min_seconds * 0.75 and (utterances[-1].end - utterances[0].start) >= min_seconds:
            continue

        utterance_scores = [scored[i][0] for i in range(start_idx, end_idx + 1)]
        reason_pool: list[str] = []
        for i in range(start_idx, end_idx + 1):
            reason_pool.extend(scored[i][1])
        avg = sum(utterance_scores) / max(1, len(utterance_scores))
        hook_boost = max(0.0, scored[start_idx][0] - 50.0) * 0.25
        duration_penalty = abs(duration - target_seconds) * 0.35
        score = clamp(avg + hook_boost - duration_penalty, 0.0, 100.0)
        reasons = list(dict.fromkeys(reason_pool))[:4]
        if duration >= min_seconds:
            reasons.append(f"{duration:.0f}s window")
        text = _window_text(chunk)
        windows.append(
            ScoredWindow(
                start=chunk[0].start,
                end=chunk[-1].end,
                text=text,
                score=round(score, 2),
                reasons=reasons,
                title=heuristic_title(text),
                hook=chunk[0].text[:180],
            )
        )
    if not windows and utterances:
        text = _window_text(utterances)
        windows.append(
            ScoredWindow(
                start=utterances[0].start,
                end=max(utterances[-1].end, utterances[0].start + 0.5),
                text=text,
                score=55.0,
                reasons=["full-length source (short video)"],
                title=heuristic_title(text) or "Full clip",
                hook=utterances[0].text[:180],
            )
        )
    return windows


def select_clips(
    windows: list[ScoredWindow],
    max_clips: int = 6,
    min_gap: float = 1.5,
) -> list[ScoredWindow]:
    ranked = sorted(windows, key=lambda item: item.score, reverse=True)
    chosen: list[ScoredWindow] = []
    for window in ranked:
        if len(chosen) >= max_clips:
            break
        overlap = any(
            not (window.end + min_gap <= other.start or window.start >= other.end + min_gap)
            for other in chosen
        )
        if overlap:
            continue
        chosen.append(window)
    chosen.sort(key=lambda item: item.start)
    for index, window in enumerate(chosen, start=1):
        if not window.title:
            window.title = f"Clip {index}"
    return chosen


def fallback_even_windows(
    duration: float,
    min_seconds: float = 12.0,
    max_seconds: float = 45.0,
    max_clips: int = 4,
) -> list[ScoredWindow]:
    """When there is no speech text, still emit usable cut points."""
    if duration <= 0:
        return []
    if duration < min_seconds:
        return [
            ScoredWindow(
                start=0.0,
                end=round(duration, 2),
                text="",
                score=50.0,
                reasons=["full-length source (short video)"],
                title="Full clip",
                hook="",
            )
        ]
    clip_len = clamp(duration / max(1, max_clips), min_seconds, max_seconds)
    windows: list[ScoredWindow] = []
    start = 0.0
    rank = 1
    while start < duration - 3 and len(windows) < max_clips:
        end = min(duration, start + clip_len)
        if end - start < min_seconds * 0.6:
            break
        windows.append(
            ScoredWindow(
                start=round(start, 2),
                end=round(end, 2),
                text="",
                score=50.0,
                reasons=["even split (no transcript text)"],
                title=f"Moment {rank}",
                hook="",
            )
        )
        start = end
        rank += 1
    return windows


def outline_from_windows(windows: list[ScoredWindow]) -> list[dict]:
    outline: list[dict] = []
    for index, window in enumerate(windows, start=1):
        outline.append(
            {
                "index": index,
                "start": round(window.start, 2),
                "end": round(window.end, 2),
                "title": window.title,
                "score": window.score,
            }
        )
    return outline


def apply_llm_clips(
    current: list[ScoredWindow],
    payload: dict,
    min_seconds: float,
    max_seconds: float,
    max_clips: int,
) -> list[ScoredWindow]:
    """Merge an LLM response onto heuristic windows. Invalid rows are dropped."""
    raw_clips = payload.get("clips")
    if not isinstance(raw_clips, list):
        return current

    refined: list[ScoredWindow] = []
    for row in raw_clips:
        if not isinstance(row, dict):
            continue
        try:
            start = float(row["start"])
            end = float(row["end"])
        except (KeyError, TypeError, ValueError):
            continue
        if end <= start:
            continue
        duration = end - start
        if duration < min_seconds * 0.6 or duration > max_seconds * 1.15:
            continue
        score = clamp(float(row.get("score", 70)), 0, 100)
        title = str(row.get("title") or heuristic_title(str(row.get("text") or ""))).strip()
        hook = str(row.get("hook") or title)
        reasons = row.get("reasons") or ["llm scored"]
        if isinstance(reasons, str):
            reasons = [reasons]
        refined.append(
            ScoredWindow(
                start=start,
                end=end,
                text=str(row.get("text") or ""),
                score=round(score, 2),
                reasons=[str(item) for item in reasons][:4],
                title=title[:80] or "Clip",
                hook=hook[:180],
            )
        )
    if not refined:
        return current
    return select_clips(refined, max_clips=max_clips)
