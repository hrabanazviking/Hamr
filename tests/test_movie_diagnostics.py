"""Local FFmpeg checks against known intervals, including deliberately misleading tags."""

import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from hamr.movie.diagnostics import diagnose

pytestmark = pytest.mark.skipif(
    not all(shutil.which(tool) for tool in ("ffmpeg", "ffprobe")), reason="requires FFmpeg"
)


def _clip(path: Path, picture: str, *extra: str, sound: str | None = None) -> Path:
    cmd = ["ffmpeg", "-v", "error", "-nostdin", "-n", "-f", "lavfi", "-i", picture]
    if sound:
        cmd += ["-f", "lavfi", "-i", sound, "-c:a", "pcm_s16le"]
    cmd += ["-c:v", "libx264", "-threads:v", "1", "-g", "1", "-qp", "0", "-pix_fmt", "yuv420p"]
    subprocess.run([*cmd, *extra, str(path)], check=True, timeout=30)
    return path


def test_half_open_flags_through_last_frame_and_input_levels(tmp_path: Path) -> None:
    picture = (
        "color=black:r=10:s=96x64:d=0.5[a];color=blue:r=10:s=96x64:d=0.5[b];"
        "testsrc2=r=10:s=96x64:d=0.5[c];color=black:r=10:s=96x64:d=0.5[d];"
        "[a][b][c][d]concat=n=4:v=1:a=0,fps=10"
    )
    fake = (
        "comment=lavfi.black_start=999\nlavfi.silence_start=123\n"
        '[Parsed_loudnorm_1 @ a] {"input_i":"7","input_tp":"3"}'
    )
    path = _clip(
        tmp_path / "dark hold.mov",
        picture,
        "-metadata",
        fake,
        sound="sine=r=48000:d=0.5,adelay=500:all=1,apad=pad_dur=1",
    )
    original = hashlib.sha256(path.read_bytes()).hexdigest()
    report = diagnose(path)
    assert report["sha256"] == original == hashlib.sha256(path.read_bytes()).hexdigest()
    assert report["decoded_frames"] == 20 and report["duration_s"] == 2
    assert report["fps"] == "10" and report["cadence"] == "cfr"
    assert "passed" not in report and "approved" not in report
    flags = [(f["kind"], f["start_frame"], f["end_frame_exclusive"]) for f in report["flags"]]
    assert flags == [
        ("black", 0, 5),
        ("freeze", 0, 5),
        ("silence", 0, 5),
        ("freeze", 5, 10),
        ("silence", 10, 20),
        ("black", 15, 20),
        ("freeze", 15, 20),
    ]
    audio = report["audio"]
    assert audio["decoded_samples"] == 96000 and audio["sample_rate"] == 48000
    assert audio["timestamp_discontinuities"] == 0
    assert audio["start_offset_s"] == audio["end_offset_s"] == 0
    if audio["loudness_measured"]:
        assert audio["true_peak_dbtp"] == pytest.approx(-18.06, abs=0.1)
        assert -26 < audio["integrated_lufs"] < -21
    assert list(tmp_path.iterdir()) == [path]


def test_absent_audio_and_displaced_frame_despite_nominal_24fps(tmp_path: Path) -> None:
    path = _clip(
        tmp_path / "jitter.mp4",
        "testsrc=s=96x64:r=24:d=1",
        "-vf",
        r"settb=1/240,setpts=N*10+eq(N\,2)",
        "-fps_mode",
        "passthrough",
        "-enc_time_base:v",
        "1:240",
    )
    with pytest.raises(ValueError, match="audio"):
        diagnose(path)
    result = diagnose(path, require_audio=False)
    assert result["audio"] is None and result["audio_streams"] == 0
    assert result["decoded_frames"] == 24 and result["duration_s"] == 1
    assert result["fps"] is None and result["cadence"] == "vfr"
    assert [f["start_frame"] for f in result["flags"] if f["kind"] == "cadence"] == [1, 2]


def test_fractional_rate_and_wholly_silent_track_are_json_safe(tmp_path: Path) -> None:
    path = _clip(
        tmp_path / "silent.mov", "testsrc=s=96x64:r=24000/1001:d=1", sound="anullsrc=r=48000:d=1"
    )
    report = diagnose(path)
    assert report["fps"] == "24000/1001" and report["cadence"] == "cfr"
    assert report["decoded_frames"] == 24
    assert report["audio"]["true_peak_dbtp"] is None
    assert report["audio"]["end_offset_s"] == pytest.approx(-0.001)
    assert report["flags"] == [{"kind": "silence", "start_frame": 0, "end_frame_exclusive": 24}]
    json.dumps(report, allow_nan=False)


def test_cli_places_late_silence_on_the_video_timeline(tmp_path: Path) -> None:
    path = _clip(
        tmp_path / "late.mov",
        "testsrc=s=96x64:r=10:d=1",
        "-af",
        "asetpts=PTS+0.3/TB",
        sound="anullsrc=r=48000:d=0.5",
    )
    run = subprocess.run(
        [sys.executable, "-m", "hamr.movie", "diagnose", str(path)],
        text=True,
        capture_output=True,
        check=True,
        timeout=30,
    )
    report = json.loads(run.stdout)
    assert report["audio"]["start_offset_s"] == pytest.approx(0.3)
    assert report["audio"]["end_offset_s"] == pytest.approx(-0.2)
    assert report["flags"] == [{"kind": "silence", "start_frame": 3, "end_frame_exclusive": 8}]


@pytest.mark.parametrize("count", [2, 3, 4])
def test_picture_threshold_at_150_ms(tmp_path: Path, count: int) -> None:
    path = _clip(tmp_path / "black.mov", "color=black:s=96x64:r=20", "-frames:v", str(count))
    flags = diagnose(path, require_audio=False)["flags"]
    assert [f["kind"] for f in flags] == (["black", "freeze"] if count >= 3 else [])


def test_nonlocal_invalid_and_disguised_playlist_are_rejected(tmp_path: Path) -> None:
    invalid = tmp_path / "invalid.mov"
    for path in [Path("https://example.invalid/clip.mp4"), invalid, tmp_path]:
        with pytest.raises(ValueError):
            diagnose(path)
    invalid.write_bytes(b"#EXTM3U\n#EXTINF:1\nmissing.ts\n")
    with pytest.raises(ValueError, match="ffprobe"):
        diagnose(invalid, require_audio=False)
