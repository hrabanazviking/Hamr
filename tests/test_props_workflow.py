"""CLI contracts and opt-in decoded evidence for the finished-object example."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from hamr.movie import media
from hamr.movie.project import read_json, sha256
from hamr.movie.props.check_demo import _decode, measure
from hamr.movie.props.demo import write_config
from hamr.movie.props.workflow import render

CUTS = {"left": (12, 4), "right": (16, 5), "tail": (21, 11)}


def _cli(*args: object) -> dict[str, Any]:
    invocation = [sys.executable, "-B", "-m", "hamr.movie.props", *map(str, args)]
    result: dict[str, Any] = json.loads(subprocess.check_output(invocation, timeout=1500))
    return result


def test_cli_plan_without_blender(tmp_path: Path) -> None:
    scene = write_config(tmp_path)
    packet = _cli("plan", scene, "--start", 16, "--count", 1)
    assert packet["sample_start"] == 32000 and packet["sample_end"] == 34000
    assert packet["poses"][0]["offsets"] == {"star": [0, 0, 0.55], "bell": [0, 0, 0]}
    assert [(e["entity"], e["cue"]) for e in packet["events"]] == [("star", "rise")]


def test_local_inputs_and_no_overwrite(tmp_path: Path) -> None:
    root = tmp_path / "project"
    root.mkdir()
    path = write_config(root)
    outside = tmp_path / "outside.blend"
    outside.touch()
    (root / "stage.blend").symlink_to(outside)
    with pytest.raises(ValueError, match="local project"):
        render(path, root / "new")
    doc = read_json(path)
    (root / "local.blend").touch()
    doc["blend"] = "local.blend"
    doc["entities"][1]["cues"][0]["sound"] = "../missing.wav"
    other = root / "invalid.json"
    other.write_text(json.dumps(doc))
    with pytest.raises(ValueError, match="local project"):
        render(other, root / "new")
    assert not (root / "new").exists()
    doc["entities"][1]["cues"][0]["sound"] = "bell"
    valid = root / "valid.json"
    valid.write_text(json.dumps(doc))
    with pytest.raises(FileExistsError):
        render(valid, root)


def check_renders(root: Path) -> dict[str, Any]:
    """Check actual MOV and MP4 decodes without trusting the cue list as timing evidence."""
    original, shifted = (read_json(root / name) for name in ("scene.json", "shifted.json"))
    original["entities"][0]["start"] += 6
    assert original == shifted
    results = {}
    for extension in ("master.mov", "preview.mp4"):
        first = measure(root / "base" / extension)
        second = measure(root / "shifted" / extension)
        assert first["synchronized"] and second["synchronized"]
        assert first["visual"] == [
            (16, "star/rise"),
            (30, "star/land"),
            (40, "bell/ring"),
            (58, "bell/rest"),
            (72, "star/rise"),
            (86, "star/land"),
            (96, "bell/ring"),
            (114, "bell/rest"),
        ]
        assert second["visual"] == [
            (i + (6 if name.startswith("star/") else 0), name) for i, name in first["visual"]
        ]
        if extension == "master.mov":
            assert (first["first_nonzero_sample"], second["first_nonzero_sample"]) == (32000, 44000)
        results[extension] = {"base": first, "shifted": second}
    bad = measure(root / "wrong.mov")
    assert not bad["synchronized"] and bad["delay_samples"][0] < -11900
    still, quiet = _decode(root / "no-fire" / "master.mov")
    assert len(still) == 60 and np.all(still == still[0])
    assert len(quiet) == 120000 and not quiet.any()
    assert read_json(root / "no-fire" / "timeline.json")["events"] == []
    frames, sound = _decode(root / "base" / "master.mov")
    events = []
    for key, (start, count) in CUTS.items():
        video, pcm = _decode(root / key / "master.mov")
        end = start + count
        assert np.array_equal(video, frames[start:end])
        assert np.array_equal(pcm, sound[start * 2000 : end * 2000])
        events.extend(read_json(root / key / "timeline.json")["events"])
    assert [e["sample"] for e in events] == [32000, 60000]
    for take in ("base", "shifted", "no-fire", *CUTS):
        packet = read_json(root / take / "timeline.json")
        assert all(sha256(root / k) == v for k, v in packet["inputs"].items())
    return {
        "decoded": results,
        "rejected_control": bad,
        "silent_samples": len(quiet),
        "static_frames": len(still),
        "identical_slices_start_count": CUTS,
        "slice_onsets": [e["sample"] for e in events],
    }


@pytest.mark.skipif(os.getenv("HAMR_RENDER_PROPS") != "1", reason="opt-in Blender + FFmpeg")
def test_whole_prop_sync(tmp_path: Path) -> None:
    root = tmp_path / "props"
    path = Path(_cli("demo", root)["scene"])
    initial = sha256(root / "stage.blend")
    _cli("render", path, root / "base")
    doc = read_json(path)
    doc["entities"][0]["start"] += 6
    (root / "shifted.json").write_text(json.dumps(doc))
    _cli("render", root / "shifted.json", root / "shifted")
    doc = read_json(path)
    for entity in doc["entities"]:
        entity["keys"] = entity["keys"][:1]
        entity["markers"] = []
    (root / "no-fire.json").write_text(json.dumps(doc))
    _cli("render", root / "no-fire.json", root / "no-fire", "--count", 60)
    for key, (start, count) in CUTS.items():
        _cli("render", path, root / key, "--start", start, "--count", count)
    media.assemble(
        [root / "shifted/shot.mov"],
        root / "base/effects.wav",
        root / "wrong.mov",
        counts=[120],
        fps=24,
        width=640,
        height=360,
    )
    check_renders(root)
    assert sha256(root / "stage.blend") == initial
