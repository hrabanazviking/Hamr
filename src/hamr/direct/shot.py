"""Opt-in authored shots. The input is data, never a compiler or script command."""

from __future__ import annotations

import math
import struct
import time
from argparse import Namespace
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Annotated, Literal

import numpy as np
from pydantic import Field, model_validator

from hamr.blender_bridge.runner import resolve_blender
from hamr.movie import media
from hamr.movie.project import Record, Sha, Text, fingerprint, read_json, sha256

from . import character, quality, workflow
from .backends import BASE, Data, save
from .character import Size, check

Coord = Annotated[float, Field(ge=-100000, le=100000, allow_inf_nan=False)]
Vec = Annotated[list[Coord], Field(min_length=3, max_length=3)]
Angle = Annotated[float, Field(ge=-180, le=180, allow_inf_nan=False)]
HEADER = struct.Struct("<8sII")


class Asset(Record):
    file: Text
    sha256: Sha

    @model_validator(mode="after")
    def local(self):
        p = Path(self.file)
        check(
            not p.is_absolute() and ".." not in p.parts,
            "expected a path inside the recipe directory",
        )
        return self

    def resolve(self, root: Path) -> Path:
        path = root / self.file
        check(
            not path.is_symlink() and path.resolve().is_relative_to(root.resolve()),
            "asset escapes recipe directory",
        )
        check(
            path.is_file() and sha256(path) == self.sha256, f"stale or missing input: {self.file}"
        )
        return path


class Ink(Record):
    kind: Literal["astrmesh/1"]
    poses: list[Asset] = Field(min_length=1, max_length=48)
    center: Vec
    height_units: float = Field(ge=0.001, le=100000)
    depth_units: float = Field(ge=0.001, le=100000)


class Blend(Record):
    kind: Literal["blend"]
    scene: Asset
    first_frame: int = Field(default=1, ge=1, le=100000)
    samples: int = Field(default=8, ge=1, le=64)
    denoise: bool = False


class Recipe(Record):
    version: Literal["astrally.render/1"]
    backend: Literal["metal", "blender"] = "blender"
    reference: Asset
    direction: Text
    origin: Text
    source: Annotated[Ink | Blend, Field(discriminator="kind")]
    width: Size
    height: Size
    fps: int = Field(ge=1, le=60)
    pivot: Vec
    yaw: list[Angle] = Field(min_length=1, max_length=48)

    @model_validator(mode="after")
    def limits(self):
        n = len(self.yaw)
        check(n * self.width * self.height <= 48_000_000, "48 megapixel shot limit")
        if isinstance(self.source, Ink):
            check(self.backend == "metal", "astrmesh/1 requires explicit metal backend")
            check(len(self.source.poses) in (1, n), "expected one mesh or one per frame")
            check(
                all(a.file.endswith(".astrmesh") for a in self.source.poses), "expected .astrmesh"
            )
        else:
            check(
                self.backend == "blender",
                "metal cannot consume a .blend, use an authored .astrmesh",
            )
            check(self.source.scene.file.endswith(".blend"), "expected .blend")
        return self

    def inputs(self, root: Path) -> list[Path]:
        self.reference.resolve(root)
        if isinstance(self.source, Blend):
            return [self.source.scene.resolve(root)]
        return [p.resolve(root) for p in self.source.poses]


def mesh(path: Path) -> tuple[int, int, bytes]:
    """Check payload layout, finite bounds, role indices and opacity before GPU access."""
    with path.open("rb") as f:
        header = f.read(HEADER.size)
        check(len(header) == HEADER.size, "short mesh")
        magic, n, t = HEADER.unpack(header)
        check(
            magic == b"ASTRM01\0" and 0 < n <= 2500000 and 0 < t <= 1500000, "invalid mesh header"
        )
        size = 12 * n + 112 * t
        check(path.stat().st_size == HEADER.size + size, "incorrect mesh length")
        data = f.read(size)
    positions = np.frombuffer(data, "<f4", n * 3)
    triangles = np.frombuffer(data, "<u4", t * 4, 12 * n).reshape(t, 4)
    attrs = np.frombuffer(data, "<f4", t * 24, 12 * n + t * 16).reshape(2, -1, 4)
    check(np.all(np.abs(positions) <= 1e6), "invalid position")
    check(
        triangles[:, :3].max() < n and triangles[:, 3].max() <= 18, "unknown role or invalid index"
    )
    check(np.all(np.abs(attrs[0]) <= 1.001), "invalid normal")
    check(
        np.all((attrs[1] >= 0) & (attrs[1] <= 1)) and np.all(attrs[1, :, 3] == 1),
        "expected opaque sRGB",
    )
    return n, t, data


def camera(recipe: Recipe, angle: float) -> bytes:
    """Orthographic right/down/toward-viewer coordinates to Metal clip space."""
    art = recipe.source
    assert isinstance(art, Ink)
    c, s = math.cos(math.radians(angle)), math.sin(math.radians(angle))
    turn = np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])
    scale = np.array(
        [
            2 * recipe.height / recipe.width / art.height_units,
            -2 / art.height_units,
            -1 / art.depth_units,
        ]
    )
    pivot = np.array(recipe.pivot)
    transform = np.eye(4)
    transform[:3, :3] = scale[:, None] * turn
    transform[:3, 3] = scale * (pivot - turn @ pivot - np.array(art.center)) + [0, 0, 0.5]
    return transform.astype("<f4").tobytes()


