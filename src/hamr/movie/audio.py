"""Local PCM contracts. All sample positions count simultaneous channel frames."""

from __future__ import annotations

import struct
import wave
from pathlib import Path
from typing import NamedTuple

import numpy as np


class Layout(NamedTuple):
    channels: int
    rate: int
    samples: int
    offset: int


def wav_layout(path: Path) -> Layout:
    """Read only RIFF headers. wave alone rounds bit widths up and partial frames down."""
    with path.open("rb") as src:
        size = src.seek(0, 2)
        src.seek(0)
        header = src.read(12)
        if (header[:4], int.from_bytes(header[4:8], "little"), header[8:]) != (
            b"RIFF",
            size - 8,
            b"WAVE",
        ):
            raise ValueError(f"invalid or truncated RIFF WAV: {path}")
        channels = offset = 0
        while src.tell() < size:
            chunk = src.read(8)
            if len(chunk) != 8:
                raise ValueError(f"truncated WAV chunk: {path}")
            kind, count = struct.unpack("<4sI", chunk)
            after = src.tell() + count + count % 2
            if after > size:
                raise ValueError(f"truncated WAV chunk: {path}")
            if kind == b"fmt ":
                if channels or count not in (16, 18):
                    raise ValueError(f"invalid WAV format chunk: {path}")
                tag, channels, rate, speed, stride, bits = struct.unpack("<HHIIHH", src.read(16))
                if count == 18 and src.read(2) != b"\x00\x00":
                    raise ValueError(f"unsupported WAV format extension: {path}")
                if tag != 1 or channels not in (1, 2) or bits != 16:
                    raise ValueError(f"expected mono or stereo 16-bit PCM WAV: {path}")
                if not rate or stride != 2 * channels or speed != rate * stride:
                    raise ValueError(f"invalid WAV sample layout: {path}")
            elif kind == b"data":
                if not channels or offset or not count or count % (channels * 2):
                    raise ValueError(f"expected one complete nonempty PCM chunk: {path}")
                samples, offset = count // (channels * 2), src.tell()
            src.seek(after)
        if not offset:
            raise ValueError(f"missing WAV data: {path}")
    return Layout(channels, rate, samples, offset)


def validate_wav(path: Path, *, rate: int, samples: int) -> None:
    """Require the exact clock and duration. Never pad or round the master or stems."""
    info = wav_layout(path)
    if type(rate) is not int or type(samples) is not int or (rate, samples) != info[1:3]:
        raise ValueError(
            f"{path}: expected {samples} samples at {rate} Hz, "
            f"got {info.samples} samples at {info.rate} Hz"
        )


def slice_wav(source: Path, destination: Path, *, start: int, end: int) -> None:
    """Copy original PCM bytes in [start, end) to a fresh WAV with a plain header."""
    info = wav_layout(source)
    if type(start) is not int or type(end) is not int or not 0 <= start < end <= info.samples:
        raise ValueError(f"invalid sample interval [{start}, {end}) for {info.samples} samples")
    with source.open("rb") as src, destination.open("xb") as out, wave.open(out, "wb") as dst:
        src.seek(info.offset + start * info.channels * 2)
        dst.setparams((info.channels, 2, info.rate, end - start, "NONE", "not compressed"))
        remaining = (end - start) * info.channels * 2
        while remaining:
            block = src.read(min(remaining, 65536))
            if not block:
                raise ValueError(f"PCM truncated while slicing {source}")
            dst.writeframesraw(block)
            remaining -= len(block)


