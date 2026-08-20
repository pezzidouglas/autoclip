from pathlib import Path
import shutil
import subprocess

import pytest

from app.pipeline.captions import Utterance
from app.pipeline.export import export_clip
from app.pipeline.scoring import ScoredWindow

ffmpeg = shutil.which("ffmpeg")
ffprobe = shutil.which("ffprobe")


def _make_fixture(path: Path, seconds: float = 4.0) -> Path:
    cmd = [
        "ffmpeg",
        "-y",
        "-f",
        "lavfi",
        "-i",
        f"color=c=black:s=1280x720:d={seconds}",
        "-f",
        "lavfi",
        "-i",
        f"sine=frequency=440:duration={seconds}",
        "-c:v",
        "libx264",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        "-shortest",
        str(path),
    ]
    result = subprocess.run(cmd, check=False, capture_output=True, text=True)
    if result.returncode != 0:
        pytest.fail(result.stderr[-400:])
    return path


def _probe_size(path: Path) -> tuple[int, int]:
    result = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-select_streams",
            "v:0",
            "-show_entries",
            "stream=width,height",
            "-of",
            "csv=p=0:s=x",
            str(path),
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    width, height = result.stdout.strip().split("x")
    return int(width), int(height)


@pytest.mark.skipif(not ffmpeg or not ffprobe, reason="ffmpeg/ffprobe required")
def test_export_clip_writes_vertical_mp4(tmp_path: Path):
    source = _make_fixture(tmp_path / "source.mp4", seconds=4)
    dest = tmp_path / "clip.mp4"
    window = ScoredWindow(
        start=0.4,
        end=2.4,
        text="Why does this secret work?",
        score=80,
        reasons=["fixture"],
        title="Secret works",
        hook="Why does this secret work?",
    )
    utterances = [Utterance(0.4, 2.4, "Why does this secret work?")]
    export_clip(source, dest, window, utterances)
    assert dest.exists()
    assert dest.stat().st_size > 1000
    width, height = _probe_size(dest)
    assert width == 1080
    assert height == 1920
    assert dest.with_suffix(".srt").exists()
