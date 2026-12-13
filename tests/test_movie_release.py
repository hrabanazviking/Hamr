"""Protocol fixtures use synthetic test patterns only. No artistic conclusions."""

from __future__ import annotations

import math
import wave
from copy import deepcopy
from pathlib import Path
from typing import Any

import pytest
from PIL import Image
from test_movie_workflow import approved, cli, ffmpeg, make_clip
from test_movie_workflow import project as project

from hamr.movie.assets import write_json
from hamr.movie.project import Project, read_json, sha256
from hamr.movie.release import Review, rehearse, validate
from hamr.movie.workflow import session

pytestmark = ffmpeg


def stage(path: Path, data: dict[str, Any]) -> dict[str, Any]:
    write_json(path, {**data, "profile": "release"})
    with session(path) as movie:
        for shot in movie.generate(None)["shots"]:
            if shot["status"] == "pending":
                movie.review(
                    shot["id"], shot["candidate"], "accept", "fixture-qc", "Test pattern", 0
                )
        return rehearse(movie)


def example_form(screening: dict[str, Any]) -> dict[str, Any]:
    # Simulate a report on disposable fixture pixels and tones only.
    raw: dict[str, Any] = deepcopy(screening["draft"])
    raw.update(decision="APPROVE", reviewer="fixture-playback")
    for shot in raw["shots"]:
        shot.update(reviewed_video=True, reviewed_audio=True)
        if "identity" in shot:
            shot["identity"].update(
                reviewer="fixture-identity", matched=True, observation="Fixture comparison only"
            )
        for item in shot["evidence"]:
            item.update(observation=f"Fixture observation for {shot['shot_id']} {item['check']}")
            if item["check"].startswith("flag_"):
                item.update(disposition="cleared")
    return raw


def finding(level: str) -> dict[str, str]:
    return {
        "severity": level,
        "status": "open",
        "evidence": "video",
        "observation": "Leading stripe unexpectedly jumps at cut",
        "cause_hypothesis": "Possible frame offset",
        "fix": "Check the source range against the start cue",
        "verification": "Step through the cut one frame at a time",
    }


def test_cli_release_and_rejection_history(project: Path) -> None:
    data = read_json(project)
    stage(project, data)
    screening = cli("rehearse", project)
    assert screening["cut"]["reused"]
    assert read_json(Path(screening["template"])) == screening["draft"]
    assert screening["draft"]["decision"] == "NOT_REVIEWED"
    assert screening["diagnostics"]["audio"]["decoded_samples"] == 96000
    cli("assemble", project, error="Independent release review required")
    assert not list((Path(screening["template"]).parent.parent / "releases").iterdir())
    report = project.parent / "example.json"
    form = example_form(screening)
    write_json(report, form)
    first = cli("assemble", project, "--review", report)
    assert first["profile"] == "release"
    assert first["sha256"] == sha256(Path(screening["cut"]["path"]))
    assert Path(first["path"]).parent.name == "releases"
    assert cli("verify", project)["review_sha256"] == first["review_sha256"]
    issue = finding("P1")
    form["shots"][0]["findings"] = [issue]
    write_json(report, form)
    cli("assemble", project, "--review", report, error="Unresolved P1")
    cli("verify", project, error="Unresolved P1")
    write_json(report, example_form(screening))
    cli("assemble", project, "--review", report, error="earlier review")
    issue.update(status="resolved", verification="Source and cut both start on the blue stripe")
    write_json(report, form)
    assert cli("assemble", project, "--review", report)["reused"]
    Path(first["path"]).write_bytes(b"changed fixture")
    cli("verify", project, error="Missing or changed file")


def test_changed_brief_same_pixels_stale_review_and_reuse(project: Path) -> None:
    data = read_json(project)
    first = stage(project, data)
    form = example_form(first)
    report = project.parent / "earlier.json"
    write_json(report, form)
    cli("assemble", project, "--review", report)
    data["shots"][0]["direction"] = "Check the yellow bar before the cut"
    second = stage(project, data)
    assert first["cut"]["sha256"] == second["cut"]["sha256"]
    assert first["draft"]["shots"][0]["candidate"] != second["draft"]["shots"][0]["candidate"]
    assert first["draft"]["shots"][1] == second["draft"]["shots"][1]
    assert cli("plan", project)["attempts"] == 2
    cli("assemble", project, "--review", report, error="Stale screening")
    cli("verify", project, error="Independent release review required")
    data["shots"][0]["source"] = make_clip(project.parent / "new.mov", "mandelbrot")
    write_json(project, {**data, "profile": "release"})
    changed = cli("render", project)
    assert changed["generated"] == ["welcome"]
    assert changed["shots"][1]["status"] == "accepted"
    cli("assemble", project, "--review", report, error="pending")


