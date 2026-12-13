"""Exercise delivery and re-verification with actual PPM, PNG, MOV and MP4 files."""

import hashlib
import json
import shutil
import subprocess
import wave
from fractions import Fraction
from pathlib import Path

import pytest
from PIL import Image

from hamr.direct.encode import export, verify_export
from hamr.direct.scene import Scene, example

ffmpeg = pytest.mark.skipif(
    not all(shutil.which(tool) for tool in ("ffmpeg", "ffprobe")), reason="requires FFmpeg"
)


def _fixture(root: Path, suffix: str = "ppm", fps: int = 24) -> tuple[Scene, list[Path], Path]:
    fields = example().model_dump()
    fields.update(width=96, height=64, mock_width=96, mock_height=64, mock_start=0, mock_count=3)
    scene = Scene.model_validate({**fields, "fps": fps, "frames": 5})
    paths = []
    for i in range(scene.frames):
        batch = root / f"batch {i // 3}"
        batch.mkdir(exist_ok=True)
        path = batch / f"frame-{i:06d}.{suffix}"
        Image.new("RGB", (96, 64), (16 + 32 * i, 75, 171)).save(path)
        paths.append(path)
    out = root / "100% delivery"
    out.mkdir()
    return scene, paths, out


@ffmpeg
@pytest.mark.parametrize(("suffix", "fps"), [("ppm", 24), ("png", 48)])
def test_roundtrip_and_pcm_integrity(tmp_path: Path, suffix: str, fps: int) -> None:
    """Both render formats yield frame-accurate output, including a partial final AAC block."""
    scene, paths, out = _fixture(tmp_path, suffix, fps)
    report = export(paths, out, scene)
    assert json.loads(json.dumps(report)) == verify_export(out, scene)
    assert set(report["files"]) == {"picture.mov", "ambience.wav", "master.mov", "preview.mp4"}
    samples = scene.frames * 48000 // fps
    assert samples % 1024
    for stream in (report["master"], report["preview"]):
        assert stream["frames"] == stream["unique_frames"] == scene.frames
        assert stream["samples"] == samples
        assert stream["channels"] == 2 and stream["sample_rate"] == 48000
        assert Fraction(stream["video_time_base"]) * stream["video_duration_ts"] == Fraction(
            scene.frames, fps
        )
    preview = report["preview"]
    assert preview["video_start_pts"] == preview["audio_start_pts"] == 0
    assert Fraction(preview["audio_time_base"]) * preview["audio_duration_ts"] == Fraction(
        samples, 48000
    )
    wav = out / "ambience.wav"
    with wave.open(str(wav), "rb") as audio:
        pcm = audio.readframes(samples + 1)
    assert len(pcm) == 4 * samples and any(pcm)
    assert hashlib.sha256(pcm).hexdigest() == report["master"]["pcm_sha256"]
    with pytest.raises(ValueError, match="already exists"):
        export(paths, out, scene)
    assert report["files"] == {
        p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in out.iterdir()
    }
    changed = bytearray(wav.read_bytes())
    changed[-1] ^= 1
    wav.write_bytes(changed)
    with pytest.raises(ValueError, match="PCM differs"):
        verify_export(out, scene)


@ffmpeg
def test_delayed_preview_is_rejected(tmp_path: Path) -> None:
    """A valid master cannot hide an independently shifted AAC stream."""
    scene, paths, out = _fixture(tmp_path)
    export(paths, out, scene)
    original = (out / "preview.mp4").rename(tmp_path / "original.mp4")
    command = ["ffmpeg", "-nostdin", "-v", "error", "-n", "-i", str(original)]
    command += ["-itsoffset", "0.05", "-i", str(original), "-map", "0:v", "-map", "1:a"]
    subprocess.run([*command, "-c", "copy", out / "preview.mp4"], check=True, timeout=30)
    with pytest.raises(ValueError, match="AAC to start at zero"):
        verify_export(out, scene)


def test_invalid_sources_do_not_publish(tmp_path: Path) -> None:
    """Do not guess missing, out-of-order or wrong-sized frames."""
    scene, paths, out = _fixture(tmp_path)
    with pytest.raises(ValueError, match="one PPM or PNG"):
        export(paths[1:], out, scene)
    with pytest.raises(ValueError, match="out-of-order"):
        export(paths[::-1], out, scene)
    Image.new("RGB", (96, 66)).save(paths[-1])
    with pytest.raises(ValueError, match="96x64"):
        export(paths, out, scene)
    assert not list(out.iterdir())
    (out / "master.mov").symlink_to("missing")
    with pytest.raises(ValueError, match="already exists"):
        export(paths, out, scene)
