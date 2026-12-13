"""Local comparison of two explicit consumers of an evaluated, orthographic character."""

import subprocess
import tempfile
import time
from pathlib import Path
from typing import Annotated, Literal

import numpy as np
from PIL import Image
from pydantic import Field, model_validator

from hamr.blender_bridge.runner import resolve_blender
from hamr.movie.project import Record, Sha, read_json, sha256

from .backends import BASE, save

Size = Annotated[int, Field(ge=64, le=2048, multiple_of=2)]
Label = Annotated[str, Field(min_length=1, max_length=100)]


class Shot(Record):
    frame: int = Field(ge=1, le=100000)
    width: Size
    height: Size
    center: list[Annotated[float, Field(ge=-10, le=10)]] = Field(min_length=3, max_length=3)
    span: float = Field(ge=0.02, le=6)
    angle: float = Field(ge=-180, le=180)
    head: float = Field(ge=-35, le=35)
    blink: float = Field(ge=0, le=1)
    ids: bool = False


class Brief(Record):
    version: Literal["astrally.character/1"]
    source_sha256: Sha
    rig: Label
    bone: Label
    face: Label
    keys: list[Label] = Field(min_length=2, max_length=2)
    fps: int = Field(ge=1, le=60)
    shots: list[Shot] = Field(min_length=1, max_length=48)

    @model_validator(mode="after")
    def limited(self):
        if sum(x.width * x.height for x in self.shots) > 24000000 or self.keys[0] == self.keys[1]:
            raise ValueError("frame budget or blink key pair")
        return self


def check(ok, msg):
    if not ok:
        raise ValueError(msg)


def registered(base):
    job = read_json(base / "job.json")
    config = Brief.model_validate(job["brief"])
    check(sha256(Path(job["scene"])) == config.source_sha256, "source mismatch")
    lock = read_json(base / "lock.json")
    for f in ["job.json", "geometry.json"]:
        check(sha256(base / f) == lock[f], "altered " + f)
    rows = read_json(base / "geometry.json")["frames"]
    check([r["shot"] for r in rows] == [s.model_dump() for s in config.shots], "pose mismatch")
    for i, r in enumerate(rows):
        check(sha256(base / f"{i:03}.bin") == r["digest"], f"stale geometry at {i}")
    return rows


def call(command, log):
    with log.open("x") as f:
        p = subprocess.run(command, stdout=f, stderr=subprocess.STDOUT, timeout=1200)
    if p.returncode:
        raise RuntimeError(log.read_text()[-1450:])


def images(base, engine, rows, generate=False):
    dest = base / engine
    proof = read_json(dest / "proof.json")
    check(
        proof["engine"] == engine and len(proof["frames"]) == len(rows) and proof["device"],
        "backend evidence",
    )
    if engine == "cycles":
        log = (dest / "blender.log").read_text()
        check(
            proof["backend"] == "METAL"
            and log.count("Path tracing on:")
            == sum("[METAL_" in line for line in log.splitlines() if "Path tracing on:" in line)
            and log.count("Path tracing on:") >= len(rows),
            "missing Cycles Metal trace",
        )
    receipts = {}
    for i, (rec, row) in enumerate(zip(proof["frames"], rows, strict=True)):
        check(
            rec["index"] == i and rec["seconds"] > 0 and rec["status"] == "completed",
            "unrendered frame",
        )
        if engine == "metal":
            check(
                rec["triangles"] == row["triangles"] and rec["gpu_ms"] > 0, "GPU receipt mismatch"
            )
        else:
            check(
                rec["frame"] == row["shot"]["frame"] and rec["projection_max"] < 2e-5,
                "camera/frame mismatch",
            )
        shot = row["shot"]
        w, h = shot["width"], shot["height"]
        for suffix in ["", "-id"] if shot["ids"] else [""]:
            stem = f"{i:03}" + suffix
            p = dest / (stem + ".png")
            if generate and engine == "metal":
                raw = dest / (stem + ".rgba")
                check(raw.stat().st_size == w * h * 4, "bad Metal readback")
                Image.frombytes("RGBA", (w, h), raw.read_bytes()).convert("RGB").save(p)
            with Image.open(p) as im:
                check(
                    im.size == (w, h)
                    and im.convert("L").getextrema()[1] - im.convert("L").getextrema()[0] > 20,
                    "empty or wrong frame",
                )
            receipts[p.name] = sha256(p)
    receipt = dict(
        images=receipts, lock=sha256(base / "lock.json"), proof=sha256(dest / "proof.json")
    )
    if generate:
        save(dest / "receipt.json", receipt)
    else:
        check(
            receipt == read_json(dest / "receipt.json"),
            "stale " + engine + " frame, packet or device proof",
        )
    return proof


def draw(base: Path, target: Path, shader: Path, start: float) -> float:
    """Compile the bundled host and dispatch one bounded raster job."""
    with tempfile.TemporaryDirectory(prefix="astrally-compare-") as temp:
        exe = Path(temp) / "draw"
        call(
            [
                "clang++",
                "-std=c++20",
                "-fobjc-arc",
                "-O2",
                "-framework",
                "Foundation",
                "-framework",
                "Metal",
                str(BASE / "character.mm"),
                "-o",
                str(exe),
            ],
            target / "compile.log",
        )
        prep = time.monotonic() - start
        call([str(exe), str(shader), str(base)], target / "host.log")
    return prep


def run(a):
    base = a.run.resolve()
    step = a.stage
    start = time.monotonic()
    if step == "export":
        check(a.scene and a.recipe, "provide --scene and --recipe")
        scene = a.scene.resolve(strict=True)
        spec = Brief.model_validate(read_json(a.recipe))
        check(scene.suffix == ".blend" and sha256(scene) == spec.source_sha256, "input mismatch")
        base.mkdir(parents=True, exist_ok=False)
        save(base / "job.json", dict(scene=str(scene), brief=spec.model_dump()))
        target = base
    else:
        rows = registered(base)
        if step == "verify":
            result = {}
            for engine in ["metal", "cycles"]:
                proof = images(base, engine, rows)
                result[engine] = {
                    "device": proof["device"],
                    "median_s": float(np.median([r["seconds"] for r in proof["frames"]])),
                }
            return dict(frames=len(rows), verified=result, release=False)
        target = base / step
        target.mkdir()
    prep = time.monotonic() - start
    if step == "metal":
        prep = draw(base, target, BASE / "character.metal", start)
    else:
        call(
            [
                resolve_blender(),
                "-b",
                "--factory-startup",
                "--disable-autoexec",
                "-t",
                "2",
                *(["--debug-cycles"] if step == "cycles" else []),
                "--python-exit-code",
                "1",
                "-P",
                str(BASE / ("character_" + step + ".py")),
                "--",
                str(base),
            ],
            target / "blender.log",
        )
    rendered = time.monotonic() - start
    if step == "export":
        save(base / "lock.json", {key: sha256(base / key) for key in ["job.json", "geometry.json"]})
        rows = registered(base)
    else:
        check(registered(base) == rows, "packet changed during render")
        images(base, step, rows, True)
    report = dict(
        operation=step,
        frames=len(rows),
        preflight_including_compile_s=prep,
        engine_process_s=rendered - prep,
        wall_s=time.monotonic() - start,
    )
    save(target / "timing.json", report)
    return report