@pytest.fixture(scope="module")
def screening(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Any]:
    from test_movie_workflow import CHARACTER, TEMPLATE

    from hamr.movie.__main__ import demo

    directory = tmp_path_factory.mktemp("release") / "test"
    path = Path(demo(TEMPLATE, directory, CHARACTER)["project"])
    data = read_json(path)
    data.update(width=96, height=64)
    for index, pattern in enumerate(("testsrc", "testsrc2")):
        data["shots"][index]["source"] = make_clip(directory / f"{index}.mov", pattern)
    return stage(path, data)


@pytest.mark.parametrize(
    ("fault", "reason"),
    [
        ("reviewer", "independent reviewer"),
        ("role", "role"),
        ("version", "version"),
        ("missing", "every shot"),
        ("duplicate", "duplicate shot"),
        ("score", "score"),
        ("unreviewed", "Unreviewed"),
        ("reject", "approval"),
        ("video", "playback"),
        ("audio", "listen"),
        ("forged_silence", "listen"),
        ("candidate", "candidate"),
        ("start", "start_frame"),
        ("end", "end_frame_exclusive"),
        ("bad_hash", "digest"),
        ("empty", "observation"),
        ("pass", "Describe"),
        ("missing_check", "Missing required"),
        ("copied", "duplicate evidence"),
        ("repeat", "duplicate evidence"),
        ("off_range", "range"),
        ("zero_range", "range"),
        ("P0", "Unresolved P0"),
        ("P1", "Unresolved P1"),
        ("bad_link", "timed evidence"),
    ],
)
def test_invalid_reports(screening: dict[str, Any], fault: str, reason: str) -> None:
    raw = example_form(screening)
    shot = raw["shots"][1]
    checks = shot["evidence"]
    if fault == "reviewer":
        raw.update(reviewer=" HAMR-LOCAL ")
    elif fault == "role":
        raw.update(role="producer")
    elif fault == "version":
        raw.update(version=True)
    elif fault == "missing":
        raw["shots"].pop()
    elif fault == "duplicate":
        raw["shots"][1] = raw["shots"][0]
    elif fault == "score":
        raw.update(score=99)
    elif fault == "unreviewed":
        raw.update(unreviewed_requirements=["eye contact"])
    elif fault == "reject":
        raw.update(decision="REJECT")
    elif fault == "video":
        shot.update(reviewed_video=False)
    elif fault in ("audio", "forged_silence"):
        shot.update(reviewed_audio=False)
        if fault == "forged_silence":
            shot.update(silence_justification="Actually audible")
    elif fault == "candidate":
        shot.update(candidate="0" * 64)
    elif fault == "start":
        shot.update(start_frame=0)
    elif fault == "end":
        shot.update(end_frame_exclusive=24)
    elif fault == "bad_hash":
        checks[0].update(artifact_sha256="a" * 64)
    elif fault in ("empty", "pass"):
        checks[0].update(observation="   " if fault == "empty" else "Pass")
    elif fault == "missing_check":
        checks.pop()
    elif fault == "copied":
        checks[1]["observation"] = checks[0]["observation"].upper()
    elif fault == "repeat":
        checks.append(checks[0])
    elif fault == "off_range":
        checks[0]["start_frame"] = 23
    elif fault == "zero_range":
        checks[0]["end_frame_exclusive"] = 24
    elif fault in ("P0", "P1"):
        shot["findings"] = [finding(fault)]
    elif fault == "bad_link":
        shot["findings"] = [{**finding("P2"), "evidence": "unknown"}]
    with pytest.raises(ValueError, match=reason):
        validate(Review.model_validate(raw), screening, "hamr-local")


