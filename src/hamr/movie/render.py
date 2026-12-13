"""Local movie adapters. The caller owns input fingerprints and publication."""

from __future__ import annotations

import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

import yaml

from hamr import BuildPipeline, HamrError, Spec
from hamr.blender_bridge.runner import run_blender_script

CAMERAS = ("arc", "push", "pullback")
ACTIONS = ("wave", "nod")
SCENE_SCRIPT = Path(__file__).with_name("blender_scene.py")


def build(spec: Path, destination: Path) -> None:
    """Build an editable, self-contained Hamr starter rig without touching prior builds."""
    if spec.resolve() == destination.resolve():
        raise ValueError("Build destination would overwrite the character spec")
    try:
        avatar = Spec.from_yaml(spec)
    except (HamrError, OSError, yaml.YAMLError, TypeError, AttributeError, KeyError) as exc:
        raise ValueError(f"Invalid Hamr spec {spec}: {exc}") from exc
    hair = avatar.character.hair
    if getattr(hair, "groom", None) is not None or getattr(hair, "fringe", "classic") != "classic":
        raise ValueError("The builtin movie rig does not support portrait hair settings")
    destination.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=destination.parent) as work:
        result = BuildPipeline(blender_timeout=120).build(
            avatar, work, format="blend", base_mesh="builtin"
        )
        if not result.success or not result.output_path:
            raise ValueError("Hamr build failed: " + " ".join(result.errors))
        result.output_path.replace(destination)


def render(
    scene: Path,
    destination: Path,
    *,
    camera: str,
    action: str,
    frames: int,
    fps: int,
    width: int,
    height: int,
    exposure: float = 0.0,
    reveal: int = 0,
) -> None:
    """Render one silent CFR shot from a trusted, freshly built Hamr rig."""
    if camera not in CAMERAS or action not in ACTIONS:
        raise ValueError(f"Unknown movie camera/action {camera!r}/{action!r}")
    if not -5 <= exposure <= 5 or (
        reveal and (camera != "pullback" or not 0 < reveal < frames - 1)
    ):
        raise ValueError("Invalid exposure or pullback timing")
    if scene.resolve() == destination.resolve():
        raise ValueError("Movie destination would overwrite the scene")
    if not scene.is_file():
        raise ValueError(f"Missing scene: {scene}")
    if (
        any(type(n) is not int or n <= 0 for n in (frames, fps, width, height))
        or width % 2
        or height % 2
    ):
        raise ValueError("Expected positive frame count and fps, positive even dimensions")
    destination.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=destination.parent) as work:
        result = run_blender_script(
            SCENE_SCRIPT,
            script_args=[
                str(Path(work).resolve()),
                camera,
                action,
                str(frames),
                str(fps),
                str(width),
                str(height),
                str(exposure),
                str(reveal),
            ],
            blender_args=["--factory-startup", "--disable-autoexec", str(scene.resolve())],
            timeout=600,
        )
        if not result.success:
            raise ValueError(
                f"Blender render failed ({result.exit_code}): "
                + (result.stdout + result.stderr)[-1400:]
            )
        if len(list(Path(work).glob("frame-*.png"))) != frames:
            raise ValueError("Blender did not render the complete frame sequence")
        try:
            subprocess.run(
                [
                    "ffmpeg",
                    "-nostdin",
                    "-v",
                    "error",
                    "-xerror",
                    "-framerate",
                    str(fps),
                    "-start_number",
                    "1",
                    "-i",
                    "frame-%06d.png",
                    "-an",
                    "-c:v",
                    "libx264",
                    "-pix_fmt",
                    "yuv420p",
                    "-qp",
                    "0",
                    "-g",
                    "1",
                    "-threads",
                    "1",
                    "shot.mov",
                ],
                cwd=work,
                check=True,
                capture_output=True,
                text=True,
                timeout=180,
            )
        except subprocess.CalledProcessError as exc:
            raise ValueError(f"FFmpeg could not encode shot: {exc.stderr[-1200:]}") from exc
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise ValueError(f"FFmpeg could not encode shot: {exc}") from exc
        (Path(work) / "shot.mov").replace(destination)
