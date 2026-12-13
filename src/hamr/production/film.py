"""Render and check an articulated silent proof from a sealed Blender file."""

from __future__ import annotations

import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

import numpy as np
from PIL import Image

from hamr.movie.media import inspect_clip
from hamr.movie.project import sha256

from .inspect import sheet
from .pipeline import blender, sources
from .records import history, save, seal, state

Data = dict[str, Any]


def _ffmpeg(folder: Path, *args: str) -> bytes:
    result = subprocess.run(
        ["ffmpeg", "-v", "error", "-nostdin", "-xerror", "-n", "-threads", "1", *args],
        cwd=folder,
        capture_output=True,
        timeout=180,
    )
    if result.returncode:
        raise ValueError(result.stderr.decode(errors="replace")[-1200:])
    return result.stdout


def evaluate(frames: np.ndarray, errors: list[float], video: Data, limits: Data) -> Data:
    """Check decoded light changes and authored endpoint holds, as well as the stream clock."""
    if len(frames) != 60 or len(errors) != 60 or not np.isfinite(errors).all():
        raise ValueError("Expected 60 finite motion comparisons")

    def difference(a: np.ndarray, b: np.ndarray) -> float:
        return float(np.abs(a.astype(np.int16) - b).mean())

    steps = [difference(a, b) for a, b in zip(frames[:-1], frames[1:], strict=True)]
    travel = difference(frames[0], frames[-1])
    hold = max(*steps[:6], *steps[-6:])
    passed = (
        max(errors) <= limits["max_decode_mae"]
        and travel >= limits["min_motion_mae"]
        and max(steps) <= limits["max_jump_mae"]
        and hold <= limits["max_hold_mae"]
        and video["unique_frames"] >= limits["min_unique_frames"]
    )
    return {
        "video": video,
        "passed": bool(passed),
        "decode_mae": errors,
        "step_mae": steps,
        "endpoint_mae": travel,
        "max_hold_mae": hold,
    }


def prove(folder: Path, brief: Data, *, recheck: bool = False) -> Data:
    width = brief["render"]["movie"]
    video = inspect_clip(folder / "motion.mp4", frames=60, fps=24, width=width, height=width)
    raw = _ffmpeg(
        folder,
        "-i",
        "motion.mp4",
        "-map",
        "0:v:0",
        "-pix_fmt",
        "rgb24",
        "-fps_mode",
        "passthrough",
        "-threads:v",
        "1",
        "-f",
        "rawvideo",
        "-",
    )
    frames = np.frombuffer(raw, np.uint8).reshape(60, width, width, 3)
    errors = []
    keys = []
    for number, decoded in enumerate(frames, 1):
        with Image.open(folder / f"f{number:03}.png") as pic:
            errors.append(
                float(np.abs(np.asarray(pic.convert("RGB"), dtype=np.int16) - decoded).mean())
            )
        if number in (1, 18, 25, 30, 38, 60):
            output = folder / f"seen-{number:03}.png"
            if recheck:
                with Image.open(output) as saved:
                    if not np.array_equal(decoded, np.asarray(saved)):
                        raise ValueError("Saved motion frame differs from decode")
            else:
                with output.open("xb") as stream:
                    Image.fromarray(decoded).save(stream, format="PNG")
            keys.append((f"DECODED   /   F{number:02}", output))
    if not recheck:
        sheet(keys, folder / "decoded.png")
    return evaluate(frames, errors, video, brief["limits"])


def finish(root: Path) -> Data:
    result = state(root)
    if result["status"] != "awaiting_motion_proof":
        raise ValueError("A fitted unrendered version is required")
    brief, entries = history(root)
    revision = entries[-1]
    if revision["request"]["source"] != sources():
        raise ValueError("Producer source changed")
    scene = root / revision["id"] / "scene.blend"
    original = sha256(scene)
    dest = root / (revision["id"] + "-film")
    with TemporaryDirectory(dir=root, prefix=".film-") as temp:
        folder = Path(temp)
        blender("finish", scene, folder)
        if sha256(scene) != original or revision["request"]["source"] != sources():
            raise ValueError("The selected scene or renderer changed during filming")
        _ffmpeg(
            folder,
            "-framerate",
            "24",
            "-start_number",
            "1",
            "-i",
            "f%03d.png",
            "-an",
            "-pix_fmt",
            "yuv420p",
            "-c:v",
            "libx264",
            "-preset",
            "medium",
            "-crf",
            "13",
            "-threads:v",
            "2",
            "-movflags",
            "+faststart",
            "motion.mp4",
        )
        proof = prove(folder, brief)
        save(folder / "motion.json", proof)
        if dest.exists():
            raise ValueError("Existing motion proof")
        folder.rename(dest)
    seal(dest, revision["pin"])
    return state(root)