def test_dark_still_silent_with_justified_hold(project: Path) -> None:
    data = read_json(project)
    shot = data["shots"][0]
    shot["source"] = make_clip(project.parent / "hold.mov", "color")
    shot["intentional_exceptions"] = {
        "black": "Fade up from black",
        "freeze": "Hold before the cue",
        "silence": "Wait for the cue",
    }
    with wave.open(str(project.parent / "master.wav"), "wb") as stream:
        stream.setparams((1, 2, 48000, 96000, "NONE", "not compressed"))
        stream.writeframes(bytes(96000) + b"\x01\x20" * 48000)
    screen = stage(project, data)
    flags = screen["diagnostics"]["flags"]
    assert {"freeze", "black", "silence"} <= {flag["kind"] for flag in flags}
    raw = example_form(screen)
    row = raw["shots"][0]
    row["reviewed_audio"] = False
    with pytest.raises(ValueError, match="listen"):
        validate(Review.model_validate(raw), screen, data["producer"])
    row["silence_justification"] = "The whole first second is digital silence in the brief"
    for check in row["evidence"]:
        if check["check"].startswith("flag_"):
            check.update(disposition="intentional")
    review = Review.model_validate(raw)
    validate(review, screen, data["producer"])
    altered = deepcopy(screen)
    del altered["instructions"]["welcome"]["exceptions"]["black"]
    with pytest.raises(ValueError, match="Inspect black"):
        validate(review, altered, data["producer"])
    altered = deepcopy(screen)
    del altered["instructions"]["welcome"]["exceptions"]["freeze"]
    with pytest.raises(ValueError, match="full hold"):
        validate(review, altered, data["producer"])
    form = project.parent / "intent.json"
    write_json(form, raw)
    assert cli("assemble", project, "--review", form)["sha256"] == screen["cut"]["sha256"]


def add_controls(directory: Path, shot: dict[str, Any]) -> None:
    controls = {}
    for i, capture in enumerate(cli("checklist", "portrait_motion")["captures"]):
        key = capture["check"]
        image = directory / (key + ".png")
        Image.new("RGB", (96, 64), color=(i * 30, 30, 40)).save(image)
        controls[key] = approved(image)
    shot["portrait_controls"] = controls
    shot["rebuild"] = {"alternate": "lighting"}
    for key in ("baseline", "rebuilt"):
        scene = directory / (key + ".blend")
        # Inert stand-ins test pinning only. They are never opened in Blender.
        scene.write_bytes(b"BLENDER-v400 fixture-only " + key.encode())
        shot["rebuild"][key] = approved(scene)


def test_portrait_rebuild_evidence_and_dependency_changes(project: Path) -> None:
    from test_movie_workflow import EXAMPLES

    data = read_json(project)
    shot = data["shots"][0]
    shot["recipe"] = read_json(EXAMPLES / "tidegate.movie.json")["shots"][0]["recipe"]
    missing = stage(project, data)
    with pytest.raises(ValueError, match="requires portrait_controls"):
        validate(Review.model_validate(example_form(missing)), missing, data["producer"])
    add_controls(project.parent, shot)
    screen = stage(project, data)
    assert len(screen["draft"]["shots"][0]["evidence"]) == 18
    assert screen["cut"]["sha256"] == missing["cut"]["sha256"]
    assert cli("plan", project)["attempts"] == 2
    valid = example_form(screen)
    validate(Review.model_validate(valid), screen, data["producer"])
    for change, error in [
        ({"reviewer": "fixture-playback"}, "independent"),
        ({"reviewer": "HAMR-local"}, "independent"),
        ({"matched": False}, "verification"),
        ({"candidate": "c" * 64}, "Stale"),
        ({"rebuilt_sha256": "d" * 64}, "Stale"),
        ({"spec_sha256": "b" * 64}, "Stale"),
        ({"baseline_sha256": "a" * 64}, "Stale"),
        ({"alternate": "scale"}, "Stale"),
    ]:
        form = deepcopy(valid)
        form["shots"][0]["identity"].update(change)
        with pytest.raises(ValueError, match=error):
            validate(Review.model_validate(form), screen, data["producer"])
    form = deepcopy(valid)
    form["shots"][0].pop("identity")
    with pytest.raises(ValueError, match="verification"):
        validate(Review.model_validate(form), screen, data["producer"])
    for check in ("blink_attachment", "turn", "makeup", "directional_sheen", "hair_silhouette"):
        form = deepcopy(valid)
        witness = next(x for x in form["shots"][0]["evidence"] if x["check"] == check)
        witness["end_frame_exclusive"] = 2 if check == "blink_attachment" else 1
        with pytest.raises(ValueError, match="motion evidence"):
            validate(Review.model_validate(form), screen, data["producer"])
    report = project.parent / "portrait-fixture.json"
    write_json(report, valid)
    assert cli("assemble", project, "--review", report)["profile"] == "release"
    package = cli("handoff", project, "welcome")
    root = Path(package["path"])
    brief = read_json(root / "brief.json")["shot"]
    assert sha256(root / "rebuilt.blend") == shot["rebuild"]["rebuilt"]["sha256"]
    for control in brief["portrait_controls"].values():
        assert sha256(root / control["path"]) == control["sha256"]

    # A later rebuild invalidates this candidate only, even with identical pixels.
    scene = project.parent / "rebuilt.blend"
    scene.write_bytes(b"BLENDER-v400 changed fixture")
    cli("verify", project, error="Changed pinned input")
    shot["rebuild"]["rebuilt"] = approved(scene)
    changed = stage(project, data)
    assert changed["draft"]["shots"][1] == screen["draft"]["shots"][1]
    assert changed["draft"]["shots"][0]["candidate"] != screen["draft"]["shots"][0]["candidate"]
    assert cli("plan", project)["attempts"] == 2
    cli("assemble", project, "--review", report, error="Stale screening")


