"""Measure the two known demo silhouettes and strikes directly from a decoded movie."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import numpy as np
from numpy.typing import NDArray

from ..media import _check_clock


def _decode(path: Path) -> tuple[NDArray[np.uint8], NDArray[np.int16]]:
    source = ["-protocol_whitelist", "file", "-f", "mov", "-i", str(path.resolve(strict=True))]
    fields = (
        "stream=width,height,r_frame_rate,sample_rate,channels,start_pts,time_base,duration_ts:"
        "frame=media_type,pts,duration,pkt_duration,nb_samples"
    )
    probe = ["ffprobe", "-v", "error", *source, "-show_entries", fields, "-of", "json"]
    data = json.loads(subprocess.check_output(probe, timeout=30))
    video, audio = data["streams"]
    if (video["width"], video["height"], video["r_frame_rate"]) != (640, 360, "24/1") or (
        audio["sample_rate"],
        audio["channels"],
    ) != ("48000", 1):
        raise ValueError("Expected a 640x360, 24 fps demo with mono 48 kHz audio starting at zero")
    pictures = [f for f in data["frames"] if f["media_type"] == "video"]
    blocks = [f for f in data["frames"] if f["media_type"] == "audio"]
    _check_clock(video, pictures, len(pictures), 24, "video")
    _check_clock(audio, blocks, 2000 * len(pictures), 48000, "audio")
    cmd = ["ffmpeg", "-v", "error", "-xerror", "-nostdin", "-threads", "1", *source]
    raw = subprocess.check_output(
        [
            *cmd,
            "-map",
            "0:v:0",
            "-frames:v",
            "121",
            "-threads:v",
            "1",
            "-fps_mode",
            "passthrough",
            "-pix_fmt",
            "rgb24",
            "-f",
            "rawvideo",
            "-",
        ],
        timeout=60,
    )
    sound = subprocess.check_output(
        [*cmd, "-map", "0:a:0", "-t", "5.1", "-f", "s16le", "-"], timeout=60
    )
    return np.frombuffer(raw, np.uint8).reshape(-1, 360, 640, 3), np.frombuffer(sound, "<i2")


def _height(frame: NDArray[np.uint8], star: bool) -> int:
    # Follow the upper tenth of the material mask. Exclude pedestals and stars in the sky.
    region = frame[:300, 80:280] if star else frame[:300, 360:560]
    r, g, b = np.moveaxis(region.astype(np.int16), -1, 0)
    mask = (
        (r > 145) & (r - g > 35) & (g - b > 15) if star else (g > 90) & (g - r > 30) & (b - r > 20)
    )
    if mask.sum() < 500:
        raise ValueError("Missing demo silhouette")
    return round(float(np.quantile(np.nonzero(mask)[0], 0.10)))


def _visual(frames: NDArray[np.uint8], star: bool) -> list[tuple[int, str]]:
    positions = np.array([_height(frame, star) for frame in frames])
    lift = positions[0] - positions
    moving = lift > 1
    starts = np.flatnonzero(~moving[:-1] & moving[1:])
    stops = np.flatnonzero(moving[:-1] & ~moving[1:]) + 1
    result = []
    for start, stop in zip(starts, stops, strict=True):
        peak = lift[start:stop].max()
        if peak < 70:
            raise ValueError("Incomplete demo lift")
        if star:
            mid = start + np.flatnonzero(lift[start:stop] >= peak / 2 - 1)[0]
            result.extend([(int(mid), "star/rise"), (int(stop), "star/land")])
        else:
            result.extend([(int(start), "bell/ring"), (int(stop), "bell/rest")])
    return result


def measure(path: Path) -> dict[str, Any]:
    """Measure this fixture from pixels and audio alone. No manifest or cue log is read."""
    frames, pcm = _decode(path)
    if (len(frames), len(pcm)) != (120, 240000):
        raise ValueError("Expected the full five-second demo")
    visual = sorted(_visual(frames, True) + _visual(frames, False))
    # Start a new strike after 20 ms below the threshold. Ignore AAC pre-echo.
    hot = np.flatnonzero(np.abs(pcm.astype(np.int32)) >= 1600)
    pulses = hot[np.r_[True, np.diff(hot) > 960]].tolist() if len(hot) else []
    delays = [s - f * 2000 for s, (f, _) in zip(pulses, visual, strict=False)]
    # The demo voices have distinct dominant modes. A crossed sound binding
    # can otherwise keep the intended attack times while playing the wrong effect.
    modes = [int(np.argmax(np.abs(np.fft.rfft(pcm[s : s + 2400], n=48000)))) for s in pulses]
    expected = [740 if name in ("star/rise", "bell/ring") else 192 for _, name in visual]
    correct_voice = len(modes) == len(expected) and all(
        abs(mode - target) < 15 for mode, target in zip(modes, expected, strict=True)
    )
    return {
        "movie": str(path),
        "visual": visual,
        "first_nonzero_sample": int(np.flatnonzero(pcm)[0]) if pcm.any() else None,
        "strike_samples": pulses,
        "delay_samples": delays,
        "peak_hz": modes,
        "synchronized": correct_voice
        and len(pulses) == len(visual) == 8
        and all(abs(d) <= 96 for d in delays),
    }


def main() -> int:
    """Nonzero exit on a missing, extra or mistimed demo strike."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("movie", type=Path)
    args = parser.parse_args()
    result = measure(args.movie)
    print(json.dumps(result, indent=2))
    return 0 if result["synchronized"] else 1


if __name__ == "__main__":
    sys.exit(main())
