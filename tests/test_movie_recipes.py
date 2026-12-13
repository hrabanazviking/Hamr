"""Compile the authoring manifest without a movie workspace, renderer or media files."""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from hamr.movie.project import Project, read_json
from hamr.movie.recipes import prompts

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = Path("examples/tidegate.movie.json")


def cli(path: Path, *args: str, error: str | None = None) -> dict[str, Any]:
    run = subprocess.run(
        [sys.executable, "-m", "hamr.movie", "prompt", str(path), *args],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=20,
    )
    if error:
        assert run.returncode == 1 and error in run.stderr, run.stderr
        assert not run.stdout and "Traceback" not in run.stderr
        return {}
    assert run.returncode == 0, run.stderr
    result = json.loads(run.stdout)
    canonical = json.dumps(result["shots"], sort_keys=True, separators=(",", ":"))
    assert result["sha256"] == hashlib.sha256(canonical.encode()).hexdigest()
    return dict(result)


@pytest.fixture
def manifest() -> dict[str, Any]:
    return read_json(ROOT / EXAMPLE)


def test_prompt_cli_and_shot_selection(manifest: dict[str, Any]) -> None:
    compiled = cli(EXAMPLE)
    assert compiled == cli(EXAMPLE)
    assert compiled["title"] == manifest["title"]
    welcome, lake, reveal = compiled["shots"]
    assert [s["shot"] for s in compiled["shots"]] == ["welcome", "lake", "reveal"]
    assert cli(EXAMPLE, "--shot", "lake")["shots"] == [lake]
    cli(EXAMPLE, "--shot", "missing", error="Unknown shot")
    assert welcome["controls"]["camera"] == "push"
    assert welcome["controls"]["exposure_ev"] == -0.25
    assert lake["controls"]["renderer"] == "native"
    assert lake["controls"]["start_sample"] == 24000
    assert manifest["character"]["canon"] in welcome["prompt"]
    assert manifest["character"]["canon"] not in lake["prompt"]
    assert reveal["controls"]["camera"] == "pullback"
    assert reveal["controls"]["pullback_midpoint"] == 12
    assert reveal["cues"]["reveal"] == {"frame": 12, "sample": 24000}
    assert reveal["cues"]["subtitle"] == "渡し舟が来た。"
    for item, shot in zip(compiled["shots"], manifest["shots"], strict=True):
        assert item["recipe"] == shot["recipe"]["name"]
        assert shot["recipe"]["camera_start"] in item["prompt"]
        assert shot["recipe"]["camera_end"] in item["prompt"]
        assert item["cues"]["sound"]["direction"] == shot["recipe"]["sound"]
        assert item["controls"]["tracks"] == ["master", "melody", "pulse"]
        assert item["review"] and item["reference"]["url"].startswith("https://")


def test_manifest_edits_only_change_selected_directions(
    manifest: dict[str, Any], tmp_path: Path
) -> None:
    path = tmp_path / "story.json"
    before = cli(EXAMPLE)
    path.write_text(json.dumps(manifest, sort_keys=True))
    assert cli(path) == before
    lake = manifest["shots"][1]["recipe"]
    lake.update(camera_end="a reed bowing in the wind", exposure_ev=1.25)
    path.write_text(json.dumps(manifest))
    after = cli(path)
    assert before["sha256"] != after["sha256"]
    assert before["shots"][::2] == after["shots"][::2]
    edited = after["shots"][1]
    assert lake["camera_end"] in edited["prompt"] and "1.25 EV" in edited["prompt"]
    assert edited["controls"] == before["shots"][1]["controls"]
    assert "exposure_ev" not in edited["controls"]
    lake["name"] = "unsupported_recipe"
    path.write_text(json.dumps(manifest))
    cli(path, "--shot", "lake", error="unsupported_recipe")
    assert list(tmp_path.iterdir()) == [path]


def test_portrait_and_environment_optics(manifest: dict[str, Any]) -> None:
    portrait = prompts(Project.model_validate(manifest), "welcome")["shots"][0]
    assert "lashes" in portrait["prompt"] and "roughness" in portrait["prompt"]
    assert "chromatic" not in portrait["prompt"]
    assert "eyelid" in " ".join(portrait["review"])
    manifest["shots"][0]["recipe"].update(face=False, edge_optics=True, variant="layout")
    space = prompts(Project.model_validate(manifest), "welcome")["shots"][0]
    assert "chromatic" in space["prompt"] and "roughness" not in space["prompt"]
    assert "lashes" not in space["prompt"] and "eyelid" not in " ".join(space["review"])
    assert space["controls"] == portrait["controls"]


def test_reference_observation_and_review_style(manifest: dict[str, Any]) -> None:
    before = prompts(Project.model_validate(manifest), "welcome")["shots"][0]
    evidence = {
        "sha256": "b" * 64,
        "fps": 60,
        "start": 71,
        "end": 72,
        "reviewer": "fixture",
        "observation": "The light stays behind the shoulder.",
    }
    recipe = manifest["shots"][0]["recipe"]
    recipe.update(evidence=[evidence], style="naturalistic")
    after = prompts(Project.model_validate(manifest), "welcome")["shots"][0]
    assert before["observations"] == [] and after["observations"] == [evidence]
    assert "stylized" in " ".join(before["review"])
    assert "inertia" in " ".join(after["review"])
    assert before["controls"] == after["controls"]
    assert after["controls"]["fps"] == 24
    for error in ({"start": 72}, {"fps": 0}, {"sha256": "short"}, {"reviewer": " "}):
        recipe["evidence"] = [{**evidence, **error}]
        with pytest.raises(ValueError, match="evidence"):
            Project.model_validate(manifest)


