"""Tests for object cue attacks, tails and the shared PCM timeline."""

import wave
from pathlib import Path
from typing import Any

import numpy as np
import pytest
from numpy.typing import NDArray

from hamr.movie.audio import validate_wav, wav_layout
from hamr.movie.props.mixer import mix


def _cue(sample: int, sound: str, gain: float = 0) -> dict[str, Any]:
    return {"sample": sample, "sound": sound, "gain_db": gain}


def _read(path: Path) -> NDArray[np.int16]:
    info = wav_layout(path)
    assert info.channels == 1
    return np.fromfile(path, dtype="<i2", offset=info.offset)


def _asset(path: Path, *, rate: int = 48000, channels: int = 1) -> str:
    with wave.open(str(path), "wb") as out:
        out.setparams((channels, 2, rate, 0, "NONE", "not compressed"))
        out.writeframes(np.array([-32768, -1, 1, 32767], dtype="<i2").tobytes())
    return str(path.resolve())


def test_absolute_sample_offsets_and_unity_source(tmp_path: Path) -> None:
    """A sample on the right boundary belongs only to the next slice."""
    source = _asset(tmp_path / "hit.wav")
    base = 2**32
    events = [_cue(base + 2, source), _cue(base + 7, source)]
    out = tmp_path / "solo.wav"
    mix(events, out, start=base, end=base + 7, rate=48000)
    validate_wav(out, rate=48000, samples=7)
    assert _read(out).tolist() == [0, 0, -32768, -1, 1, 32767, 0]
    saved = out.read_bytes()
    with pytest.raises(FileExistsError):
        mix([], out, start=0, end=1, rate=48000)
    assert saved == out.read_bytes()
    mix([], tmp_path / "silent.wav", start=0, end=3, rate=48000)
    assert _read(tmp_path / "silent.wav").tolist() == [0, 0, 0]


def test_clipping_and_gain(tmp_path: Path) -> None:
    """Clip after summation without wrapping, limiting quiet samples or changing tails."""
    source = _asset(tmp_path / "hit.wav")
    events = [_cue(0, source), _cue(0, source), _cue(4, source, -20)]
    out = tmp_path / "overlap.wav"
    mix(events, out, start=0, end=8, rate=48000)
    assert _read(out).tolist() == [-32768, -2, 2, 32767, -3277, 0, 0, 3277]


@pytest.mark.parametrize("rate", [8000, 44100, 96000])
def test_resume_during_overlapping_tails(tmp_path: Path, rate: int) -> None:
    """Reconstruct across fractional samples per video frame and exact onset boundaries."""
    cut = 5 * rate // 24
    source = _asset(tmp_path / "hit.wav", rate=rate)
    events = [
        _cue(37, "bell", -2),
        _cue(cut - 5, "tap", -4),
        _cue(cut - 1, source, -3),
        _cue(cut, "bell", -6),
    ]
    out = tmp_path / "full.wav"
    mix(events, out, start=0, end=2 * rate, rate=rate)
    parts = []
    for first, last in ((0, cut), (cut, cut + 1), (cut + 1, 2 * rate)):
        path = tmp_path / f"{first}.wav"
        mix(events, path, start=first, end=last, rate=rate)
        validate_wav(path, rate=rate, samples=last - first)
        parts.append(_read(path))
    assert np.array_equal(np.concatenate(parts), _read(out))
    assert not np.any(parts[0][:37]) and parts[0][37] != 0
    assert not np.any(parts[-1][-rate // 4 :])


@pytest.mark.parametrize("sound,frequency", [("bell", 740), ("tap", 192)])
def test_distinct_synthetic_voices(tmp_path: Path, sound: str, frequency: int) -> None:
    """Each sound starts at the trigger, has the intended pitch and retains headroom."""
    out = tmp_path / "voice.wav"
    mix([_cue(99, sound)], out, start=0, end=72100, rate=48000)
    samples = _read(out)
    assert np.flatnonzero(samples)[0] == 99
    assert np.max(np.abs(samples)) == 16384
    peak = np.argmax(np.abs(np.fft.rfft(samples))) * 48000 / len(samples)
    assert abs(peak - frequency) < 4


def test_invalid_sound_or_timing_publishes_nothing(tmp_path: Path) -> None:
    """Reject mismatched assets, invalid gains and fractional sample positions."""
    stereo = _asset(tmp_path / "stereo.wav", channels=2)
    other = _asset(tmp_path / "other.wav", rate=44100)
    out = tmp_path / "failed.wav"
    for event in (
        _cue(0, stereo),
        _cue(0, other),
        _cue(0, "relative.wav"),
        _cue(-1, "bell"),
        _cue(0, "bell", float("nan")),
        _cue(0, "bell", 1),
        _cue(0, "tap", -61),
        {**_cue(0, "tap"), "sample": 1.2},
    ):
        with pytest.raises(ValueError):
            mix([event], out, start=0, end=1024, rate=48000)
        assert not out.exists()
    for first, last, rate in ((0, 0, 44100), (-1, 1, 44100), (0, 1, 0)):
        with pytest.raises(ValueError):
            mix([], out, start=first, end=last, rate=rate)
        assert not out.exists()