def demo_score(directory: Path) -> None:
    """Generate a two-second, 120 BPM original cue and the two stems that sum to it."""
    rate = 48000
    t = np.arange(rate // 2) / rate
    angle = 2 * np.pi * t
    envelope = (1 - np.exp(-500 * t)) * np.minimum(1, 25 * (0.5 - t))
    melody = []
    pulse = []
    for note, bass in [(369.99, 146.83), (440, 123.47), (659.26, 98), (587.33, 146.83)]:
        # A struck bell with slightly inharmonic partials, over a plucked open fifth.
        phase = angle * note + 0.15 * np.sin(angle * 5)
        bell = np.sin(phase) + 0.32 * np.sin(phase * 2.007) + 0.19 * np.sin(phase * 3.16)
        melody.append(8100 * envelope * np.exp(-4 * t) * bell)
        chord = np.sin(angle * bass) + 0.45 * np.sin(angle * bass * 1.5)
        kick = np.sin(angle * 52 + 20 * (1 - np.exp(-60 * t)))
        pulse.append(envelope * (6100 * np.exp(-3 * t) * chord + 7000 * np.exp(-22 * t) * kick))

    lead = np.rint(np.concatenate(melody)).astype("<i2")
    beat = np.rint(np.concatenate(pulse)).astype("<i2")
    tracks = {"melody": lead, "pulse": beat, "master": lead + beat}
    if any((directory / f"{name}.wav").exists() for name in tracks):
        raise ValueError("demo WAV files already exist")
    for name, pcm in tracks.items():
        with (directory / f"{name}.wav").open("xb") as out, wave.open(out, "wb") as dst:
            dst.setparams((1, 2, rate, len(pcm), "NONE", "not compressed"))
            dst.writeframes(pcm.tobytes())


def _lag(reference: np.ndarray, observed: np.ndarray, rate: int) -> tuple[int, float]:
    """Normalized correlation at all integer delays within ±100 ms, with equal overlap."""
    # Search slightly past the limit so a late signal cannot clamp to a valid boundary.
    margin = rate * 11 // 100
    # Use the louder reference channel to avoid cancellation on out-of-phase stereo.
    channel = int(np.argmax(reference.var(axis=0)))
    x = reference[margin:-margin, channel]
    x = x - x.mean()
    y = observed[:, channel]
    if x.std() < 32 or y.std() < 32:
        raise ValueError("silent audio window")
    length = len(x)
    size = 1 << (length + len(y) - 1).bit_length()
    spectrum = np.fft.rfft(y, size) * np.fft.rfft(x[::-1], size)
    dots = np.fft.irfft(spectrum, size)[length - 1 : len(y)]

    def sums(a: np.ndarray) -> np.ndarray:
        cumulative: np.ndarray = np.cumsum(np.r_[0.0, a])
        result: np.ndarray = cumulative[length:] - cumulative[:-length]
        return result

    energy = sums(y * y) - sums(y) ** 2 / length
    scores = dots / np.sqrt(np.sum(x * x) * np.maximum(energy, 1))
    peak = int(scores.argmax())
    score = min(1.0, float(scores[peak]))
    if score < 0.8:
        raise ValueError("poor audio correlation")
    if abs(peak - margin) * 10 > rate:
        raise ValueError("lag exceeds 100 ms")
    rivals = scores[np.abs(np.arange(len(scores)) - peak) > rate * 0.002]
    if rivals.max() >= score - 0.01:
        raise ValueError("ambiguous audio lag")
    return peak - margin, score


def alignment(reference: Path, observed: Path) -> dict:
    """Estimate waveform lag per ~500 ms window. Positive means observed audio is late.

    Requires matching clocks, channel counts and durations of at least 250 ms.
    Diagnostic only. This cannot establish visual lip sync or correct a drift.
    """
    info = wav_layout(reference)
    other = wav_layout(observed)
    if info[:3] != other[:3] or not 1000 <= info.rate <= 192000 or 4 * info.samples < info.rate:
        raise ValueError("need matching WAV formats and durations of at least 250 ms")

    def pcm(path: Path, offset: int) -> np.ndarray:
        return np.memmap(
            path, dtype="<i2", mode="r", offset=offset, shape=(info.samples, info.channels)
        )

    x, y = pcm(reference, info.offset), pcm(observed, other.offset)
    count = (2 * info.samples + info.rate // 2) // info.rate
    windows = []
    for index in range(count):
        start = index * info.samples // count
        end = (index + 1) * info.samples // count
        try:
            lag, score = _lag(x[start:end].astype(float), y[start:end].astype(float), info.rate)
        except ValueError as exc:
            raise ValueError(f"samples [{start}, {end}): {exc}") from exc
        windows.append(dict(start=start, end=end, lag_samples=lag, correlation=score))
    return {
        "rate": info.rate,
        "samples": info.samples,
        "max_abs_lag_samples": max(abs(w["lag_samples"]) for w in windows),
        "windows": windows,
    }
