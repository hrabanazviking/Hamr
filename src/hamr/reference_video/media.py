"""Local-only FFprobe and FFmpeg operations for a single reference clip."""

from __future__ import annotations

import json
import math
import re
import subprocess
from fractions import Fraction
from pathlib import Path
from typing import Any

from .timeline import Timeline

_FORMATS = {".mov": "mov", ".mp4": "mov", ".m4v": "mov", ".mkv": "matroska", ".webm": "matroska"}
_ENTRIES = (
    "stream=index,codec_type,codec_name,profile,width,height,pix_fmt,sample_aspect_ratio,"
    "time_base,r_frame_rate,avg_frame_rate,start_pts,start_time,duration,duration_ts,nb_frames,"
    "sample_rate,channels,channel_layout:stream_disposition=attached_pic:"
    "stream_side_data=rotation:format=format_name,start_time,duration"
)
_FFMPEG = ["ffmpeg", "-nostdin", "-hide_banner", "-nostats", "-xerror", "-n"]


def local_input(path: Path) -> list[str]:
    """Pin a local demuxer. Never interpret a playlist or pass through a URL."""
    fmt = _FORMATS.get(path.suffix.lower())
    if fmt is None or not path.is_file() or not path.stat().st_size:
        raise ValueError("Expected a nonempty local .mp4, .mov, .m4v, .mkv or .webm file")
    return ["-protocol_whitelist", "file", "-f", fmt, "-threads", "1", "-i", str(path.resolve())]


def _run(args: list[str], *, cwd: Path | None = None, log: bool = False) -> str:
    process = subprocess.run(
        args, cwd=cwd, capture_output=True, text=True, errors="replace", timeout=600, check=False
    )
    if process.returncode or (not log and process.stderr.strip()):
        raise ValueError(f"{args[0]} failed: {process.stderr.strip()[-800:]}")
    return process.stderr if log else process.stdout


def probe(source: list[str]) -> tuple[dict[str, Any], Timeline]:
    """Read raw stream properties and the selected video's decoded presentation clock."""
    cmd = ["ffprobe", "-v", "error", *source, "-of", "json"]
    data = json.loads(_run([*cmd, "-show_entries", _ENTRIES]))
    streams = data.get("streams", [])
    video = next(
        (s for s in streams if s["codec_type"] == "video" and not s["disposition"]["attached_pic"]),
        None,
    )
    if not video:
        raise ValueError("No video stream other than cover art")
    entries = "frame=best_effort_timestamp,duration,pkt_duration:frame_side_data="
    frames = json.loads(
        _run([*cmd, "-select_streams", str(video["index"]), "-show_entries", entries])
    ).get("frames", [])
    if not frames or any("best_effort_timestamp" not in frame for frame in frames):
        raise ValueError("Missing decoded video frames or presentation timestamps")
    stamps = [frame["best_effort_timestamp"] for frame in frames]
    last = frames[-1]
    duration = last.get("duration") or last.get("pkt_duration")
    if duration:
        end, basis = stamps[-1] + duration, "last_frame_duration"
    elif "duration_ts" in video and "start_pts" in video:
        end, basis = video["start_pts"] + video["duration_ts"], "stream_duration"
    else:
        raise ValueError("Unknown final frame duration and video stream end")
    timeline = Timeline([*stamps, end], Fraction(video["time_base"]), basis)
    return {
        "format": data["format"],
        "video": video,
        "origin_pts": stamps[0],
        "decoded_frames": len(stamps),
        "end_source": basis,
        "duration_s": timeline.seconds(-1),
        "audio_streams": [s for s in streams if s["codec_type"] == "audio"],
    }, timeline


def scene_scores(source: list[str], stream: int, timeline: Timeline) -> list[float]:
    """Use RGB changes to retain cuts where two colors have similar luminance."""
    graph = (
        "scale=160:90,format=rgb24,select='gte(scene,0)',"
        "metadata=print:key=lavfi.scene_score:file=-"
    )
    result = _run(
        [
            *_FFMPEG,
            "-v",
            "error",
            "-copyts",
            *source,
            "-map",
            f"0:{stream}",
            "-vf",
            graph,
            "-f",
            "null",
            "-",
        ]
    )
    pairs = re.findall(r"\bpts:\s*(-?\d+).*?\nlavfi\.scene_score=([\d.]+)", result)
    if [int(t) for t, _ in pairs] != timeline.pts[:-1]:
        raise ValueError("Scene score timestamps differ from decoded presentation times")
    return [float(value) for _, value in pairs]


def audio_levels(source: list[str], stream: int) -> dict[str, Any]:
    """Return input loudness and silence intervals relative to the first audio frame."""
    graph = "asetpts=PTS-STARTPTS,silencedetect=noise=-40dB:d=0.25,loudnorm=print_format=json"
    log = _run(
        [*_FFMPEG, "-v", "info", *source, "-map", f"0:{stream}", "-af", graph, "-f", "null", "-"],
        log=True,
    )
    # Container tags are also printed at info level and may include old mix reports.
    summary = re.search(
        r'^\[Parsed_loudnorm_\d+ @ [^\]]+\]\s*(\{\s*"input_i"[^}]*\})', log, re.MULTILINE
    )
    if not summary:
        raise ValueError("FFmpeg returned no loudness summary")
    levels = json.loads(summary[1])

    def finite(key: str) -> float | None:
        value = float(levels[key])
        return value if math.isfinite(value) else None

    prefix = r"^\[Parsed_silencedetect_\d+ @ [^\]]+\]\s+"
    starts = re.findall(prefix + r"silence_start: (\S+)", log, re.MULTILINE)
    ends = re.findall(prefix + r"silence_end: (\S+)", log, re.MULTILINE)
    return {
        "stream_index": stream,
        "integrated_lufs": finite("input_i"),
        "true_peak_dbtp": finite("input_tp"),
        "silence_db": -40,
        "minimum_silence_s": 0.25,
        "silence": [
            {"start_s": float(a), "end_s": float(b)} for a, b in zip(starts, ends, strict=True)
        ],
    }


def extract(source: list[str], stream: int, folder: Path, samples: dict[int, str]) -> None:
    """Decode exact frame indices. One source frame can serve several review roles."""
    (folder / "stills").mkdir()
    indices = sorted(samples)
    # Bound the filter expression even on a long, rapidly edited reference.
    for offset in range(0, len(indices), 240):
        batch = indices[offset : offset + 240]
        select = "+".join(f"eq(n,{index})" for index in batch)
        graph = (
            f"select='{select}',scale=w='min(iw,960)':h='min(ih,960)':"
            "force_original_aspect_ratio=decrease:reset_sar=1"
        )
        _run(
            [
                *_FFMPEG,
                "-v",
                "error",
                *source,
                "-map",
                f"0:{stream}",
                "-vf",
                graph,
                "-fps_mode",
                "passthrough",
                "-threads:v",
                "1",
                "sample-%04d.png",
            ],
            cwd=folder,
        )
        for n, index in enumerate(batch, 1):
            (folder / f"sample-{n:04d}.png").rename(folder / samples[index])