def _metal(recipe: Recipe, paths: list[Path], out: Path) -> None:
    frames = []
    target = out / "metal"
    target.mkdir()
    expanded = paths * len(recipe.yaw) if len(paths) == 1 else paths
    check(sum(p.stat().st_size for p in expanded) <= 1024**3, "1 GiB expanded geometry limit")
    # The installed comparison host consumes framed data. No Blender export or
    # arbitrary user shader is involved. Only transient input packets are discarded.
    with TemporaryDirectory(dir=out) as folder:
        work = Path(folder)
        (work / "metal").mkdir()
        for index, (path, angle) in enumerate(zip(expanded, recipe.yaw, strict=True)):
            n, t, data = mesh(path)
            packet = work / f"{index:03}.bin"
            with packet.open("xb") as f:
                f.write(struct.pack("<4I", recipe.width, recipe.height, n, t))
                f.write(camera(recipe, angle))
                f.write(data)
            frames.append(
                dict(
                    shot=dict(width=recipe.width, height=recipe.height, ids=False),
                    triangles=t,
                    digest=sha256(packet),
                    yaw=angle,
                )
            )
        save(work / "geometry.json", dict(frames=frames))
        save(work / "lock.json", dict(packet=sha256(work / "geometry.json")))
        character.draw(work, target, BASE / "ink.metal", time.monotonic())
        character.images(work, "metal", frames, True)
        for p in (work / "metal").iterdir():
            if p.suffix in (".png", ".json"):
                p.rename(target / p.name)
        for name in ["geometry.json", "lock.json"]:
            (work / name).rename(out / name)


def _blender(recipe: Recipe, path: Path, out: Path) -> None:
    target = out / "blender"
    target.mkdir()
    character.call(
        [
            resolve_blender(),
            "-b",
            "--factory-startup",
            "--disable-autoexec",
            "-t",
            "2",
            "--debug-cycles",
            "--python-exit-code",
            "1",
            str(path),
            "-P",
            str(BASE / "shot_blender.py"),
            "--",
            str(out),
        ],
        target / "blender.log",
    )


def _provenance(recipe: Recipe) -> Data:
    names = ["shot.py", "cli.py", "character.py", "quality.py", "backends.py"]
    names += ["ink.metal", "character.mm"] if recipe.backend == "metal" else ["shot_blender.py"]
    return {p.name: sha256(p) for p in [*(BASE / n for n in names), Path(media.__file__)]}


def _frames(recipe: Recipe, out: Path) -> list[Path]:
    return [out / recipe.backend / f"{n:03}.png" for n in range(len(recipe.yaw))]


def _device(recipe: Recipe, out: Path) -> str:
    base = out / recipe.backend
    info = read_json(base / "proof.json")
    rows = info["frames"]
    check(info["device"] and len(rows) == len(recipe.yaw), "incomplete device evidence")
    if recipe.backend == "metal":
        lock = read_json(out / "lock.json")
        check(lock["packet"] == sha256(out / "geometry.json"), "changed packet index")
        packets = read_json(out / "geometry.json")["frames"]
        check([p["yaw"] for p in packets] == recipe.yaw, "incorrect orbit")
        character.images(out, "metal", packets)
        check(info["samples"] == 4 and info["registry"], "missing Metal evidence")
    else:
        log = (base / "blender.log").read_text()
        traces = [line for line in log.splitlines() if "Path tracing on:" in line]
        check(
            info["engine"] == "cycles"
            and info["backend"] == "METAL"
            and len(traces) >= len(rows)
            and all("[METAL_" in line and "[CPU_" not in line for line in traces),
            "Cycles Metal not confirmed",
        )
        art = recipe.source
        assert isinstance(art, Blend)
        check(
            [x["yaw"] for x in rows] == recipe.yaw
            and all(
                r["frame"] == art.first_frame + j
                and r["status"] == "completed"
                and r["seconds"] > 0
                for j, r in enumerate(rows)
            ),
            "incomplete Blender sequence",
        )
    return info["device"]


def _encode(recipe: Recipe, out: Path) -> None:
    pattern = str(out / recipe.backend).replace("%", "%%") + "/%03d.png"
    media._run(
        [
            *media._FFMPEG,
            "-protocol_whitelist",
            "file",
            "-f",
            "image2",
            "-threads",
            "1",
            "-framerate",
            str(recipe.fps),
            "-start_number",
            "0",
            "-start_number_range",
            "1",
            "-i",
            pattern,
            "-frames:v",
            str(len(recipe.yaw)),
            "-vf",
            "setsar=1",
            "-an",
            "-c:v",
            "libx264",
            "-crf",
            "14",
            "-pix_fmt",
            "yuv420p",
            "-threads:v",
            "2",
            "-fps_mode",
            "passthrough",
            "-movflags",
            "+faststart",
            str(out / "movie.mp4"),
        ]
    )


