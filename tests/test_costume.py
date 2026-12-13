"""Contract, dispatch, replay and physical veto tests for the reference costume route."""

import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from PIL import Image

from hamr.costume.analysis import Result, Review, judge
from hamr.costume.route import STEPS, SUBTYPES, plan
from hamr.costume.schema import Brief, load

ROOT = Path(__file__).resolve().parents[1]
BRIEF = ROOT / "examples/costume/brief.json"
SKILLS = ROOT / ".agents/skills"


def test_spec_and_cards_agree():
    spec, pin, sizes = load(BRIEF)
    assert pin == hashlib.sha256(BRIEF.read_bytes()).hexdigest()
    assert sizes == {"fit": [192, 192], "holdout": [192, 192]}
    assert spec.panels[0].length(1) == pytest.approx(600)
    assert spec.panels[0].length(0) > 259.8
    skill = SKILLS / "astrally-reference-costume"
    for name, model in [
        ("costume-manifest", Brief),
        ("validation-report", Result),
        ("review", Review),
    ]:
        schema = skill / "schemas" / (name + ".schema.json")
        assert json.loads(schema.read_text()) == model.model_json_schema()
    assert "astrally-reference-costume" in (SKILLS / "astrally-cg-production/SKILL.md").read_text()
    covered = set()
    for category, (route, variants) in SUBTYPES.items():
        for subtype in variants:
            raw = spec.model_dump()
            if category != "body":
                raw["parts"][2].update(category=category, subtype=subtype)
            else:
                raw["parts"][0]["subtype"] = subtype
            steps = plan(Brief.model_validate(raw), pin)["stages"]
            prior = set()
            for stage in steps:
                assert set(stage["needs"]) <= prior
                file = SKILLS / stage["skill"]
                assert file.is_file() and file.name in (skill / "SKILL.md").read_text()
                prior.add(stage["step"])
            assert route in prior
            covered.update(prior)
    assert covered == set(STEPS) - {"structure"} and len(covered) == 12
    raw = spec.model_dump()
    raw["parts"][3]["construction"] = dict(boundaries=0, rationale="Individual solid studs")
    raw["views"][0]["sections"] = [
        dict(id="stud", owner="buttons", x=122, y=61, under="flap", min_thickness_mm=1)
    ]
    order = plan(Brief.model_validate(raw), pin)["stages"]
    structure = next(step for step in order if step["step"] == "structure")
    assert structure["parts"] == ["flap", "buttons"]
    assert (SKILLS / structure["skill"]).is_file()
    assert "structure" in next(s for s in order if s["step"] == "surface")["needs"]
    raw["views"][0]["sections"][0]["absent"] = ["flap"]
    with pytest.raises(ValueError, match="conflicting stack"):
        Brief.model_validate(raw)
    raw["views"][0]["sections"][0]["absent"] = []
    raw["parts"][3]["construction"]["boundaries"] = 1
    with pytest.raises(ValueError, match="closed shell"):
        Brief.model_validate(raw)


@pytest.mark.parametrize(
    ("path", "value", "reason"),
    [
        (["parts", 2, "subtype"], "boot", "unsupported category"),
        (["parts", 2, "side"], "port", "Input should be"),
        (["parts", 2, "binding"], "fixed", "rigid hardware"),
        (["parts", 3, "count"], 1, "count must equal"),
        (["parts", 3, "anchors"], {}, "bind each"),
        (["views", 0, "observations", "buttons", "state"], "hidden", "hidden landmark"),
        (["views", 0, "crossings", 0, "front"], "waistcoat", "wrong layer"),
        (["seams"], [], "unpaired"),
        (["seams", 0, "orientation"], "same", "opposed"),
        (["panels", 1, "edges", 3, "start", 1], 690, "incompatible stitch"),
        (["panels", 0, "grain"], [0, 0], "missing grain"),
        (["views", 0, "camera", "projection"], "perspective", "choose ortho"),
        (["parts", 1, "code"], "pass", "Extra inputs"),
    ],
)
def test_bad_brief(path, value, reason):
    raw = json.loads(BRIEF.read_bytes())
    dest = raw
    for key in path[:-1]:
        dest = dest[key]
    dest[path[-1]] = value
    with pytest.raises(ValueError, match=reason):
        Brief.model_validate(raw)


def test_reference_integrity(tmp_path):
    src = tmp_path / "copy"
    shutil.copytree(BRIEF.parent, src)
    manifest = src / BRIEF.name
    raw = json.loads(manifest.read_bytes())
    raw["views"][1]["mask"] = raw["views"][0]["mask"]
    with pytest.raises(ValueError, match="holdout"):
        Brief.model_validate(raw)
    (src / "fit-ref.png").write_bytes(b"changed")
    with pytest.raises(ValueError, match="Reference changed"):
        load(manifest)


