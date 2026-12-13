"""Exercise the offline reference analyzer via the real module entry point."""

import hashlib
import json
import shutil
import subprocess
import sys
from fractions import Fraction
from pathlib import Path
from typing import Any

import pytest
from PIL import Image

pytestmark = pytest.mark.skipif(
    not all(shutil.which(tool) for tool in ("ffmpeg", "ffprobe")), reason="requires FFmpeg"
)


def _clip(path: Path, *, cut: bool) -> Path:
    # Yellow through frame 9, blue from frame 10. The negative is a continuous pan.
    picture = (
        "color=yellow:s=96x64:r=10:d=1[a];color=blue:s=96x64:r=10:d=1[b];"
        "[a][b]concat=n=2:v=1:a=0,fps=10"
        if cut
        else "testsrc=s=128x64:r=10:d=2,crop=96:64:n:0"
    )
    args = ["ffmpeg", "-nostdin", "-n", "-v", "error", "-f", "lavfi", "-i", picture]
    if cut:
        args += ["-f", "lavfi", "-i", "sine=r=48000:d=1,apad=pad_dur=1", "-c:a", "pcm_s16le"]
    args += ["-c:v", "mpeg4", "-pix_fmt", "yuv420p", "-threads:v", "1", str(path)]
    subprocess.run(args, check=True, timeout=30)
    return path


def _run(path: Path, out: Path, *options: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "hamr.reference_video", str(path), str(out), *options],
        text=True,
        capture_output=True,
        timeout=30,
        check=False,
    )


def _report(path: Path, out: Path, *options: str) -> dict[str, Any]:
    original = hashlib.sha256(path.read_bytes()).hexdigest()
    result = _run(path, out, *options)
    assert result.returncode == 0, result.stderr
    report: dict[str, Any] = json.loads((out / "analysis.json").read_text(encoding="utf-8"))
    assert report["schema"] == "hamr.reference_video.v1"
    assert report["source"]["sha256"] == original == hashlib.sha256(path.read_bytes()).hexdigest()
    assert report["measured"]["decoded_frames"] == 20
    with Image.open(out / "storyboard.png") as sheet:
        sheet.load()
        assert sheet.format == "PNG"
    brief = (out / "review.md").read_text(encoding="utf-8")
    assert all(shot["id"] in brief for shot in report["shots"])
    return report


def test_known_cut_stills_and_silence(tmp_path: Path) -> None:
    path = _clip(tmp_path / "hard cut.mov", cut=True)
    out = tmp_path / "shot review"
    report = _report(path, out)
    measured = report["measured"]
    video = measured["video"]
    assert video["codec_name"] == "mpeg4"
    assert Fraction(video["avg_frame_rate"]) == 10
    tick = Fraction(video["time_base"])
    assert measured["origin_pts"] == 0
    assert report["segmentation"]["mode"] == "estimated"
    assert [shot["id"] for shot in report["shots"]] == ["s001", "s002"]
    for second, shot in enumerate(report["shots"]):
        assert (shot["start_s"], shot["end_s"]) == (second, second + 1)
        assert (shot["start_pts"] * tick, shot["end_pts"] * tick) == (second, second + 1)
        start = second * 10
        assert (shot["start_frame"], shot["end_frame"]) == (start, start + 10)
        for role, frame in (("first", start), ("mid", start + 5), ("last", start + 9)):
            sample = shot["samples"][role]
            assert sample["frame"] == frame
            assert sample["time_s"] == frame / 10
            assert sample["pts"] * tick == Fraction(frame, 10)
            with Image.open(out / sample["path"]) as image:
                pixel = image.convert("RGB").getpixel((image.width // 2, image.height // 2))
                expected = (255, 255, 0) if second == 0 else (0, 0, 255)
                assert pixel == pytest.approx(expected, abs=5)

    (stream,) = measured["audio_streams"]
    assert stream["codec_name"] == "pcm_s16le"
    assert int(stream["sample_rate"]) == 48000
    audio = measured["audio"]
    assert -26 < audio["integrated_lufs"] < -19
    assert audio["true_peak_dbtp"] == pytest.approx(-18, abs=0.5)
    (interval,) = audio["silence"]
    # The last zero crossing can precede the padded silence by a few samples.
    assert interval["start_s"] == pytest.approx(1, abs=0.001)
    assert interval["end_s"] == pytest.approx(2, abs=0.001)

    before = (out / "analysis.json").read_bytes()
    assert _run(path, out, "--single-shot").returncode != 0
    assert (out / "analysis.json").read_bytes() == before


def test_continuous_pan_without_audio(tmp_path: Path) -> None:
    path = _clip(tmp_path / "pan.mov", cut=False)
    report = _report(path, tmp_path / "pan", "--threshold", "0.3")
    assert report["measured"]["audio_streams"] == []
    assert report["measured"]["audio"] is None
    assert report["segmentation"]["mode"] == "estimated"
    (shot,) = report["shots"]
    assert (shot["start_frame"], shot["end_frame"]) == (0, 20)
    assert (shot["start_s"], shot["end_s"]) == (0, 2)


def test_overrides_replace_estimates(tmp_path: Path) -> None:
    path = _clip(tmp_path / "two.mov", cut=True)
    single = _report(path, tmp_path / "single", "--single-shot")
    assert single["segmentation"]["mode"] == "single"
    assert [shot["end_frame"] for shot in single["shots"]] == [20]
    manual = _report(path, tmp_path / "manual", "--cut", "0.5", "--cut", "1.5")
    assert manual["segmentation"]["mode"] == "manual"
    assert [(s["start_frame"], s["end_frame"]) for s in manual["shots"]] == [
        (0, 5),
        (5, 15),
        (15, 20),
    ]
    assert _run(path, tmp_path / "conflict", "--single-shot", "--cut", "1").returncode != 0


def test_invalid_media_leaves_no_report(tmp_path: Path) -> None:
    path, out = tmp_path / "invalid.mov", tmp_path / "review"
    path.write_bytes(b"not a video")
    result = _run(path, out)
    assert result.returncode != 0
    assert "ffprobe" in result.stderr and "Traceback" not in result.stderr
    assert not out.exists()
