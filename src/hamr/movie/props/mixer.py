"""Mix object cues against the absolute Hamr sample clock."""

from __future__ import annotations

import wave
from pathlib import Path
from typing import Any

import numpy as np
from numpy.typing import NDArray

from ..audio import wav_layout


def _voice(sound: str, rate: int) -> NDArray[np.int16]:
    if sound not in ("bell", "tap"):
        path = Path(sound)
        if not path.is_absolute() or path.suffix.lower() != ".wav" or not path.is_file():
            raise ValueError("Expected bell, tap or an absolute local WAV path")
        info = wav_layout(path)
        if info.channels != 1 or info.rate != rate:
            raise ValueError(f"Expected mono PCM16 at {rate} Hz for {path}")
        return np.memmap(path, mode="r", dtype="<i2", offset=info.offset, shape=(info.samples,))

    # A pair of beating modes and inharmonic overtones ring after the bell strike.
    # A wood tap instead has a short, bright transient over a damped low resonance.
    if sound == "bell":
        length, attack = 1.35, 900
        modes = [(740, 1, 4), (744, 0.29, 5), (1503, 0.39, 9), (2381, 0.21, 17)]
    else:
        length, attack = 0.19, 4500
        modes = [(192, 1, 36), (419, 0.62, 60), (897, 0.48, 107), (2310, 0.34, 340)]
    t = (np.arange(round(length * rate)) + 1) / rate
    voice = np.zeros_like(t)
    for frequency, amplitude, decay in modes:
        voice += amplitude * np.exp(-decay * t) * np.sin((2 * np.pi * frequency) * t)
    voice *= (1 - np.exp(-attack * t)) * np.clip((length - t) / 0.012, 0, 1)
    # Set the full instrument's peak to -6 dBFS before taking any timeline slices.
    pcm: NDArray[np.int16] = np.rint(voice * (16384 / np.max(np.abs(voice)))).astype("<i2")
    return pcm


def mix(
    events: list[dict[str, Any]], destination: Path, *, start: int, end: int, rate: int
) -> None:
    """Write fresh mono PCM16 for [start, end), saturating only after summing all cues.

    Supply the full event list, including earlier strikes whose tails can reach the
    requested interval. The caller resolves and authorizes local asset paths.
    """
    if type(rate) is not int or not 8000 <= rate <= 96000:
        raise ValueError("Expected an integer sample rate from 8000 to 96000")
    if type(start) is not int or type(end) is not int or not 0 <= start < end:
        raise ValueError("Invalid sample interval")
    if 36 + 2 * (end - start) > 0xFFFFFFFF:
        raise ValueError("Mix exceeds the RIFF WAV size limit")

    voices: dict[str, NDArray[np.int16]] = {}
    output = np.zeros(end - start, dtype=np.float64)
    for event in events:
        onset, gain, sound = event.get("sample"), event.get("gain_db"), event.get("sound")
        if type(onset) is not int or onset < 0:
            raise ValueError("Expected a nonnegative integer cue sample")
        if not isinstance(gain, int | float) or isinstance(gain, bool) or not -60 <= gain <= 0:
            raise ValueError("Expected gain_db from -60 to 0")
        if not isinstance(sound, str):
            raise ValueError("Expected a sound name or path")
        if sound not in voices:
            voices[sound] = _voice(sound, rate)
        voice = voices[sound]
        lo, hi = max(start, onset), min(end, onset + len(voice))
        if lo < hi:
            output[lo - start : hi - start] += voice[lo - onset : hi - onset] * (10 ** (gain / 20))

    pcm = np.clip(np.rint(output), -32768, 32767).astype("<i2")
    with destination.open("xb") as stream, wave.open(stream, "wb") as dst:
        dst.setparams((1, 2, rate, len(pcm), "NONE", "not compressed"))
        dst.writeframes(pcm.tobytes())
