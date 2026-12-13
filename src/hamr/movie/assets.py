"""Local inputs, source snapshots, and sample-accurate shot packets."""

from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

from PIL import Image

from hamr import Spec
from hamr.blender_bridge.runner import get_blender_version

from . import audio
from .project import (
    Approved,
    Blocking,
    Imported,
    Native,
    Project,
    Shot,
    fingerprint,
    read_json,
    sha256,
)
from .recipes import compile_shot

ROOT = Path(__file__).resolve().parents[1]


def checked(path: Path, digest: str) -> Path:
    if path.is_symlink() or not path.is_file() or sha256(path) != digest:
        raise ValueError(f"Missing or changed file: {path}")
    return path


def write_json(path: Path, data: object) -> None:
    payload = json.dumps(data, indent=2, sort_keys=True, ensure_ascii=False, allow_nan=False)
    with TemporaryDirectory(dir=path.parent) as work:
        out = Path(work) / "new.json"
        out.write_text(payload + "\n", encoding="utf-8")
        out.replace(path)


def toolchain(local_render: bool) -> dict[str, Any]:
    version = subprocess.run(
        ["ffmpeg", "-version"], timeout=10, check=True, text=True, capture_output=True
    ).stdout.splitlines()[0]
    tools: dict[str, Any] = {"ffmpeg": version}
    if local_render:
        blender = get_blender_version()
        if not blender:
            raise ValueError("Blender unavailable for Hamr shots")
        files = [
            "core/models.py",
            "core/spec.py",
            "core/validate.py",
            "core/pipeline.py",
            "blender_bridge/runner.py",
            "scripts/build_avatar.py",
            "scripts/starter.py",
            "export/variants.py",
            "rigs/verify.py",
            "movie/render.py",
        ]
        tools.update(
            blender=blender,
            builder={name: sha256(ROOT / name) for name in files},
            scene_script=sha256(ROOT / "movie/blender_scene.py"),
        )
    return tools


