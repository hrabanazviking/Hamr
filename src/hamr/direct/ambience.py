"""Procedural forest ambience on the scene's absolute 48 kHz sample clock."""

from __future__ import annotations

import math
import wave
from pathlib import Path

import numpy as np
from numpy.typing import NDArray

_Signal = NDArray[np.float64]
_RATE = 48_000
_HOP = _RATE // 5
_WINDOW = np.sin(np.pi * np.arange(2 * _HOP) / (2 * _HOP))


def _spectrum(*points: tuple[int, float]) -> _Signal:
    """Shape complex Gaussian noise for unit expected RMS after the inverse FFT."""
    hz, db = zip(*points, strict=True)
    bins = np.fft.rfftfreq(2 * _HOP, 1 / _RATE)
    curve = 10 ** (np.interp(bins, hz, db) / 20)
    curve[0] = curve[-1] = 0
    return np.asarray(curve * (_HOP / np.linalg.norm(curve)))


# Frequency in Hz, relative level in dB. Leave room for the little water transients.
_TREES = _spectrum((0, -70), (55, -13), (150, 0), (400, -6), (1200, -21), (5000, -65))
_LEAVES = _spectrum((0, -55), (540, -13), (1700, 0), (4100, -4), (8200, -12), (16000, -54))
_RUSH = _spectrum((0, -60), (100, -24), (280, -3), (620, 0), (1150, -4), (4200, -24), (9500, -58))
_SPRAY = _spectrum((0, -60), (850, -12), (2700, 0), (5500, -4), (10500, -13), (18000, -52))


def _random(seed: int, layer: int, index: int) -> np.random.Generator:
    # The predecessor of the first packet has index -1. Keep layers independent
    # so muting the wind never changes which drops the listener hears.
    state = np.random.SeedSequence(seed, spawn_key=(layer, index + 1))
    return np.random.Generator(np.random.PCG64(state))


def _bed(rng: np.random.Generator, curve: _Signal, width: float) -> _Signal:
    """Correlated low frequencies and wider diffuse high frequencies fold down to mono."""
    re, im = rng.standard_normal((2, 2, len(curve)))
    mid, side = np.fft.irfft((re + 1j * im) * curve)
    side *= width
    return np.stack((mid + side, mid - side), axis=1) / math.sqrt(1 + width**2)


def _wind(seed: int, index: int) -> _Signal:
    rng = _random(seed, 1, index)
    # A slow gust moves across several packets. Each clump of leaves flutters
    # faster, with a different attack and release in the two sides of the canopy.
    knot, phase = divmod(index, 8)
    x = np.arange(2 * _HOP)[:, None] / _HOP
    t = np.minimum((phase + x) / 8, 1.0)
    lo, hi = (_random(seed, 2, k).uniform(0.39, 1.19) for k in (knot, knot + 1))
    gust = lo + (hi - lo) * t**2 * (3 - 2 * t)
    flutter = np.full((2 * _HOP, 2), 0.64)
    for _ in range(3):
        center = rng.uniform(0, 2)
        width = rng.uniform(0.13, 0.60)
        flutter += rng.uniform(0.04, 0.36, 2) * np.exp(-(((x - center) / width) ** 2))
    return np.asarray(
        0.047 * gust * _bed(rng, _TREES, 0.42)
        + 0.027 * gust**1.3 * flutter * _bed(rng, _LEAVES, 0.88)
    )


def _bubbles(signal: _Signal, rng: np.random.Generator) -> None:
    """Short rising resonances of air pockets with occasional brighter drops.

    A rough free-bubble estimate gives frequency in Hz near 3.26 / radius in
    metres. Smaller bubbles ring faster and decay sooner. The pressure envelope
    and upward pitch drift at the surface are artistic approximations.
    """
    count = rng.poisson(43)
    for n in range(count + rng.poisson(0.38)):
        drop = n >= count
        onset = int(rng.integers(_HOP))
        radius = rng.uniform(0.0014, 0.0039) if drop else math.exp(rng.uniform(-7.2, -4.5))
        hz = 3.26 / radius
        decay = 0.017 if drop else rng.uniform(0.005, 0.011) * (1000 / hz) ** 0.5
        t = np.arange(round(8 * decay * _RATE)) / _RATE
        sweep = 0.12 if drop else rng.uniform(0.012, 0.085)
        phase = math.tau * hz * (t + sweep * (t + decay * np.expm1(-t / decay)))
        level = 0.081 if drop else rng.uniform(0.008, 0.074)
        voice = level * np.sin(phase) * (-np.expm1(-3200 * t)) * np.exp(-t / decay)
        pan = rng.uniform(-0.87, 0.98)
        # A source at the right reaches the left ear a fraction of a ms later.
        for channel, position in enumerate((-pan, pan)):
            start = onset + round(14 * (1 - position))
            signal[start : start + len(t), channel] += math.sqrt(1 + position) * voice


def _packet(seed: int, index: int, wind: float, water: float) -> _Signal:
    """Return two hops. Only the first half may start a new droplet."""
    packet = np.zeros((2 * _HOP, 2))
    if wind:
        packet += wind * _wind(seed, index) * _WINDOW[:, None]
    if water:
        rng = _random(seed, 3, index)
        brook = rng.uniform(0.041, 0.059) * _bed(rng, _RUSH, 0.56)
        brook += rng.uniform(0.014, 0.026, 2) * _bed(rng, _SPRAY, 0.90)
        brook *= _WINDOW[:, None]
        # The bell-like decays fit entirely in the packet. Windowing them would
        # make the audibility of drops pulse at the hop rate.
        _bubbles(brook, rng)
        packet += water * brook
    return packet


def write_ambience(
    path: Path, *, start: int, count: int, seed: int, wind: float, water: float
) -> None:
    """Create fresh 48 kHz stereo PCM16 for [start, start + count) sample pairs.

    Both controls are linear input gains in [0, 1]. Each sample depends only on
    its two absolute packets. Seeking needs one predecessor, never a warm-up from
    zero. There is no file-level fade, peak normalization or changing limiter state.
    """
    if type(start) is not int or type(count) is not int or start < 0 or count < 1:
        raise ValueError("Expected a nonnegative integer start and positive integer count")
    if 36 + count * 4 > 0xFFFFFFFF:
        raise ValueError("Ambience exceeds the RIFF WAV size limit")
    if type(seed) is not int:
        raise ValueError("Expected an integer seed")
    if any(type(v) not in (int, float) or not 0 <= v <= 1 for v in (wind, water)):
        raise ValueError("Expected wind and water in [0, 1]")

    first, offset = divmod(start, _HOP)
    key = 2 * seed if seed >= 0 else -2 * seed - 1
    with path.open("xb") as stream, wave.open(stream, "wb") as dst:
        dst.setparams((2, 2, _RATE, count, "NONE", "not compressed"))
        tail = _packet(key, first - 1, wind, water)[_HOP:]
        for index in range(first, (start + count - 1) // _HOP + 1):
            packet = _packet(key, index, wind, water)
            # Sine windows one hop apart sum to unit power for independent beds.
            block = tail + packet[:_HOP]
            pcm = np.rint((0.9 * 32767) * np.tanh(block / 0.9)).astype("<i2")
            stop = min(_HOP, start + count - index * _HOP)
            dst.writeframesraw(pcm[offset:stop].tobytes())
            tail, offset = packet[_HOP:], 0