def test_release_vetoes(tmp_path):
    spec, pin, _ = load(BRIEF)
    decision = dict(result="accept", observation="Test data only")
    record = dict(
        reviewer="test fixture",
        evidence=pin,
        views=["fit", "holdout"],
        frames=spec.poses,
        parts={p.id: decision.copy() for p in spec.parts},
        art=decision,
        motion=decision,
    )

    def evaluate(status="awaiting_independent_review"):
        path = tmp_path / "review.json"
        path.write_text(json.dumps(record))
        return judge(path, spec, pin, SimpleNamespace(status=status))["release"]

    assert evaluate()
    for stage in ("repair", "limited", "fit_only"):
        assert not evaluate(stage)
    record["parts"]["flap"]["result"] = "revise"
    assert not evaluate()
    record["reviewer"] = spec.producer.lower()
    with pytest.raises(ValueError, match="independent reviewer"):
        evaluate()
    record["reviewer"] = "test fixture"
    record["frames"] = [1, 9]
    with pytest.raises(ValueError, match="all parts"):
        evaluate()
    record["evidence"] = "0" * 64
    with pytest.raises(ValueError, match="stale"):
        evaluate()


@pytest.mark.blender
def test_actual_saved_scenes(tmp_path):
    root = tmp_path / "fixtures"
    subprocess.run(
        [sys.executable, str(ROOT / "tools/costume_fixture.py"), str(root)],
        cwd=tmp_path,
        check=True,
        timeout=90,
    )

    def call(kind, *args, expected=0):
        cli = os.environ.get("ASTRALLY_CLI", "astrally")
        proc = subprocess.run(
            [cli, "costume", *args], cwd=root / kind, text=True, capture_output=True, timeout=90
        )
        assert proc.returncode == expected, (proc.stdout, proc.stderr)
        return json.loads(proc.stdout)

    for kind in ("belt", "vest"):
        pin = call(kind, "validate", "brief.json")["pin"]

        def args(scene, pin=pin):
            return [
                "brief.json",
                "--scene",
                scene + ".blend",
                "--out",
                "run-" + scene,
                "--pin",
                pin,
            ]

        r = call(kind, "capture", *args("design"), "--stage", "audit")
        assert r["status"] == "awaiting_independent_review" and not r["release"]
        verify = ["verify", *args("design"), "--receipt", r["receipt"]]
        assert call(kind, *verify) == r
        (root / kind / "run-design/fit-beauty.png").write_bytes(b"stale")
        assert not call(kind, *verify, expected=2)["release"]
        if kind == "vest":
            for scene, gate in [
                ("omitted", "count"),
                ("behind", "order"),
                ("split", "seam"),
                ("penetrated", "layer_collision"),
                ("skin", "skin_collision"),
                ("swapped", "side"),
                ("vanish", "count"),
                ("distorted", "rigid"),
                ("camera", "camera"),
            ]:
                bad = call(kind, "capture", *args(scene), expected=1)
                assert bad["status"] == "repair"
                assert gate in {i["gate"] for i in bad["repair"]}
                if scene == "vanish":
                    assert [i["at"] for i in bad["repair"] if i["gate"] == gate] == ["5"]


@pytest.mark.blender
def test_front_view_alone_is_insufficient(tmp_path):
    folder = tmp_path / "sections"
    subprocess.run(
        [sys.executable, str(ROOT / "tools/costume_structure_fixture.py"), str(folder)],
        check=True,
        cwd=tmp_path,
        timeout=90,
    )
    _, pin, _ = load(folder / "brief.json")

    def capture(asset, stage, gate=None):
        name = asset + "-" + stage
        proc = subprocess.run(
            [
                os.environ.get("ASTRALLY_CLI", "astrally"),
                "costume",
                "capture",
                "brief.json",
                "--scene",
                asset + ".blend",
                "--stage",
                stage,
                "--pin",
                pin,
                "--out",
                name,
            ],
            cwd=folder,
            capture_output=True,
            text=True,
            timeout=90,
        )
        assert proc.returncode == int(gate is not None), (proc.stdout, proc.stderr)
        r = json.loads(proc.stdout)
        assert (folder / name / "fit-clay.png").is_file()
        if gate:
            assert gate in {fault["gate"] for fault in r["repair"]}
        else:
            assert not r["repair"]
        with Image.open(folder / name / "fit-ids.png") as img:
            return img.convert("RGB").tobytes()

    ids = capture("design", "audit")
    assert capture("paper", "fit", "thickness") == ids
    assert capture("flat", "fit", "relief") == ids
    capture("sheet", "fit", "construction")
    capture("filled", "fit", "opening")
    capture("collision", "fit", "layer_collision")
    capture("changed-lens", "fit")
    capture("changed-lens", "audit", "camera")