class Assets:
    def __init__(self, root: Path, project: Project, state: dict[str, Any]):
        self.root = root
        self.project = project
        self.state = state
        self.tools = toolchain(any(isinstance(s.source, Blocking) for s in project.shots))
        self.native_tools: dict[str, str] = {}
        if any(isinstance(s.source, Native) for s in project.shots):
            from .native import binary_path

            binary = binary_path()
            self.native_tools = {
                "ffmpeg": self.tools["ffmpeg"],
                "renderer": "hamr-shot",
                "binary": binary.name,
                "binary_sha256": sha256(binary),
                "adapter_sha256": sha256(ROOT / "movie/native.py"),
            }

    def input(self, name: str) -> Path:
        path = (self.root.parent / name).resolve()
        if (
            Path(name).is_absolute()
            or not path.is_relative_to(self.root.parent)
            or path.is_relative_to(self.root)
            or not path.is_file()
        ):
            raise ValueError(f"Missing file or non-project path: {name}")
        return path

    def snapshot(self, name: str, suffix: str, expected: str | None = None) -> str:
        source = self.input(name)
        key = sha256(source)
        if expected is not None and key != expected:
            raise ValueError(f"Changed pinned input: {name}")
        target = self.root / "assets" / (key + suffix)
        if not target.exists():
            with TemporaryDirectory(dir=self.root) as work:
                copy = Path(work) / "asset"
                shutil.copyfile(source, copy)
                checked(copy, key).replace(target)
        checked(target, key)
        return key

    def references(self, refs: list[Approved]) -> list[dict[str, str]]:
        result = []
        for ref in refs:
            key = self.snapshot(ref.path, ".image", ref.sha256)
            with Image.open(self.root / "assets" / (key + ".image")) as image:
                if image.format not in ("PNG", "JPEG"):
                    raise ValueError("References must be PNG or JPEG")
                image.verify()
            result.append(ref.model_dump())
        return result

    def tracks(self) -> dict[str, str]:
        p = self.project
        tracks = {}
        for name, source in {"master": p.master, **p.stems}.items():
            pin = self.state.get("master") if name == "master" else None
            key = self.snapshot(source, ".wav", pin)
            path = self.root / "assets" / (key + ".wav")
            audio.validate_wav(path, rate=p.rate, samples=p.sample(p.shots[-1].end))
            tracks[name] = key
        return tracks

    def slice(self, track: str, start: int, end: int) -> str:
        index: dict[str, str] = self.state["slices"]
        key = f"{track}.{start}-{end}"
        target = self.root / "audio" / (key + ".wav")
        if key not in index:
            with TemporaryDirectory(dir=self.root) as work:
                out = Path(work) / "slice.wav"
                audio.slice_wav(self.root / "assets" / (track + ".wav"), out, start=start, end=end)
                index[key] = sha256(out)
                out.replace(target)
        digest = index[key]
        checked(target, digest)
        return digest

    def _portrait(self, shot: Shot) -> None:
        if not shot.portrait_controls or not shot.rebuild:
            return
        self.references(list(shot.portrait_controls.values()))
        for angle in ("front", "quarter", "profile"):
            pair = [shot.portrait_controls[angle + "_" + k] for k in ("matte", "finish")]
            sizes = set()
            for ref in pair:
                with Image.open(self.root / "assets" / (ref.sha256 + ".image")) as img:
                    sizes.add(img.size)
            if len(sizes) != 1:
                raise ValueError(f"{angle}: mismatched control dimensions")
        if shot.rebuild.nine_view:
            report = shot.rebuild.camera_report
            if report:
                from .orbit import orbit

                self.snapshot(report.path, ".json", report.sha256)
                actual = orbit(
                    self.root.parent, self.input(report.path), self.input(shot.rebuild.rebuilt.path)
                )
                for view, row in zip(shot.rebuild.nine_view, actual["nine_view"], strict=True):
                    row["image"]["approved_by"] = view.image.approved_by
                    if row != view.model_dump():
                        raise ValueError(f"{view.check}: evidence differs from camera report")
            views = [view.image for view in shot.rebuild.nine_view]
            self.references(views)
            dimensions = set()
            pixels = set()
            for ref in views:
                with Image.open(self.root / "assets" / (ref.sha256 + ".image")) as img:
                    dimensions.add(img.size)
                    if img.width != img.height or len(dimensions) != 1:
                        raise ValueError("Use matching square frames for the nine views")
                    pixels.add(hashlib.sha256(img.convert("RGBA").tobytes()).digest())
            if len(pixels) != 9:
                raise ValueError("Repeated image pixels in nine-view evidence")
        baseline, rebuilt = shot.rebuild.baseline, shot.rebuild.rebuilt
        if self.input(baseline.path).samefile(self.input(rebuilt.path)):
            raise ValueError("Supply separate original and rebuilt scenes")
        for ref in (baseline, rebuilt):
            key = self.snapshot(ref.path, ".blend", ref.sha256)
            with (self.root / "assets" / (key + ".blend")).open("rb") as stream:
                if stream.read(7) != b"BLENDER":
                    raise ValueError("Expected an uncompressed Blender scene")

    def prepare(self) -> dict[str, str]:
        p = self.project
        tracks = self.tracks()
        spec = self.snapshot(p.character.spec, ".yaml")
        try:
            Spec.from_yaml(self.root / "assets" / (spec + ".yaml"))
        except Exception as exc:
            raise ValueError(f"Invalid character spec: {p.character.spec}: {exc}") from exc
        canon = {
            **p.character.model_dump(),
            "spec_sha256": spec,
            "references": self.references(p.character.references),
        }
        builder = {k: self.tools[k] for k in ("blender", "builder") if k in self.tools}
        scene_key = fingerprint([spec, builder])
        current = {}
        for shot in p.shots:
            window = p.window(shot)
            start, end = window["start_sample"], window["end_sample"]
            slices = {
                name: {
                    "path": f"audio/{track}.{start}-{end}.wav",
                    "sha256": self.slice(track, start, end),
                }
                for name, track in tracks.items()
            }
            local = isinstance(shot.source, Blocking)
            if isinstance(shot.source, Imported):
                clip = shot.source.clip
                self.snapshot(clip.path, ".mov", clip.sha256)
            request = {
                "version": p.version,
                **p.video,
                "rate": p.rate,
                "character": canon,
                "producer": p.producer,
                "shot": {
                    **shot.model_dump(exclude_none=True),
                    "references": self.references(shot.references),
                },
                "tools": self.tools if local else {"ffmpeg": self.tools["ffmpeg"]},
                "scene_key": scene_key if local else None,
                "audio": slices,
                **window,
                "external_cents": 0,
            }
            if isinstance(shot.source, Native):
                request["tools"] = self.native_tools
            self._portrait(shot)
            if shot.recipe:
                request["compiled"] = compile_shot(p, shot)
            key = fingerprint(request)
            packet = self.root / "requests" / (key + ".json")
            if packet.exists():
                if fingerprint(read_json(packet)) != key:
                    raise ValueError(f"Changed shot packet: {packet}")
            else:
                write_json(packet, request)
            current[shot.id] = key
        self.state.update(
            master=tracks["master"],
            tracks=tracks,
            spec=spec,
            scene_key=scene_key,
            current=current,
            project=p.model_dump(),
        )
        return current
