"""Isolated local render invocations and per-engine checks."""

from __future__ import annotations

import json
import math
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic
from typing import Any, Literal

from hamr.movie.project import read_json, sha256

from .quality import inspect_frames

BASE = Path(__file__).resolve().parent
Engine = Literal["metal", "cycles"]
ENGINES: tuple[Engine, ...] = ("metal", "cycles")
Data = dict[str, Any]
DIFFERENCES = {
    "metal": "Ray intersections, height strips, conifer and reed cutouts, "
    "procedural eroded slabs, single reflected ray, analytic aerial perspective, "
    "MPS Gaussian bright pass.",
    "cycles": "Cycles CPU meshes, shader nodes, directional light with reduced specular "
    "energy, denoised multibounce reflection, camera-distance haze, compositor bloom.",
}


def save(path: Path, data: Data) -> None:
    with path.open("x", encoding="utf8") as f:
        json.dump(data, f, ensure_ascii=False, allow_nan=False, indent=2, sort_keys=True)
        f.write("\n")


def native(params: Path | None = None, out: Path | None = None) -> Data:
    """No Blender import, no native fallback, no external shader files from a scene."""
    with TemporaryDirectory(prefix="astrally-direct-") as temp:
        tool = Path(temp) / "shore"
        build = [
            "clang++",
            "-std=c++20",
            "-O2",
            "-fobjc-arc",
            "-framework",
            "Foundation",
            "-framework",
            "Metal",
            "-framework",
            "MetalPerformanceShaders",
            str(BASE / "host.mm"),
            "-o",
            str(tool),
        ]
        run = (
            [str(tool), "--probe"]
            if params is None
            else [
                str(tool),
                "--shader",
                str(BASE / "shore.metal"),
                "--params",
                str(params),
                "--out",
                str(out),
            ]
        )
        for command in [build, run]:
            proc = subprocess.run(
                command, timeout=1200, capture_output=True, text=True, check=False
            )
            if proc.returncode:
                raise RuntimeError(proc.stderr[-2000:] or "direct host failed")
        result: Data = json.loads(proc.stdout)
    if (
        result.get("command_status") != "completed"
        or result.get("mps") is not True
        or not result.get("device")
        or not 0 < result["mps_neighbor"] < result["mps_center"] < 1
    ):
        raise ValueError("missing Metal / MPS command evidence")
    return result


def _cycles(params: Path, out: Path) -> None:
    from hamr.blender_bridge.runner import run_blender_script

    proc = run_blender_script(
        BASE / "cycles.py",
        script_args=[str(params), str(out)],
        blender_args=["--factory-startup", "--disable-autoexec", "-t", "4"],
        timeout=3600,
    )
    if not proc.success:
        raise RuntimeError((proc.stdout + "\n" + proc.stderr)[-2000:])


def paths(out: Path, engine: Engine, job: Data) -> list[Path]:
    ext = "ppm" if engine == "metal" else "png"
    return [
        out / engine / f"frame-{n:06d}.{ext}"
        for n in range(job["start"], job["start"] + job["count"])
    ]


def _camera(proof: Data, job: Data) -> None:
    if proof["device"] != "Cycles CPU":
        raise ValueError("unexpected Cycles device")
    for n, (frame, v) in enumerate(
        zip(proof["frames"], job["uniforms"], strict=True), job["start"]
    ):
        direction = [b - a for a, b in zip(v[:3], v[4:7], strict=True)]
        expected = [*v[:3], *[x / math.hypot(*direction) for x in direction], v[3], v[7]]
        actual = [*frame["eye"], *frame["forward"], frame["hfov"], frame["time"]]
        if frame["frame"] != n or any(
            not math.isclose(a, b, abs_tol=2e-5) for a, b in zip(actual, expected, strict=True)
        ):
            raise ValueError(f"camera, FOV or time drift at frame {n}")


def render(root: Path, engine: Engine, job: Data) -> Data:
    params = root / "packet.json"
    out = root / engine
    if read_json(params) != job or out.exists():
        raise ValueError("altered packet or existing render")
    then = monotonic()
    if engine == "metal":
        proof = native(params, out)
        if proof["frames"] != job["count"] or not math.isclose(
            proof["sigma"], job["sigma"], abs_tol=1e-5
        ):
            raise ValueError("Metal frame count or bloom mismatch")
        save(out / "proof.json", proof)
    else:
        _cycles(params, out)
        proof = read_json(out / "proof.json")
        _camera(proof, job)
    elapsed = monotonic() - then
    frames = paths(root, engine, job)
    if sorted(out.glob("frame-*")) != frames or read_json(params) != job:
        raise ValueError("unexpected frame range or camera packet changed during render")
    metrics = inspect_frames(frames, job["width"], job["height"])
    files = [*frames, out / "proof.json"]
    if engine == "cycles":
        files.append(out / "scene.blend")
    return {
        "engine": engine,
        "device": proof["device"],
        "wall_seconds": elapsed,
        "metrics": metrics,
        "packet_sha256": sha256(params),
        "files": {p.name: sha256(p) for p in files},
    }
