"""Checks for exact reference timing, invalid inputs and partial output prevention."""

import json
import shutil
import subprocess
from fractions import Fraction
from pathlib import Path

import pytest

from hamr.reference_video import analyze, media
from hamr.reference_video.timeline import Timeline, estimate


def test_score_threshold_is_inclusive_and_frame_zero_is_always_the_start() -> None:
    assert estimate([1, 0.299999, 0.3, 0.300001], 0.3) == [2, 3]
    assert estimate([0, 1], 1) == [1]
    for threshold in (0, -1, 1.000001, float("nan"), float("inf")):
        with pytest.raises(ValueError, match="threshold"):
            estimate([0, 1], threshold)


def test_manual_snap_and_midpoint_use_the_presentation_clock() -> None:
    clock = Timeline([10, 11, 18, 19, 20], Fraction(1, 10), "last_frame_duration")
    assert clock.manual([Fraction("0.1"), Fraction("0.101")]) == [1, 2]
    first, second = clock.shots([1])
    assert {sample["frame"] for sample in first["samples"].values()} == {0}
    assert second["samples"]["mid"]["frame"] == 1  # Visible from 0.1 to 0.8 seconds.
    for times in (["0"], ["-1"], ["1"], ["0.91"], ["0.11", "0.8"], ["0.9", "0.1"]):
        with pytest.raises(ValueError, match="distinct interior"):
            clock.manual([Fraction(t) for t in times])
    for invalid in ([], [10], [10, 10], [2, 3, 1]):
        with pytest.raises(ValueError, match="presentation"):
            Timeline(invalid, Fraction(1, 10), "last_frame_duration")


def test_only_nonempty_local_files_and_known_demuxers(tmp_path: Path) -> None:
    empty = tmp_path / "empty.mov"
    empty.touch()
    playlist = tmp_path / "stream.m3u8"
    playlist.write_text("#EXTM3U\n", encoding="utf-8")
    for path in (empty, playlist, tmp_path, Path("https://example.invalid/sample.mp4")):
        with pytest.raises(ValueError, match="local"):
            media.local_input(path)
    local = tmp_path / "-clip.MP4"
    local.write_bytes(b"placeholder")
    args = media.local_input(local)
    assert args[args.index("-protocol_whitelist") + 1] == "file"
    assert args[args.index("-f") + 1] == "mov"
    assert args[-1] == str(local.resolve())


@pytest.fixture
def offset_video(tmp_path: Path) -> Path:
    if not all(shutil.which(tool) for tool in ("ffmpeg", "ffprobe")):
        pytest.skip("requires FFmpeg")
    path = tmp_path / "offset.mov"
    args = ["ffmpeg", "-v", "error", "-nostdin", "-n", "-f", "lavfi"]
    args += ["-i", "testsrc=size=96x64:rate=10:d=0.4"]
    args += ["-f", "lavfi", "-i", "anullsrc=r=48000:cl=mono:d=1"]
    args += ["-vf", r"setpts=10+N+6*gte(N\,2)", "-fps_mode", "passthrough"]
    args += ["-c:v", "mpeg4", "-threads:v", "1", "-pix_fmt", "yuv420p", "-c:a", "pcm_s16le"]
    subprocess.run([*args, str(path)], check=True, timeout=30)
    return path


def test_nonzero_pts_variable_rate_and_silent_track(tmp_path: Path, offset_video: Path) -> None:
    out = tmp_path / "silent"
    report = analyze(offset_video, out)
    assert report == json.loads((out / "analysis.json").read_text(encoding="utf-8"))
    info = report["measured"]
    assert info["origin_pts"] * Fraction(info["video"]["time_base"]) == 1
    assert info["duration_s"] == 1
    assert info["audio"]["integrated_lufs"] is None
    assert info["audio"]["true_peak_dbtp"] is None
    assert info["audio"]["silence"] == [{"start_s": 0.0, "end_s": 1.0}]
    (shot,) = report["shots"]
    assert shot["samples"]["mid"]["frame"] == 1
    assert shot["samples"]["mid"]["time_s"] == 0.1
    assert shot["samples"]["last"]["time_s"] == 0.9


def test_embedded_mix_notes_cannot_replace_measurements(tmp_path: Path, offset_video: Path) -> None:
    tagged = tmp_path / "tagged.mkv"
    notes = 'archive {"input_i":"-10","input_tp":"-5"} ] silence_start: 0.7'
    subprocess.run(
        [
            "ffmpeg",
            "-nostdin",
            "-n",
            "-v",
            "error",
            "-i",
            str(offset_video),
            "-metadata",
            f"comment={notes}",
            "-c",
            "copy",
            str(tagged),
        ],
        check=True,
        timeout=30,
    )
    audio = media.audio_levels(media.local_input(tagged), 1)
    assert audio["integrated_lufs"] is None
    assert audio["true_peak_dbtp"] is None
    assert audio["silence"] == [{"start_s": 0.0, "end_s": 1.0}]


def test_extraction_failure_does_not_publish(
    tmp_path: Path, offset_video: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fail(source: list[str], stream: int, folder: Path, samples: dict[int, str]) -> None:
        (folder / "orphan.png").touch()
        raise OSError("disk full")

    monkeypatch.setattr(media, "extract", fail)
    with pytest.raises(OSError, match="disk full"):
        analyze(offset_video, tmp_path / "partial", cuts=[])
    assert list(tmp_path.iterdir()) == [offset_video]
