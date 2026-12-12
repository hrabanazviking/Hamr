"""Local whole-object renders, PCM slices and checked Movie assembly."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any

from hamr.blender_bridge.runner import run_blender_script

from .. import audio, media
from ..project import read_json, sha256
from .demo import write_config
from .mixer import mix
from .timeline import Scene, compile_scene


def _blender(script: str, args: list[Path], scene: Path | None = None) -> None:
    options = ["--factory-startup", "--disable-autoexec"]
    if scene:
        options.append(str(scene))
    result = run_blender_script(
        Path(__file__).with_name(script),
        script_args=[str(p.resolve()) for p in args],
        blender_args=options,
        timeout=1200,
    )
    if not result.success:
        raise ValueError("Blender failed: " + (result.stdout + result.stderr)[-1600:])


def demo(out: Path) -> dict[str, str]:
    """Create an editable example from scratch, separate from the generic renderer."""
    out.mkdir(parents=True, exist_ok=False)
    _blender("make_demo.py", [out / "stage.blend"])
    return {"scene": str(write_config(out).resolve())}


def _asset(root: Path, name: str, extension: str) -> Path:
    path = (root / name).resolve()
    if (
        Path(name).is_absolute()
        or not path.is_relative_to(root)
        or path.suffix.lower() != extension
        or not path.is_file()
    ):
        raise ValueError(f"Expected a local project {extension} file: {name}")
    return path


def _run(directory: Path, args: list[str]) -> None:
    command = ["ffmpeg", "-v", "error", "-nostdin", "-n", "-xerror", *args]
    result = subprocess.run(command, cwd=directory, timeout=600, text=True, capture_output=True)
    if result.returncode:
        raise ValueError("FFmpeg failed: " + result.stderr[-1400:])


def _write(path: Path, payload: dict[str, Any]) -> None:
    with path.open("x", encoding="utf-8") as stream:
        json.dump(payload, stream, indent=2, ensure_ascii=False, allow_nan=False)
        stream.write("\n")


def render(manifest: Path, out: Path, start: int = 0, count: int | None = None) -> dict[str, Any]:
    """Render one independent half-open window, including tails of preceding sounds."""
    manifest = manifest.resolve(strict=True)
    scene = Scene.model_validate(read_json(manifest))
    packet = compile_scene(scene, start, count)
    blend = _asset(manifest.parent, scene.blend, ".blend")
    sounds = {}
    for entity in scene.entities:
        for cue in entity.cues:
            if cue.sound not in ("bell", "tap"):
                path = _asset(manifest.parent, cue.sound, ".wav")
                layout = audio.wav_layout(path)
                if layout.rate != scene.rate or layout.channels != 1:
                    raise ValueError(f"Expected mono {scene.rate} Hz PCM16 for {cue.sound}")
                sounds[cue.sound] = path
    packet["inputs"] = {scene.blend: sha256(blend), **{k: sha256(v) for k, v in sounds.items()}}
    packet["manifest_sha256"] = sha256(manifest)
    events = scene.events()
    for event in events:
        if event["sound"] in sounds:
            event["sound"] = str(sounds[event["sound"]])
    out.mkdir(parents=True, exist_ok=False)
    timeline, folder, wav = out / "timeline.json", out / "frames", out / "effects.wav"
    folder.mkdir()
    _write(timeline, packet)
    lo, hi = packet["sample_start"], packet["sample_end"]
    mix(events, wav, start=lo, end=hi, rate=scene.rate)
    audio.validate_wav(wav, rate=scene.rate, samples=hi - lo)
    _blender("blender_scene.py", [timeline, folder], blend)
    length = packet["end"] - start
    if {p.name for p in folder.iterdir()} != {
        f"frame-{i:06d}.png" for i in range(start, start + length)
    }:
        raise ValueError("Incomplete rendered sequence")
    _run(
        out,
        [
            "-threads",
            "1",
            "-framerate",
            str(scene.fps),
            "-start_number",
            str(start),
            "-start_number_range",
            "1",
            "-i",
            "frames/frame-%06d.png",
            "-an",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-g",
            "1",
            "-qp",
            "0",
            "-threads:v",
            "1",
            "shot.mov",
        ],
    )
    clip = out / "shot.mov"
    video = dict(width=scene.width, height=scene.height, fps=scene.fps)
    report = {
        "range": [start, start + length],
        "samples": hi - lo,
        "events": packet["events"],
        "silent": media.inspect_clip(clip, frames=length, **video),
    }
    if length * scene.rate == (hi - lo) * scene.fps:
        master = out / "master.mov"
        proof = media.assemble([clip], wav, master, counts=[length], **video)
        if proof != media.verify([clip], wav, master, counts=[length], **video):
            raise ValueError("Decoded master changed during assembly")
        report["master"] = proof
        _run(
            out,
            [
                "-threads",
                "1",
                "-i",
                "master.mov",
                "-map",
                "0:v:0",
                "-map",
                "0:a:0",
                "-c:v",
                "libx264",
                "-crf",
                "14",
                "-threads:v",
                "1",
                "-pix_fmt",
                "yuv420p",
                "-c:a",
                "aac",
                "-b:a",
                "160k",
                "-movflags",
                "+faststart",
                "preview.mp4",
            ],
        )
    else:
        report["assembly"] = "Fractional sample duration. Kept separate video and PCM slice."
    report["sha256"] = {p.name: sha256(p) for p in out.iterdir() if p.is_file()}
    _write(out / "report.json", report)
    return {"directory": str(out.resolve()), **report}
