"""Read-only technical triage. Holds, darkness and quiet may all be intentional."""

from __future__ import annotations

import json
import math
import re
import subprocess
from bisect import bisect_left
from collections.abc import Iterator
from fractions import Fraction
from itertools import pairwise
from pathlib import Path
from statistics import mode
from typing import Any

from hamr.reference_video.media import local_input, probe
from hamr.reference_video.timeline import Timeline

from .media import _FFMPEG, _run
from .project import sha256


def _intervals(text: str, name: str, end: Fraction) -> Iterator[tuple[Fraction, Fraction]]:
    # Read only generated filter metadata from stdout. Never parse input tags from logs.
    key = re.escape("lavfi." + name)
    starts = re.findall(rf"^{key}_start=(\S+)$", text, re.MULTILINE)
    ends = re.findall(rf"^{key}_end=(\S+)$", text, re.MULTILINE)
    if len(starts) == len(ends) + 1:
        ends.append(str(end))  # No following frame on which to mark the end.
    for a, b in zip(starts, ends, strict=True):
        yield Fraction(a), Fraction(b)


def _flag(kind: str, start: int, end: int) -> dict[str, Any]:
    return {"kind": kind, "start_frame": start, "end_frame_exclusive": end}


def _picture(source: list[str], stream: int, timeline: Timeline) -> list[dict[str, Any]]:
    # Label pictures by index for detection only. This avoids rounding FFmpeg's
    # decimal timestamps. Use the original stream ticks to measure every hold.
    graph = (
        "metadata=mode=delete,settb=1/1,setpts=N,blackdetect=d=0,"
        "freezedetect=n=-50dB:d=1,metadata=mode=print:file=-"
    )
    cmd = [*_FFMPEG, *source, "-map", f"0:{stream}", "-vf", graph]
    text = _run([*cmd, "-fps_mode", "passthrough", "-f", "null", "-"])
    flags = []
    pts = timeline.pts
    for name, kind in [("black", "black"), ("freezedetect.freeze", "freeze")]:
        for a, b in _intervals(text, name, Fraction(len(pts) - 1)):
            start, end = int(a), int(b)
            if not 0 <= start < end < len(pts):
                raise ValueError("Invalid video detector interval")
            if kind == "freeze" and end - start < 2:
                continue
            if (pts[end] - pts[start]) * timeline.tick >= Fraction(3, 20):
                flags.append(_flag(kind, start, end))
    return flags


def _nearest(timeline: Timeline, seconds: Fraction) -> int:
    """Snap an absolute audio event to the nearest displayed-frame boundary."""
    target = seconds / timeline.tick
    pts = timeline.pts
    index = bisect_left(pts, target)
    if index and (index == len(pts) or target - pts[index - 1] < pts[index] - target):
        index -= 1
    return index


def _sound(
    source: list[str], track: dict[str, Any], timeline: Timeline, flags: list[dict[str, Any]]
) -> dict[str, Any]:
    index = str(track["index"])
    cmd = ["ffprobe", "-v", "error", *source, "-select_streams", index, "-of", "json"]
    data = json.loads(_run([*cmd, "-show_entries", "frame=pts,nb_samples:frame_side_data="]))
    frames = data.get("frames", [])
    if not frames or any("pts" not in f or f.get("nb_samples", 0) <= 0 for f in frames):
        raise ValueError("Missing decoded audio samples or timestamps")
    rate, tick = int(track["sample_rate"]), Fraction(track["time_base"])
    samples = sum(f["nb_samples"] for f in frames)
    start = frames[0]["pts"] * tick
    end = frames[-1]["pts"] * tick + Fraction(frames[-1]["nb_samples"], rate)
    gaps = sum((b["pts"] - a["pts"]) * tick * rate != a["nb_samples"] for a, b in pairwise(frames))
    # Clear untrusted frame tags before emitting detector values. A dedicated stats
    # output keeps loudness JSON separate from arbitrary container/track comments.
    graph = "asetpts=PTS-STARTPTS,ametadata=mode=delete,silencedetect=n=-50dB:d=0.25"
    graph += ",ametadata=mode=print:file=-"
    help_text = _run(["ffmpeg", "-hide_banner", "-v", "error", "-h", "filter=loudnorm"])
    loudness = "stats_file" in help_text
    if loudness:
        graph += ",loudnorm=I=-16:TP=-1:LRA=11:print_format=json:stats_file=-"
    cmd = [*_FFMPEG, *source, "-map", f"0:{index}", "-af", graph]
    text = _run([*cmd, "-f", "null", "-"])
    for a, b in _intervals(text, "silence", end - start):
        first, last = _nearest(timeline, start + a), _nearest(timeline, start + b)
        if first < last:
            flags.append(_flag("silence", first, last))

    levels: dict[str, Any] = {}
    if loudness:
        summary = re.search(r'\{\s*"input_i"[^}]+\}', text)
        if not summary:
            raise ValueError("Missing loudness report")
        levels = json.loads(summary[0])

    def finite(key: str) -> float | None:
        value = float(levels.get(key, "-inf"))
        return value if math.isfinite(value) else None

    return {
        "stream_index": int(index),
        "sample_rate": rate,
        "channels": track["channels"],
        "decoded_samples": samples,
        "timestamp_discontinuities": gaps,
        "start_offset_s": float(start - timeline.pts[0] * timeline.tick),
        "end_offset_s": float(end - timeline.pts[-1] * timeline.tick),
        "loudness_measured": loudness,
        "integrated_lufs": finite("input_i"),
        "true_peak_dbtp": finite("input_tp"),
    }


def diagnose(path: Path, *, require_audio: bool = True) -> dict[str, Any]:
    """Measure the first picture and sound tracks. No review decision is inferred."""
    if path.suffix.lower() not in (".mov", ".mp4"):
        raise ValueError("Expected a local MOV or MP4")
    try:
        source = local_input(path)
        digest = sha256(path)
        measured, timeline = probe(source)
        tracks = measured["audio_streams"]
        if require_audio and not tracks:
            raise ValueError("Missing required audio stream")
        video = measured["video"]
        flags = _picture(source, video["index"], timeline)
        audio = _sound(source, tracks[0], timeline, flags) if tracks else None
        if sha256(path) != digest:
            raise ValueError("Movie changed during diagnostics")
    except (OSError, subprocess.TimeoutExpired, KeyError, ZeroDivisionError) as exc:
        raise ValueError(f"Cannot measure {path}: {exc}") from exc

    deltas = [b - a for a, b in pairwise(timeline.pts)]
    typical = mode(deltas)
    cfr = all(n == typical for n in deltas)
    for i, delta in enumerate(deltas):
        if delta != typical:
            flags.append({**_flag("cadence", i, i + 1), "ticks": delta})
    return {
        "schema": "hamr.movie.diagnostics.v1",
        "sha256": digest,
        "decoded_frames": len(deltas),
        "width": video["width"],
        "height": video["height"],
        "time_base": str(timeline.tick),
        "start_pts": timeline.pts[0],
        "end_pts": timeline.pts[-1],
        "end_source": timeline.end_source,
        "duration_s": timeline.seconds(-1),
        "modal_frame_ticks": typical,
        "fps": str(1 / (timeline.tick * typical)) if cfr else None,
        "cadence": "cfr" if cfr else "vfr",
        "audio_streams": len(tracks),
        "audio": audio,
        "thresholds": {
            "minimum_picture_s": 0.15,
            "freeze_db": -50,
            "silence_db": -50,
            "minimum_silence_s": 0.25,
        },
        "flags": sorted(flags, key=lambda f: (f["start_frame"], f["kind"])),
    }