def test_portrait_invalid_controls(project: Path) -> None:
    data = read_json(project)
    shot = data["shots"][0]
    add_controls(project.parent, shot)
    controls = shot["portrait_controls"]
    rebuild = shot.pop("rebuild")
    with pytest.raises(ValueError, match="both"):
        Project.model_validate(data)
    shot["rebuild"] = rebuild
    ref = controls.pop("alternate")
    with pytest.raises(ValueError, match="six distinct"):
        Project.model_validate(data)
    controls["alternate"] = controls["quarter_finish"]
    with pytest.raises(ValueError, match="six distinct"):
        Project.model_validate(data)
    controls["alternate"] = ref
    old = rebuild["rebuilt"]
    rebuild["rebuilt"] = rebuild["baseline"]
    write_json(project, data)
    cli("plan", project, error="separate original and rebuilt")
    rebuild["rebuilt"] = old
    image = project.parent / "front_matte.png"
    Image.new("RGB", (60, 60)).save(image)
    controls["front_matte"] = approved(image)
    write_json(project, data)
    cli("plan", project, error="mismatched control dimensions")


def with_nine_views(project: Path) -> dict[str, Any]:
    data = read_json(project)
    shot = data["shots"][0]
    add_controls(project.parent, shot)
    rebuild = shot["rebuild"]
    recipe = cli("checklist", "portrait_motion")
    views = recipe["optional_nine_view"]["nine_view"]
    for i, row in enumerate(views):
        path = project.parent / f"orbit-{i}.png"
        Image.new("RGB", (64, 64), color=(10 * i, 100, 90)).save(path)
        row.update(
            scene_sha256=rebuild["rebuilt"]["sha256"],
            image=approved(path),
            ortho_scale=1.45,
            distance=3.2,
            target=[0, 0, 1.6],
        )
    rebuild["nine_view"] = views
    return data


def test_nine_view_declarations_and_decoded_duplicates(project: Path) -> None:
    data = with_nine_views(project)
    Project.model_validate(data)
    for fault, reason in [
        ("missing", "overhead"),
        ("duplicate", "overhead"),
        ("tilt", "overhead"),
        ("reused", "overhead"),
        ("camera", "geometry"),
        ("scene", "pinned rebuilt"),
        ("origin", "geometry"),
        ("projection", "orthographic"),
    ]:
        altered = deepcopy(data)
        views = altered["shots"][0]["rebuild"]["nine_view"]
        if fault == "missing":
            views.pop(0)
        elif fault == "duplicate":
            views[2]["azimuth_degrees"] = 45
        elif fault == "tilt":
            views[-1]["elevation_degrees"] = 89
        elif fault == "reused":
            views[5]["image"] = views[2]["image"]
        elif fault == "camera":
            views[3]["ortho_scale"] = 1.47
        elif fault == "scene":
            views[1]["scene_sha256"] = "9" * 64
        elif fault == "origin":
            views[0]["target"][2] = 1.62
        elif fault == "projection":
            views[4]["projection"] = "perspective"
        with pytest.raises(ValueError, match=reason):
            Project.model_validate(altered)

    # A PNG with a different file hash can still contain the same image.
    views = data["shots"][0]["rebuild"]["nine_view"]
    duplicate = project.parent / "repixel.png"
    with Image.open(project.parent / "orbit-3.png") as img:
        img.save(duplicate, compress_level=0)
    views[4]["image"] = approved(duplicate)
    assert views[4]["image"]["sha256"] != views[3]["image"]["sha256"]
    write_json(project, data)
    cli("plan", project, error="Repeated image pixels")


