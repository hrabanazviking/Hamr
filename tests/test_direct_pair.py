"""Opt-in smoke test for the installed client with production MSL and Cycles.

No visual decision is forged here. A real selection is made only after inspection.
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest
from PIL import Image

from hamr.direct.backends import save
from hamr.movie.project import read_json, sha256

pytestmark = pytest.mark.skipif(
    os.environ.get("RUN_DIRECT_PAIR") != "1",
    reason="Needs installed Astrally, local Metal/MPS access, clang++ and Blender",
)


def _invoke(*args: str | Path, missing_blender: bool = False) -> None:
    env = os.environ.copy()
    if missing_blender:
        env["BLENDER_PATH"] = "/deliberately-not-installed/Blender"
    subprocess.run(["astrally", "direct", *args], env=env, check=True, timeout=180)


def test_render_pair_and_independent_slice(tmp_path: Path) -> None:
    project = tmp_path / "brief"
    _invoke("init", project)
    scene = read_json(project / "scene.json")
    scene.update(mock_width=256, mock_height=144, mock_start=28, mock_count=5)
    save(project / "low.json", scene)
    run = tmp_path / "take"
    _invoke("mock", project / "low.json", run)
    pair = read_json(run / "comparison.json")
    assert pair["status"] == "compared" and not pair["errors"]
    assert pair["sheet_sha256"] == sha256(run / "comparison.png")
    for engine in ("metal", "cycles"):
        result = pair["results"][engine]
        assert result["packet_sha256"] == sha256(run / "packet.json")
        assert result["metrics"]["frozen_frames"] == 0
        assert result["metrics"]["unstable_frames"] == 0
    assert read_json(run / "metal" / "proof.json")["mps"] is True
    assert (run / "cycles" / "scene.blend").stat().st_size > 0

    scene.update(mock_start=29, mock_count=3)
    save(project / "slice.json", scene)
    isolated = tmp_path / "native"
    _invoke("mock", project / "slice.json", isolated, "--only", "metal", missing_blender=True)
    assert read_json(isolated / "comparison.json")["status"] == "isolated"
    assert not (isolated / "comparison.png").exists()
    assert not (isolated / "cycles").exists()
    for i in range(29, 32):
        name = f"frame-{i:06d}.ppm"
        with Image.open(run / "metal" / name) as base, Image.open(isolated / "metal" / name) as cut:
            assert base.tobytes() == cut.tobytes()