def test_cues_use_absolute_sample_boundaries(manifest: dict[str, Any]) -> None:
    # Frame 25 at 44.1 kHz lands at 45937.5. Flooring a local delta loses one sample.
    manifest.update(rate=44100, beats=[45936, 45937, 47775, 51450])
    _, lake, reveal = manifest["shots"]
    lake["end"] = reveal["start"] = 25
    reveal["recipe"].update(sound_frame=1, reveal_frame=3)
    shot = prompts(Project.model_validate(manifest), "reveal")["shots"][0]
    assert shot["controls"]["start_sample"] == 45937
    assert shot["controls"]["end_sample"] == 88200
    assert shot["controls"]["beats"] == [
        {"frame": 0, "sample": 0},
        {"frame": 1, "sample": 1838},
        {"frame": 3, "sample": 5513},
    ]
    assert shot["cues"]["sound"]["sample"] == 1838
    assert shot["cues"]["reveal"] == {"frame": 3, "sample": 5513}
    assert shot["controls"]["pullback_midpoint"] == 3


def test_import_preserves_cues_without_implying_camera_control(manifest: dict[str, Any]) -> None:
    clip = {"path": "plate.mov", "sha256": "a" * 64, "approved_by": "fixture"}
    manifest["shots"][2]["source"] = {"type": "import", "clip": clip, "origin": "fixture"}
    shot = prompts(Project.model_validate(manifest), "reveal")["shots"][0]
    assert shot["controls"]["clip_sha256"] == clip["sha256"]
    assert {"camera", "pullback_midpoint", "exposure_ev"}.isdisjoint(shot["controls"])
    assert shot["cues"]["reveal"]["frame"] == 12


@pytest.mark.parametrize(
    "index, change",
    [
        (0, {"version": 2}),
        (0, {"exposure_ev": -5.01}),
        (0, {"exposure_ev": 5.01}),
        (0, {"edge_optics": True}),
        (0, {"surface": "a mirror"}),
        (0, {"sound_frame": -1}),
        (0, {"sound_frame": 12}),
        (1, {"surface": None}),
        (1, {"face": True}),
        (1, {"variant": "layout"}),
        (1, {"edge_optics": True}),
        (1, {"reveal_frame": 3}),
        (2, {"surface": " "}),
        (2, {"reveal_frame": None}),
        (2, {"reveal_frame": 0}),
        (2, {"reveal_frame": 23}),
        (2, {"reveal_frame": 2.5}),
    ],
)
def test_reject_invalid_recipe(
    manifest: dict[str, Any], index: int, change: dict[str, Any]
) -> None:
    manifest["shots"][index]["recipe"].update(change)
    with pytest.raises(ValueError):
        Project.model_validate(manifest)


@pytest.mark.parametrize(
    "source",
    [{"type": "hamr", "action": "wave", "camera": "arc"}, {"type": "native", "seed": 1}],
)
def test_reveal_needs_a_pullback(manifest: dict[str, Any], source: dict[str, Any]) -> None:
    manifest["shots"][2]["source"] = source
    with pytest.raises(ValueError, match="pullback"):
        Project.model_validate(manifest)


@pytest.mark.parametrize("frame", [1, 22])
def test_first_and_last_interior_reveal_frames(manifest: dict[str, Any], frame: int) -> None:
    manifest["shots"][2]["recipe"].update(reveal_frame=frame, sound_frame=23)
    shot = prompts(Project.model_validate(manifest), "reveal")["shots"][0]
    assert shot["controls"]["pullback_midpoint"] == frame
    assert shot["cues"]["sound"]["sample"] == 46000


def test_native_controls_include_valid_boundaries(manifest: dict[str, Any]) -> None:
    values = dict(seed=2**32 - 1, camera="locked", wind=2, yaw=-20, pitch=10, fov=30)
    manifest["shots"][1]["source"].update(values)
    lake = prompts(Project.model_validate(manifest), "lake")["shots"][0]
    assert values.items() <= lake["controls"].items()


def test_native_length_limit(manifest: dict[str, Any]) -> None:
    _, lake, reveal = manifest["shots"]
    lake["end"] = reveal["start"] = lake["start"] + 3600
    reveal["end"] = reveal["start"] + 24
    Project.model_validate(manifest)
    lake["end"] = reveal["start"] = lake["end"] + 1
    with pytest.raises(ValueError, match="frame range"):
        Project.model_validate(manifest)


@pytest.mark.parametrize(
    "change",
    [
        {"seed": True},
        {"seed": -1},
        {"seed": 2**32},
        {"camera": "pullback"},
        {"wind": float("nan")},
        {"wind": 2.01},
        {"yaw": -20.01},
        {"pitch": 10.01},
        {"fov": 29.99},
        {"fov": 70.01},
        {"args": ["--out", "other"]},
    ],
)
def test_native_manifest_rejected_before_launch(
    manifest: dict[str, Any], change: dict[str, Any]
) -> None:
    manifest["shots"][1]["source"].update(change)
    with pytest.raises(ValueError):
        Project.model_validate(manifest)
