from app.pipeline.captions import (
    Utterance,
    parse_vtt,
    slice_utterances,
    utterances_to_srt,
)


SAMPLE_VTT = """WEBVTT

00:00:01.000 --> 00:00:03.200
The secret nobody tells you

00:00:03.200 --> 00:00:06.000
is how to stop making this mistake.
"""


def test_parse_vtt_strips_header_and_reads_cues():
    cues = parse_vtt(SAMPLE_VTT)
    assert len(cues) == 2
    assert cues[0].start == 1.0
    assert cues[0].text.startswith("The secret")
    assert cues[1].end == 6.0


def test_srt_roundtrip_offsets_to_clip_origin():
    cues = [
        Utterance(12.0, 14.5, "Hook"),
        Utterance(14.5, 18.0, "Payoff"),
    ]
    srt = utterances_to_srt(cues, offset=12.0)
    assert "00:00:00,000 --> 00:00:02,500" in srt
    assert "Hook" in srt
    sliced = slice_utterances(cues, 13.0, 16.0)
    assert sliced[0].start == 13.0
    assert sliced[-1].end == 16.0
