from app.pipeline.captions import Utterance
from app.pipeline.llm import HeuristicClient, extract_json_object
from app.pipeline.scoring import (
    apply_llm_clips,
    build_windows,
    fallback_even_windows,
    heuristic_title,
    score_utterance,
    select_clips,
)


def _talk() -> list[Utterance]:
    return [
        Utterance(0, 3, "Hey everyone welcome back to the channel"),
        Utterance(3, 7, "Why does nobody talk about this secret mistake?"),
        Utterance(7, 12, "The first step is to stop guessing and use one number"),
        Utterance(12, 18, "I tried this for 30 days and the truth was shocking"),
        Utterance(18, 24, "Then we wander into filler about lunch and weather"),
        Utterance(24, 30, "Wait — the biggest hack is actually this warning"),
        Utterance(30, 36, "How you finish the last 20 seconds is the whole game"),
        Utterance(36, 42, "Thanks for watching like and subscribe for more"),
    ]


def test_hook_language_outscores_filler():
    hook = Utterance(0, 4, "Why does nobody talk about this secret mistake?")
    filler = Utterance(0, 4, "um so yeah today is a regular Tuesday vlog")
    hook_score, hook_reasons = score_utterance(hook)
    filler_score, _ = score_utterance(filler)
    assert hook_score > filler_score
    assert any("hook" in reason or "question" in reason for reason in hook_reasons)


def test_windows_respect_duration_bounds():
    windows = build_windows(_talk(), min_seconds=12, max_seconds=40, target_seconds=24)
    assert windows
    assert all(10 <= window.duration <= 42 for window in windows)


def test_select_clips_is_non_overlapping_and_ranked():
    windows = build_windows(_talk(), min_seconds=10, max_seconds=36)
    clips = select_clips(windows, max_clips=3, min_gap=1.0)
    assert 1 <= len(clips) <= 3
    ordered = sorted(clips, key=lambda item: item.start)
    for left, right in zip(ordered, ordered[1:]):
        assert left.end <= right.start + 0.01
    assert all(clip.title for clip in clips)


def test_heuristic_title_keeps_the_first_sentence():
    title = heuristic_title("Why does this fail? Because the setup is wrong. Extra.")
    assert title.startswith("Why does this fail")


def test_llm_payload_is_applied_when_valid(monkeypatch):
    current = build_windows(_talk(), min_seconds=10, max_seconds=36)
    client = HeuristicClient(
        {
            "clips": [
                {
                    "start": 3.0,
                    "end": 22.0,
                    "title": "The secret mistake",
                    "score": 91,
                    "hook": "Why does nobody talk about this?",
                    "reasons": ["question", "specific"],
                }
            ]
        }
    )
    payload = client.complete_json("sys", "user")
    refined = apply_llm_clips(current, payload, min_seconds=10, max_seconds=40, max_clips=4)
    assert refined[0].title == "The secret mistake"
    assert refined[0].score == 91


def test_invalid_llm_rows_fall_back_to_heuristic():
    current = build_windows(_talk(), min_seconds=10, max_seconds=36)
    refined = apply_llm_clips(
        current,
        {"clips": [{"start": 9, "end": 9.1, "title": "too short"}]},
        min_seconds=12,
        max_seconds=40,
        max_clips=3,
    )
    assert refined is current or refined == current


def test_extract_json_from_fenced_model_output():
    data = extract_json_object('```json\n{"clips": []}\n```')
    assert data == {"clips": []}


def test_even_split_without_speech():
    windows = fallback_even_windows(90, min_seconds=12, max_seconds=30, max_clips=3)
    assert len(windows) == 3
    assert windows[0].start == 0
    assert windows[-1].end <= 90


def test_short_video_still_yields_one_window():
    windows = fallback_even_windows(3.2, min_seconds=12, max_seconds=45, max_clips=4)
    assert len(windows) == 1
    assert windows[0].end == 3.2
