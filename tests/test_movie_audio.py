"""Sample-clock and failure cases for local movie audio."""

from __future__ import annotations

import wave
from pathlib import Path

import numpy as np
import pytest

from hamr.movie.audio import alignment, demo_score, slice_wav, validate_wav


def _wav(path: Path, pcm: np.ndarray, rate: int = 48000) -> Path:
    with wave.open(str(path), "wb") as out:
        out.setparams((1 if pcm.ndim == 1 else pcm.shape[1], 2, rate, len(pcm), "NONE", ""))
        out.writeframes(pcm.astype("<i2").tobytes())
    return path


def _samples(path: Path) -> np.ndarray:
    with wave.open(str(path), "rb") as src:
        return np.frombuffer(src.readframes(src.getnframes()), dtype="<i2").astype(int)


def test_demo_mix_is_exact_and_repeatable(tmp_path: Path) -> None:
    demo_score(tmp_path)
    master = tmp_path / "master.wav"
    melody = tmp_path / "melody.wav"
    pulse = tmp_path / "pulse.wav"
    for path in (master, melody, pulse):
        validate_wav(path, rate=48000, samples=96000)
    mix = _samples(master)
    assert 15000 < np.max(np.abs(mix)) < 32767
    np.testing.assert_array_equal(mix, _samples(melody) + _samples(pulse))
    assert alignment(master, master)["max_abs_lag_samples"] == 0
    with pytest.raises(ValueError, match="already exist"):
        demo_score(tmp_path)
    again = tmp_path / "again"
    again.mkdir()
    demo_score(again)
    assert master.read_bytes() == (again / "master.wav").read_bytes()


def test_stereo_slices_preserve_every_channel_sample(tmp_path: Path) -> None:
    audio = np.arange(202).reshape(-1, 2) - 101
    path = _wav(tmp_path / "master.wav", audio, 44100)
    for start, end in ((0, 1), (1, 100), (100, 101)):
        dest = tmp_path / f"{start}.wav"
        slice_wav(path, dest, start=start, end=end)
        validate_wav(dest, rate=44100, samples=end - start)
        np.testing.assert_array_equal(_samples(dest), audio[start:end].ravel())
    with pytest.raises(FileExistsError):
        slice_wav(path, path, start=0, end=1)
    for first, last in ((-1, 1), (0, 0), (5, 4), (0, 102), (False, 1)):
        with pytest.raises(ValueError, match="sample interval"):
            slice_wav(path, tmp_path / "bad.wav", start=first, end=last)
    assert not (tmp_path / "bad.wav").exists()
    for samples in (100, 102):
        with pytest.raises(ValueError, match="expected"):
            validate_wav(path, rate=44100, samples=samples)
    with pytest.raises(ValueError, match="expected"):
        validate_wav(path, rate=48000, samples=101)


def test_no_rounding_float_counts(tmp_path: Path) -> None:
    path = _wav(tmp_path / "master.wav", np.array([10, 20]))
    with pytest.raises(ValueError):
        validate_wav(path, rate=48000, samples=2.0)  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        slice_wav(path, tmp_path / "bad.wav", start=0, end=1.0)  # type: ignore[arg-type]


def test_riff_metadata_truncation_and_invalid_layouts(tmp_path: Path) -> None:
    path = _wav(tmp_path / "source.wav", np.array([1, 3, 5, 7]))
    good = path.read_bytes()
    metadata = b"JUNK\x03\0\0\0xyz\0"

    def riff(body: bytes) -> bytes:
        return b"RIFF" + len(body).to_bytes(4, "little") + body

    path.write_bytes(riff(good[8:36] + metadata + good[36:]))
    validate_wav(path, rate=48000, samples=4)
    for bad in (
        b"",
        good[:-1],
        good + b"?",
        good[:20] + b"\x03" + good[21:],  # float format
        good[:34] + b"\x0f" + good[35:],  # nominal 15-bit payload
        good[:32] + b"\x03" + good[33:],  # bad block alignment
        riff(good[8:40] + b"\x09\0\0\0" + good[44:] + b"xx"),  # half sample plus pad
        riff(good[8:] + good[36:]),  # duplicate data
    ):
        path.write_bytes(bad)
        with pytest.raises(ValueError):
            validate_wav(path, rate=48000, samples=4)


@pytest.mark.parametrize("lag", [-4800, 1, 960, 4800, 4801])
def test_measure_shifted_score(tmp_path: Path, lag: int) -> None:
    demo_score(tmp_path)
    master = tmp_path / "master.wav"
    shifted = np.roll(_samples(master), lag)
    if lag > 0:
        shifted[:lag] = 0
    else:
        shifted[lag:] = 0
    observed = _wav(tmp_path / "observed.wav", shifted)
    if abs(lag) > 4800:
        with pytest.raises(ValueError, match="exceeds"):
            alignment(master, observed)
        return
    result = alignment(master, observed)
    assert result["max_abs_lag_samples"] == abs(lag)
    assert [w["lag_samples"] for w in result["windows"]] == [lag] * 4


def test_distinguish_early_and_late_windows_in_stereo(tmp_path: Path) -> None:
    rng = np.random.default_rng(77)
    mono = rng.integers(-2000, 2000, 48000)
    stereo = np.column_stack([mono, -mono])
    observed = np.concatenate([np.roll(stereo[:24000], -15, 0), np.roll(stereo[24000:], 25, 0)])
    result = alignment(_wav(tmp_path / "ref.wav", stereo), _wav(tmp_path / "obs.wav", observed))
    assert [w["lag_samples"] for w in result["windows"]] == [-15, 25]


def test_alignment_requires_reliable_signal_and_matching_clock(tmp_path: Path) -> None:
    rng = np.random.default_rng(42)
    reference = _wav(tmp_path / "ref.wav", rng.integers(-500, 500, 12000))
    observed = tmp_path / "observed.wav"
    with pytest.raises(ValueError, match="matching WAV"):
        alignment(reference, _wav(observed, np.zeros(12000), rate=44100))
    with pytest.raises(ValueError, match="silent"):
        alignment(reference, _wav(observed, np.zeros(12000)))
    with pytest.raises(ValueError, match="poor"):
        alignment(reference, _wav(observed, rng.integers(-500, 500, 12000)))
    repeated = _wav(observed, np.tile(np.arange(200), 60))
    with pytest.raises(ValueError, match="ambiguous"):
        alignment(repeated, repeated)
