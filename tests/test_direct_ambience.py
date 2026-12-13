"""The ambience must survive independent frame renders and the existing WAV reader."""

from __future__ import annotations

import wave
from pathlib import Path
from typing import Any

import numpy as np
import pytest
from numpy.typing import NDArray

from hamr.direct.ambience import write_ambience
from hamr.movie.audio import slice_wav, validate_wav


def _render(
    path: Path,
    *,
    start: int = 0,
    count: int = 96000,
    seed: int = 173,
    wind: float = 0.55,
    water: float = 0.75,
) -> NDArray[np.int16]:
    write_ambience(path, start=start, count=count, seed=seed, wind=wind, water=water)
    validate_wav(path, rate=48000, samples=count)
    with wave.open(str(path), "rb") as source:
        assert source.getparams()[:4] == (2, 2, 48000, count)
        return np.frombuffer(source.readframes(count), dtype="<i2").reshape(-1, 2)


def test_absolute_seeks_preserve_both_channels_and_tails(tmp_path: Path) -> None:
    # Include single-sample cuts, 24 fps, 30000/1001 fps and boundaries of
    # the overlapping beds, including a gust knot and its preceding decay.
    cuts = [0, 1, 2000, 9599, 9600, 9601, 16016, 47999, 76800, 96013]
    full = _render(tmp_path / "full.wav", count=cuts[-1], seed=-7)
    parts = []
    for start, stop in zip(cuts[:-1], cuts[1:], strict=True):
        part = tmp_path / f"{start}.wav"
        parts.append(_render(part, start=start, count=stop - start, seed=-7))
        expected = tmp_path / f"slice-{start}.wav"
        slice_wav(tmp_path / "full.wav", expected, start=start, end=stop)
        assert part.read_bytes() == expected.read_bytes()
    np.testing.assert_array_equal(np.concatenate(parts), full)


def test_seek_does_not_depend_on_float_time_or_total_duration(tmp_path: Path) -> None:
    start = (2**45) * 9600 - 13
    excerpt = _render(tmp_path / "excerpt.wav", start=start, count=64)
    one = _render(tmp_path / "one.wav", start=start + 13, count=1)
    np.testing.assert_array_equal(excerpt[13:14], one)
    assert not np.array_equal(one, excerpt[14:15])


def test_seed_silence_and_spatial_headroom(tmp_path: Path) -> None:
    quiet = _render(tmp_path / "silence.wav", water=0, wind=0)
    assert not quiet.any()
    a = _render(tmp_path / "a.wav", wind=1, water=1)
    b = _render(tmp_path / "b.wav", wind=1, water=1)
    c = _render(tmp_path / "c.wav", wind=1, water=1, seed=174)
    np.testing.assert_array_equal(a, b)
    assert not np.array_equal(a, c)
    signal = a / 32768
    assert np.max(np.abs(signal)) < 0.91
    assert 0.02 < signal.std() < 0.20
    assert 0.1 < np.corrcoef(signal.T)[0, 1] < 0.95
    assert np.max(np.abs(signal.mean(axis=0))) < 0.001


def test_gains_leave_distinct_layers(tmp_path: Path) -> None:
    wind = _render(tmp_path / "wind.wav", wind=1, water=0) / 32768
    water = _render(tmp_path / "water.wav", wind=0, water=1) / 32768
    mix = _render(tmp_path / "mix.wav") / 32768
    # Remove the fixed soft ceiling to check the input gains within PCM rounding.
    expected = 0.55 * np.arctanh(wind / 0.9) + 0.75 * np.arctanh(water / 0.9)
    np.testing.assert_allclose(mix, 0.9 * np.tanh(expected), atol=2 / 32768)
    assert wind.std() > 0.005 and water.std() > 0.005
    # The canopy has much more relative energy below 250 Hz than the brook.
    hz = np.fft.rfftfreq(len(mix), d=1 / 48000)
    trees = np.abs(np.fft.rfft(wind, axis=0)) ** 2
    brook = np.abs(np.fft.rfft(water, axis=0)) ** 2
    tree_bass = float(trees[hz < 250].sum()) / float(trees.sum())
    water_bass = float(brook[hz < 250].sum()) / float(brook.sum())
    assert tree_bass > 2 * water_bass


@pytest.mark.parametrize(
    ("key", "invalid"),
    [
        ("start", -1),
        ("start", False),
        ("count", 0),
        ("count", 1.5),
        ("count", (0xFFFFFFFF - 36) // 4 + 1),
        ("seed", 9.0),
        ("seed", True),
        ("water", -0.0001),
        ("water", 1.0001),
        ("water", float("inf")),
        ("wind", float("nan")),
        ("wind", True),
    ],
)
def test_reject_invalid_request_before_opening(tmp_path: Path, key: str, invalid: Any) -> None:
    path = tmp_path / "invalid.wav"
    with pytest.raises(ValueError):
        _render(path, **{key: invalid})
    assert not path.exists()


def test_never_replace_existing_output(tmp_path: Path) -> None:
    path = tmp_path / "preserve.wav"
    path.write_bytes(b"original")
    with pytest.raises(FileExistsError):
        _render(path)
    assert path.read_bytes() == b"original"
