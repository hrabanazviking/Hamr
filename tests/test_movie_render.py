"""Bounded smoke tests of the movie adapter and its failure paths."""

import os
from pathlib import Path
from typing import TypedDict

import pytest

from hamr.movie import render
from hamr.movie.media import inspect_clip


class _Timing(TypedDict):
    frames: int
    fps: int
    width: int
    height: int


class _Action(_Timing):
    action: str


SPEC = Path(__file__).resolve().parents[1] / "examples" / "tsubaki.yaml"


def test_build_failure_preserves_previous_scene(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    old = tmp_path / "rig.blend"
    old.write_bytes(b"previous build")
    monkeypatch.setenv("BLENDER_PATH", str(tmp_path / "missing"))
    with pytest.raises(ValueError, match="Hamr build failed"):
        render.build(SPEC, old)
    assert old.read_bytes() == b"previous build"
    assert list(tmp_path.iterdir()) == [old]


def test_no_silent_default_camera_or_partial_render(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    scene = tmp_path / "rig.blend"
    scene.write_bytes(b"scene")
    shot = tmp_path / "old.mov"
    shot.write_bytes(b"approved")
    args: _Action = dict(action="wave", frames=3, fps=24, width=128, height=72)
    with pytest.raises(ValueError, match="camera/action"):
        render.render(scene, shot, camera="unknown", **args)
    with pytest.raises(ValueError, match="overwrite"):
        render.render(scene, scene, camera="arc", **args)
    with pytest.raises(ValueError, match="Missing scene"):
        render.render(tmp_path / "missing.blend", shot, camera="arc", **args)
    monkeypatch.setenv("BLENDER_PATH", str(tmp_path / "missing"))
    with pytest.raises(ValueError, match="Blender render failed"):
        render.render(scene, shot, camera="arc", **args)
    assert scene.read_bytes() == b"scene"
    assert shot.read_bytes() == b"approved"


@pytest.mark.blender
@pytest.mark.skipif(os.getenv("RUN_BLENDER") != "1", reason="Set RUN_BLENDER=1 for real renders")
def test_real_movie_rig_moves_and_stays_editable(tmp_path: Path) -> None:
    scene = tmp_path / "試作 1.blend"
    render.build(SPEC, scene)
    baseline = scene.read_bytes()
    assert baseline.startswith(b"BLENDER")
    timing: _Timing = dict(frames=3, fps=24, width=128, height=72)
    for camera, action in (("arc", "wave"), ("push", "nod")):
        shot = tmp_path / f"{camera}.mov"
        render.render(scene, shot, camera=camera, action=action, **timing)
        assert inspect_clip(shot, **timing)["unique_frames"] == 3
        assert scene.read_bytes() == baseline
