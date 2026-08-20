from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Utterance:
    start: float
    end: float
    text: str

    @property
    def duration(self) -> float:
        return max(0.0, self.end - self.start)


_TS = re.compile(
    r"(?P<h>\d{1,2}):(?P<m>\d{2}):(?P<s>\d{2})[.,](?P<ms>\d{1,3})"
)


def parse_timestamp(value: str) -> float:
    match = _TS.search(value.strip())
    if not match:
        raise ValueError(f"Not a timestamp: {value!r}")
    hours = int(match.group("h"))
    minutes = int(match.group("m"))
    seconds = int(match.group("s"))
    ms = match.group("ms").ljust(3, "0")[:3]
    return hours * 3600 + minutes * 60 + seconds + int(ms) / 1000.0


def _clean_caption(text: str) -> str:
    text = re.sub(r"<[^>]+>", "", text)
    text = re.sub(r"\{[^}]+\}", "", text)
    text = text.replace("&nbsp;", " ").replace("&amp;", "&")
    text = re.sub(r"\s+", " ", text).strip()
    return text


def parse_vtt(content: str) -> list[Utterance]:
    utterances: list[Utterance] = []
    blocks = re.split(r"\n\s*\n", content.replace("\r\n", "\n"))
    for block in blocks:
        lines = [line for line in block.split("\n") if line.strip()]
        if not lines or lines[0].startswith("WEBVTT") or lines[0].startswith("NOTE"):
            continue
        arrow = next((line for line in lines if "-->" in line), None)
        if not arrow:
            continue
        start_raw, end_raw = [part.strip() for part in arrow.split("-->")]
        start_raw = start_raw.split(" ")[0]
        end_raw = end_raw.split(" ")[0]
        try:
            start = parse_timestamp(start_raw)
            end = parse_timestamp(end_raw)
        except ValueError:
            continue
        text_lines = [line for line in lines if "-->" not in line and not line.isdigit()]
        text = _clean_caption(" ".join(text_lines))
        if text:
            utterances.append(Utterance(start=start, end=max(end, start + 0.2), text=text))
    return _dedupe_adjacent(utterances)


def parse_srt(content: str) -> list[Utterance]:
    return parse_vtt(content.replace(",", "."))


def load_caption_file(path: Path) -> list[Utterance]:
    text = path.read_text(encoding="utf-8", errors="replace")
    if path.suffix.lower() == ".srt":
        return parse_srt(text)
    return parse_vtt(text)


def _dedupe_adjacent(items: list[Utterance]) -> list[Utterance]:
    merged: list[Utterance] = []
    for item in items:
        if merged and merged[-1].text == item.text and abs(merged[-1].start - item.start) < 0.4:
            prev = merged[-1]
            merged[-1] = Utterance(start=prev.start, end=max(prev.end, item.end), text=prev.text)
        else:
            merged.append(item)
    return merged


def format_srt_timestamp(seconds: float) -> str:
    seconds = max(0.0, seconds)
    hours = int(seconds // 3600)
    minutes = int((seconds % 3600) // 60)
    secs = int(seconds % 60)
    millis = int(round((seconds - int(seconds)) * 1000))
    if millis == 1000:
        secs += 1
        millis = 0
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{millis:03d}"


def utterances_to_srt(utterances: list[Utterance], offset: float = 0.0) -> str:
    lines: list[str] = []
    index = 1
    for item in utterances:
        start = max(0.0, item.start - offset)
        end = max(start + 0.2, item.end - offset)
        lines.append(str(index))
        lines.append(f"{format_srt_timestamp(start)} --> {format_srt_timestamp(end)}")
        lines.append(item.text)
        lines.append("")
        index += 1
    return "\n".join(lines)


def slice_utterances(
    utterances: list[Utterance], start: float, end: float
) -> list[Utterance]:
    chosen: list[Utterance] = []
    for item in utterances:
        if item.end <= start or item.start >= end:
            continue
        chosen.append(
            Utterance(
                start=max(item.start, start),
                end=min(item.end, end),
                text=item.text,
            )
        )
    return chosen
