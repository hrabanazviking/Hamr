"""Exercise the JSON entry point and state transitions on tiny local fixtures."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
from PIL import Image

from hamr.movie.__main__ import demo
from hamr.movie.assets import write_json
from hamr.movie.project import Project, read_json, sha256
from hamr.movie.workflow import session

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"
TEMPLATE = EXAMPLES / "lantern-cue.movie.json"
CHARACTER = EXAMPLES / "tsubaki.yaml"
ffmpeg = pytest.mark.skipif(
    not all(shutil.which(s) for s in ("ffmpeg", "ffprobe")), reason="requires FFmpeg"
)


def cli(*args: object, error: str | None = None) -> dict[str, Any]:
    run = subprocess.run(
        [sys.executable, "-m", "hamr.movie", *map(str, args)],
        text=True,
        capture_output=True,
        timeout=90,
    )
    if error is not None:
        assert run.returncode == 1 and error in run.stderr, (run.stdout, run.stderr)
        return {}
    assert run.returncode == 0, run.stderr
    return dict(json.loads(run.stdout))


def test_absolute_samples_and_beat_ownership() -> None:
    raw = read_json(TEMPLATE)
    raw.update(rate=44100, beats=[5511, 5512, 7349, 7350])
    raw["shots"][0]["end"] = raw["shots"][1]["start"] = 3
    p = Project.model_validate(raw)
    a, b = [p.window(s) for s in p.shots]
    assert a["end_sample"] == b["start_sample"] == 5512
    assert b["end_sample"] == 88200
    assert [beat["frame"] for beat in a["beats"]] == [2]
    assert [beat["frame"] for beat in b["beats"]] == [0, 0, 1]
    raw["shots"][1]["end"] = 47
    with pytest.raises(ValueError, match="whole audio sample"):
        Project.model_validate(raw)


@pytest.mark.parametrize(
    "change",
    [
        {"version": 2},
        {"version": True},
        {"fps": "24"},
        {"width": 15},
        {"height": 101},
        {"beats": [-1]},
        {"beats": [96000]},
        {"beats": [0, 0]},
        {"beats": [9000, 1]},
        {"shots": []},
        {"stems": {"master": "copy.wav"}},
        {"provider": "cloud"},
        {"budget": {"max_total_frames": 72, "max_attempts_per_shot": 1, "external_cents": 1}},
    ],
)
def test_reject_unsupported_project(change: dict[str, Any]) -> None:
    with pytest.raises(ValueError):
        Project.model_validate({**read_json(TEMPLATE), **change})


@pytest.mark.parametrize(
    "change",
    [
        {"id": "welcome"},
        {"start": 23},
        {"start": 25},
        {"end": 24},
        {"end": 25},
        {"direction": ""},
        {"source": {"type": "remote"}},
    ],
)
def test_reject_bad_shot(change: dict[str, Any]) -> None:
    data = read_json(TEMPLATE)
    data["shots"][1].update(change)
    with pytest.raises(ValueError):
        Project.model_validate(data)


def test_duplicate_json_keys(tmp_path: Path) -> None:
    path = tmp_path / "bad.json"
    path.write_text('{"shot": {"start": 1, "start": 0}}')
    with pytest.raises(ValueError, match="duplicate key"):
        read_json(path)


def approved(path: Path) -> dict[str, str]:
    return {"path": path.name, "sha256": sha256(path), "approved_by": "art-dept"}


def make_clip(path: Path, pattern: str, count: int = 24) -> dict[str, Any]:
    subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-nostdin",
            "-f",
            "lavfi",
            "-i",
            f"{pattern}=s=96x64:r=24",
            "-frames:v",
            str(count),
            "-c:v",
            "libx264",
            "-threads",
            "1",
            "-qp",
            "0",
            "-pix_fmt",
            "yuv420p",
            str(path),
        ],
        timeout=20,
        check=True,
    )
    return {"type": "import", "origin": "test pattern", "clip": approved(path)}


@pytest.fixture
def project(tmp_path: Path) -> Path:
    folder = tmp_path / "edit 1"
    path = Path(demo(TEMPLATE, folder, CHARACTER)["project"])
    data = read_json(path)
    data.update(width=96, height=64)
    for index, pattern in enumerate(("testsrc", "testsrc2")):
        data["shots"][index]["source"] = make_clip(folder / f"{index}.mov", pattern)
    write_json(path, data)
    return path


@ffmpeg
def test_cli_replacement_and_reuse(project: Path) -> None:
    a, b = cli("render", project)["shots"]
    assert a["status"] == b["status"] == "pending"
    assert a["source"] == b["source"] == "import"
    cli("assemble", project, error="pending")
    cli("handoff", project, "welcome", error="accepted")
    args = [
        "review",
        project,
        "welcome",
        "accept",
        "--candidate",
        a["candidate"],
        "--note",
        "Sequence inspected",
        "--by",
    ]
    cli(*args, " HAMR-LOCAL ", error="independent")
    cli(*args, "reviewer")
    cli(
        "review",
        project,
        "reply",
        "reject",
        "--candidate",
        b["candidate"],
        "--note",
        "Wrong motion",
        "--by",
        "reviewer",
    )
    cli("assemble", project, error="rejected")
    assert cli("render", project)["generated"] == []
    data = read_json(project)
    data["shots"][1]["id"] = "renamed"
    write_json(project, data)
    assert cli("plan", project)["shots"][1]["status"] == "rejected"
    data["shots"][1].update(id="reply", source=make_clip(project.parent / "new.mov", "smptebars"))
    # Replace static bars with a third moving source. Only this job should be charged.
    write_json(project, data)
    source = data["shots"][1]["source"]
    with session(project) as movie, pytest.raises(ValueError, match="Static clip"):
        movie.generate("reply")
    assert source["clip"]["sha256"] == sha256(project.parent / "new.mov")
    data["shots"][1]["source"] = make_clip(project.parent / "take.mov", "mandelbrot")
    write_json(project, data)
    result = cli("render", project, "--shot", "reply")
    assert result["generated"] == ["reply"] and result["attempts"] == 4
    first, replacement = result["shots"]
    assert first["status"] == "accepted" and first["candidate"] == a["candidate"]
    assert replacement["status"] == "pending"
    args = ["review", project, "reply", "accept", "--note", "Good", "--by", "qc", "--candidate"]
    cli(*args, b["candidate"], error="stale")
    cli(*args, replacement["candidate"])
    package = cli("handoff", project, "reply")
    brief = read_json(Path(package["path"]) / "brief.json")
    assert brief["transport"] == "offline" and brief["external_cents"] == 0
    assert sorted(brief["plate_frames"].values()) == [0, 12, 23]
    assert brief["shot"]["source"]["clip"]["path"] == "motion.mov"
    assert cli("handoff", project, "reply")["reused"]
    result = cli("assemble", project)
    assert result["proof"]["samples"] == 96000 and result["proof"]["frames"] == 48
    assert result["candidates"] == [a["candidate"], replacement["candidate"]]
    assert cli("verify", project)["sha256"] == result["sha256"]
    assert cli("assemble", project)["reused"]
    cli(
        "review",
        project,
        "welcome",
        "reject",
        "--candidate",
        a["candidate"],
        "--note",
        "Withdrawn",
        "--by",
        "another-qc",
    )
    cli("verify", project, error="rejected")


@ffmpeg
def test_failed_import_requires_explicit_budgeted_retry(project: Path) -> None:
    data = read_json(project)
    data["budget"].update(max_total_frames=47, max_attempts_per_shot=2)
    data["shots"][1]["source"] = make_clip(project.parent / "short.mov", "testsrc", 23)
    write_json(project, data)
    with session(project) as movie:
        with pytest.raises(ValueError, match="budget"):
            movie.generate(None)
        assert movie.summary()["attempts"] == 0
        with pytest.raises(ValueError, match="Expected 24"):
            movie.generate("reply")
    with session(project) as movie:
        assert movie.summary()["shots"][1]["status"] == "failed"
        with pytest.raises(ValueError, match="--retry"):
            movie.generate("reply")
        with pytest.raises(ValueError, match="budget"):
            movie.generate("reply", retry=True)
    data["budget"]["max_total_frames"] = 72
    write_json(project, data)
    with session(project) as movie:
        with pytest.raises(ValueError, match="Expected 24"):
            movie.generate("reply", retry=True)
        with pytest.raises(ValueError, match="budget"):
            movie.generate("reply", retry=True)
        assert movie.summary()["attempts"] == 2


@ffmpeg
def test_approved_references_pins_and_locks(project: Path) -> None:
    data = read_json(project)
    ref = project.parent / "identity.png"
    Image.new("RGB", (32, 32), "red").save(ref)
    data["shots"][1]["references"] = [approved(ref)]
    write_json(project, data)
    with session(project) as movie:
        with pytest.raises(ValueError, match="busy"), session(project):
            pass
        summary = movie.generate(None)
        a, b = summary["shots"]
        movie.review("reply", b["candidate"], "accept", "tester", "OK")
    Image.new("RGB", (32, 32), "blue").save(ref)
    with pytest.raises(ValueError, match="pinned"), session(project):
        pass
    data["shots"][1]["references"] = [approved(ref)]
    write_json(project, data)
    with session(project) as movie:
        result = movie.generate(None)
        assert result["generated"] == []
        assert result["shots"][0]["candidate"] == a["candidate"]
        assert result["shots"][1]["candidate"] != b["candidate"]
        assert result["shots"][1]["status"] == "pending"
    master = project.parent / "master.wav"
    original = master.read_bytes()
    master.write_bytes(original[:-1] + bytes([original[-1] ^ 1]))
    with pytest.raises(ValueError, match="pinned"), session(project):
        pass
    master.write_bytes(original)
    Path(a["clip"]).unlink()
    with session(project) as movie, pytest.raises(ValueError, match="Missing or changed"):
        movie.generate(None)
    (project.parent / "pulse.wav").unlink()
    with pytest.raises(ValueError, match="Missing file"), session(project):
        pass


@ffmpeg
def test_missing_reference_first_plan_can_resume(project: Path) -> None:
    data = read_json(project)
    ref = project.parent / "outside.png"
    Image.new("RGB", (16, 16), "green").save(ref)
    data["shots"][1]["references"] = [{**approved(ref), "path": "../outside.png"}]
    write_json(project, data)
    with pytest.raises(ValueError, match="non-project"), session(project):
        pass
    data["shots"][1]["references"] = [approved(ref)]
    write_json(project, data)
    with session(project) as movie:
        assert movie.summary()["attempts"] == 0


@ffmpeg
def test_recipe_evidence_handoff_and_review_timecode(project: Path) -> None:
    source = project.parent / "1.mov"
    report = project.parent / "analysis.json"
    write_json(
        report,
        {
            "schema": "hamr.reference_video.v1",
            "source": {"sha256": sha256(source)},
            "measured": {"video": {"time_base": "1/12288"}},
            "shots": [{"id": "s002", "start_pts": 6144, "end_pts": 12288}],
        },
    )
    args: list[object] = ["s002", "--by", "independent", "--note", "Hold framing through the cut."]
    cli("evidence", report, project.parent / "0.mov", *args, error="does not match")
    evidence = cli("evidence", report, source, *args)
    data = read_json(project)
    recipe = read_json(EXAMPLES / "tidegate.movie.json")["shots"][0]["recipe"]
    recipe["evidence"] = [evidence]
    data["shots"][1]["recipe"] = recipe
    write_json(project, data)
    compiled = cli("prompt", project, "--shot", "reply")["shots"][0]
    assert compiled["observations"] == [evidence]
    candidate = cli("render", project, "--shot", "reply")["shots"][1]["candidate"]
    args = [
        "review",
        project,
        "reply",
        "accept",
        "--candidate",
        candidate,
        "--by",
        "qc",
        "--note",
        "Motion holds through the cut",
    ]
    cli(*args, error="--frame")
    cli(*args, "--frame", 24, error="--frame")
    decision = cli(*args, "--frame", 12)
    assert decision["master_sample"] == 72000
    bundle = Path(cli("handoff", project, "reply")["path"])
    brief = read_json(bundle / "brief.json")
    assert brief["prompt"] == compiled["prompt"]
    assert brief["compiled"]["observations"] == [evidence]
    assert brief["review"] == decision
    edit = data["shots"][1]["recipe"]
    edit["palette"] = "teal"
    write_json(project, data)
    changed = cli("render", project, "--shot", "reply")
    assert changed["generated"] == []
    assert changed["shots"][1]["candidate"] != candidate
    assert changed["shots"][1]["status"] == "pending"
    cli("handoff", project, "reply", error="accepted")