def _report(recipe: Recipe, out: Path) -> Data:
    pictures = _frames(recipe, out)
    proof = out / recipe.backend / "proof.json"
    movie = out / "movie.mp4"
    files = [out / "job.json", proof, *pictures, movie]
    if recipe.backend == "metal":
        files += [out / "geometry.json", out / "lock.json", out / "metal/receipt.json"]
    else:
        files += [out / "blender/blender.log"]
    check(all(p.is_file() and not p.is_symlink() for p in files), "missing or linked output")
    check(sorted((out / recipe.backend).glob("*.png")) == pictures, "unexpected sequence")
    decoded = media.inspect_clip(
        movie, frames=len(pictures), fps=recipe.fps, width=recipe.width, height=recipe.height
    )
    return dict(
        backend=recipe.backend,
        device=_device(recipe, out),
        source=_provenance(recipe),
        files={str(p.relative_to(out)): sha256(p) for p in files},
        playback=decoded,
        pixels=quality.inspect_frames(pictures, recipe.width, recipe.height),
        review="pending",
        release=False,
    )


def verify(out: Path) -> tuple[Recipe, Data]:
    receipt = read_json(out / "receipt.json")
    job = read_json(out / "job.json")
    recipe = Recipe.model_validate(job["recipe"])
    source = Path(job["input"])
    check(sha256(source) == job["sha256"], "changed recipe")
    raw = read_json(source)
    raw.setdefault("backend", recipe.backend)
    check(Recipe.model_validate(raw) == recipe, "resolved and source recipes differ")
    recipe.inputs(source.parent)
    check(receipt == _report(recipe, out), "stale render evidence, source or movie")
    return recipe, receipt


def render(path: Path, out: Path, backend: str | None) -> Data:
    start = time.monotonic()
    initial_digest = sha256(path)
    raw = read_json(path)
    if backend is not None:
        check(raw.setdefault("backend", backend) == backend, "backend conflicts with recipe")
    recipe = Recipe.model_validate(raw)
    inputs = recipe.inputs(path.parent)
    identity = _provenance(recipe)
    out.mkdir(parents=True, exist_ok=False)
    save(out / "job.json", dict(recipe=recipe.model_dump(), input=str(path), sha256=initial_digest))
    if recipe.backend == "metal":
        _metal(recipe, inputs, out)
    else:
        _blender(recipe, inputs[0], out)
    _device(recipe, out)
    _encode(recipe, out)
    receipt = _report(recipe, out)
    check(
        initial_digest == sha256(path)
        and identity == receipt["source"]
        and recipe.inputs(path.parent) == inputs,
        "source changed during rendering",
    )
    save(out / "receipt.json", receipt)
    save(out / "timing.json", dict(wall_s=time.monotonic() - start))
    return _summary(out, receipt)


def _summary(out: Path, receipt: Data) -> Data:
    return dict(
        movie=str(out / "movie.mp4"),
        receipt_sha256=sha256(out / "receipt.json"),
        **{key: receipt[key] for key in ("backend", "device", "playback", "pixels", "release")},
    )


def compare(args: Namespace) -> Data:
    paths = [args.metal.resolve(), args.blender.resolve()]
    recipes = [verify(p)[0] for p in paths]
    a, b = recipes
    check((a.backend, b.backend) == ("metal", "blender"), "expected Metal then Blender")
    check(
        a.reference.sha256 == b.reference.sha256
        and a.direction == b.direction
        and (a.width, a.height, a.yaw, a.fps) == (b.width, b.height, b.yaw, b.fps),
        "unmatched reference, direction or timeline",
    )
    pair = dict(
        reference=a.reference.sha256,
        direction=a.direction,
        receipts=[sha256(p / "receipt.json") for p in paths],
    )
    out = args.out
    if not args.assessment:
        out.mkdir(parents=True, exist_ok=False)
        quality.comparison(_frames(a, paths[0]), _frames(b, paths[1]), 0, out / "comparison.png")
        pair["sheet_sha256"] = sha256(out / "comparison.png")
        save(out / "pair.json", pair)
        save(out / "review-template.json", workflow._template(fingerprint(pair)))
        return dict(status="review required", pair=pair, release=False)
    pair["sheet_sha256"] = sha256(out / "comparison.png")
    review = workflow.Review.model_validate(read_json(args.assessment))
    check(
        pair == read_json(out / "pair.json") and review.comparison_sha256 == fingerprint(pair),
        "stale comparison",
    )
    save(out / "review.json", review.model_dump())
    return dict(decision=review.decision, winner=review.winner, release=False)


def command(args: Namespace) -> Data:
    if args.operation == "render-schema":
        return Recipe.model_json_schema()
    if args.operation == "render":
        return render(args.recipe.resolve(strict=True), args.out.resolve(), args.backend)
    if args.operation == "compare-renders":
        return compare(args)
    out = args.run.resolve()
    return _summary(out, verify(out)[1])