def test_nine_views_cannot_replace_blink_turn_or_artistic_review(project: Path) -> None:
    data = with_nine_views(project)
    screen = stage(project, data)
    raw = example_form(screen)
    row = raw["shots"][0]
    images = [w for w in row["evidence"] if w["check"].startswith("view_")]
    assert {w["check"] for w in images} == {
        *(f"view_{n:03}" for n in range(0, 360, 45)),
        "view_overhead",
    }
    validate(Review.model_validate(raw), screen, data["producer"])
    for missing in ("view_045", "view_overhead", "turn", "blink_attachment", "final_framing"):
        incomplete = deepcopy(raw)
        partial = incomplete["shots"][0]
        partial["evidence"] = [w for w in row["evidence"] if w["check"] != missing]
        with pytest.raises(ValueError, match="Missing required"):
            validate(Review.model_validate(incomplete), screen, data["producer"])
    incomplete = deepcopy(raw)
    incomplete["shots"][0]["evidence"].append(images[1])
    with pytest.raises(ValueError, match="duplicate"):
        validate(Review.model_validate(incomplete), screen, data["producer"])
    row["reviewed_video"] = False
    with pytest.raises(ValueError, match="playback"):
        validate(Review.model_validate(raw), screen, data["producer"])
    hold = data["shots"][0]
    hold["source"] = make_clip(project.parent / "sheet.mov", "smptebars")
    hold["intentional_exceptions"] = {"freeze": "Deliberate static reference sheet"}
    static = stage(project, data)
    assert static["instructions"]["welcome"]["full_hold"]
    report = project.parent / "sheet-review.json"
    write_json(report, example_form(static))
    cli("assemble", project, "--review", report, error="static portrait")
    assert not list((Path(static["template"]).parent.parent / "releases").iterdir())


def test_portrait_orbit_adapter(project: Path) -> None:
    data = with_nine_views(project)
    rebuild = data["shots"][0]["rebuild"]
    root = project.parent
    report = root / "cameras.json"
    views: dict[str, Any] = {}
    for i, row in enumerate(rebuild.pop("nine_view")):
        angle = row["azimuth_degrees"]
        name = "overhead" if i == 8 else f"az{angle:03}"
        (root / row["image"]["path"]).rename(root / (name + ".png"))
        c, s = math.cos(math.radians(angle)), math.sin(math.radians(angle))
        x, y = -4 * s, -4 * c
        matrix: list[list[float]] = (
            [[1, 0, 0, 0], [0, 1, 0, 0], [0, 0, 1, 5.6], [0, 0, 0, 1]]
            if i == 8
            else [[c, 0, -s, x], [-s, 0, -c, y], [0, 1, 0, 1.6], [0, 0, 0, 1]]
        )
        views[name] = {
            "aim": [0, 0, 1.6],
            "angle": None if i == 8 else angle,
            "position": [v[3] for v in matrix[:3]],
            "scale": 0.4,
            "camera_matrix": matrix,
        }
    views["roots"] = {"angle": None}
    cameras = {"source_sha256": rebuild["rebuilt"]["sha256"], "size": 64, "views": views}
    write_json(report, cameras)
    args = ("nine-view", root, report.name, "rebuilt.blend")
    derived = cli(*args)
    assert len(derived["nine_view"]) == 9
    assert derived["camera_report"]["approved_by"] == ""
    assert derived["nine_view"][-1]["image"]["path"] == "overhead.png"
    assert derived["nine_view"][2]["azimuth_degrees"] == 90
    for asset in [
        derived["rebuilt"],
        derived["camera_report"],
        *(v["image"] for v in derived["nine_view"]),
    ]:
        assert asset["approved_by"] == ""
        asset["approved_by"] = "fixture owner"
    rebuild.update(derived)
    write_json(project, data)
    assert cli("plan", project)["attempts"] == 0
    rebuild["nine_view"][0]["image"], rebuild["nine_view"][1]["image"] = (
        rebuild["nine_view"][1]["image"],
        rebuild["nine_view"][0]["image"],
    )
    write_json(project, data)
    cli("plan", project, error="differs from camera report")
    cli(*args[:-1], "baseline.blend", error="different saved scene")
    views["overhead"]["camera_matrix"][0][0] = -1
    write_json(report, cameras)
    cli(*args, error="incorrect orbit camera transform")
    del views["az225"]
    write_json(report, cameras)
    cli(*args, error="Missing orbit views")
