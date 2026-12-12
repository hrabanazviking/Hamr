"""Exercise the installed FFmpeg with short, generated local test patterns."""

import hashlib
import shutil
import subprocess
import wave
from fractions import Fraction
from pathlib import Path

import pytest

from hamr.movie.media import assemble, inspect_clip, verify

pytestmark = pytest.mark.skipif(
    not all(shutil.which(tool) for tool in ("ffmpeg", "ffprobe")), reason="requires FFmpeg"
)
VIDEO = {"fps": 24, "width": 96, "height": 64}


def _clip(path: Path, *extra: str, source: str = "testsrc") -> Path:
    subprocess.run(
        [
            "ffmpeg",
            "-nostdin",
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            f"{source}=s=96x64:r=24",
            "-frames:v",
            "5",
            "-c:v",
            "libx264",
            "-threads",
            "1",
            "-qp",
            "0",
            "-g",
            "1",
            "-pix_fmt",
            "yuv420p",
            *extra,
            str(path),
        ],
        check=True,
        timeout=30,
    )
    return path


def _wav(path: Path, samples: int, channels: int = 2, rate: int = 44100) -> bytes:
    data = bytes(i % 251 for i in range(samples * channels * 2))
    with wave.open(str(path), "wb") as wav:
        wav.setparams((channels, 2, rate, 0, "NONE", ""))
        wav.writeframes(data)
    return data


@pytest.mark.parametrize("channels", [1, 2])
def test_export_is_repeatable_and_matches_decoded_sources(tmp_path: Path, channels: int) -> None:
    # At 44.1 kHz the cut at 5/24 s lies halfway between two samples.
    clips = [_clip(tmp_path / "a shot.mov"), _clip(tmp_path / "b.mp4", source="testsrc2")]
    master = tmp_path / "master.wav"
    pcm = _wav(master, 18375, channels)
    first, second = tmp_path / "one.mov", tmp_path / "two.mov"
    counts = [5, 5]
    report = assemble(clips, master, first, counts=counts, **VIDEO)
    assert report == verify(clips, master, first, counts=counts, **VIDEO)
    assert report == assemble(clips, master, second, counts=counts, **VIDEO)
    assert first.read_bytes() == second.read_bytes()
    assert report["unique_frames"] > 2
    assert report["frames"] == 10
    assert report["samples"] == 18375
    assert report["channels"] == channels
    assert report["pcm_sha256"] == hashlib.sha256(pcm).hexdigest()
    assert Fraction(report["video_time_base"]) * report["video_duration_ts"] == Fraction(10, 24)
    with pytest.raises(ValueError, match="streams"):
        inspect_clip(first, frames=10, **VIDEO)
    with pytest.raises(ValueError, match="shot sequence"):
        verify(clips[::-1], master, first, counts=counts, **VIDEO)
    altered = bytearray(master.read_bytes())
    altered[-1] ^= 1
    master.write_bytes(altered)
    with pytest.raises(ValueError, match="PCM differs"):
        verify(clips, master, first, counts=counts, **VIDEO)
    with pytest.raises(ValueError, match="ffmpeg"):
        assemble(clips, master, first, counts=counts, **VIDEO)
    assert first.read_bytes() == second.read_bytes()


def test_decode_checks_each_timestamp_not_just_average_rate(tmp_path: Path) -> None:
    # Same five frames in 5/24 s, one displaced by a tenth of a frame.
    path = _clip(
        tmp_path / "jitter.mov",
        "-vf",
        r"settb=1/240,setpts=N*10+eq(N\,2)",
        "-fps_mode",
        "passthrough",
        "-enc_time_base:v",
        "1:240",
    )
    with pytest.raises(ValueError, match="Discontinuous video timing"):
        inspect_clip(path, frames=5, **VIDEO)


def test_identical_pcm_with_late_start(tmp_path: Path) -> None:
    clip = _clip(tmp_path / "shot.mov")
    master = tmp_path / "master.wav"
    _wav(master, 10000, rate=48000)
    late = tmp_path / "late.mov"
    command = ["ffmpeg", "-nostdin", "-v", "error", "-i", str(clip)]
    command += ["-itsoffset", "0.020", "-i", str(master), "-map", "0:v", "-map", "1:a"]
    subprocess.run([*command, "-c", "copy", str(late)], check=True, timeout=30)
    with pytest.raises(ValueError, match="audio to start at zero"):
        verify([clip], master, late, counts=[5], **VIDEO)


def test_extra_data_track_is_not_ignored(tmp_path: Path) -> None:
    clip = _clip(tmp_path / "timecode.mov", "-timecode", "00:00:00:00")
    with pytest.raises(ValueError, match="streams"):
        inspect_clip(clip, frames=5, **VIDEO)


def test_bad_or_missing_picture(tmp_path: Path) -> None:
    path = tmp_path / "clip.mov"
    with pytest.raises(ValueError, match="Missing local"):
        inspect_clip(path, frames=5, **VIDEO)
    _clip(path)
    assert inspect_clip(path, frames=5, **VIDEO)["unique_frames"] > 1
    with pytest.raises(ValueError, match="Expected 6"):
        inspect_clip(path, frames=6, **VIDEO)
    with pytest.raises(ValueError, match="timing"):
        inspect_clip(path, frames=5, width=96, height=64, fps=25)
    with pytest.raises(ValueError, match="yuv420p"):
        inspect_clip(path, frames=5, width=96, height=62, fps=24)
    path.write_bytes(b"not a movie")
    with pytest.raises(ValueError, match="ffprobe"):
        inspect_clip(path, frames=5, **VIDEO)


@pytest.mark.parametrize("offset", [-1, 1])
def test_never_pad_or_truncate(tmp_path: Path, offset: int) -> None:
    master, destination = tmp_path / "master.wav", tmp_path / "out.mov"
    _wav(master, 18375 + offset)
    with pytest.raises(ValueError, match="exact-duration"):
        assemble([tmp_path / "clip.mov"], master, destination, counts=[10], **VIDEO)
    assert not destination.exists()
