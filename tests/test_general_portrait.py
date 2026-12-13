"""Regression for image instructions through the actual portrait boundary."""

import copy
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

from hamr import Spec
from hamr.blender_bridge.runner import run_inline_script
from hamr.core.portrait_spec import resolve
from hamr.scripts.portrait_hair import design

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "examples/portrait-reference.yaml"
REF = yaml.safe_load(EXAMPLE.read_text())


def test_round_trip_and_evidence(tmp_path):
    for path in (EXAMPLE, ROOT / "examples/portrait-bob.yaml"):
        s = Spec.from_yaml(path)
        assert s.to_dict() == Spec.from_dict(s.to_dict()).to_dict()
        assert Spec.from_yaml(s.to_yaml(tmp_path / "copy.yaml")).to_dict() == s.to_dict()
        assert "back" in s.character.portrait.unknown_views
    assert "portrait" not in Spec.from_dict({}).to_dict()
    data = Spec.from_dict({"name": "Tsubaki"}).to_dict()
    resolve(data, "portrait", "blend")
    assert data["portrait"]["profile"] == "general-v1"
    for path in ("camellia-v2", "moonrelay-flow", "tsubaki", "tsubaki-groom", "moonrelay"):
        assert (
            Spec.from_yaml(ROOT / f"examples/{path}.yaml").character.portrait.profile
            == "tsubaki-v1"
        )


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("portrait.cut.guides.0.points", [[0, 0, 99, 0.1]]),
        ("portrait.cut.guides.0.points.1.1", -50),
        ("portrait.cut.guides.0.points.0.2", 38),
        ("portrait.cut.guides.0.points.1.3", True),
        ("portrait.cut.guides.0.points.3.3", 0.90),
        ("portrait.cut.guides.0.points.1", [3.2, -2.1, 96, 0.2]),
        ("portrait.cut.guides.0.twist_deg", 181),
        ("portrait.cut.guides.0.taper", 0),
        ("portrait.cut.guides.0.side", "near"),
        ("portrait.cut.guides", REF["portrait"]["cut"]["guides"] * 2),
        ("portrait.cut.guides.0.python", "print(1)"),
        ("portrait.profile", "invented"),
        ("portrait.unknown_views", ["front"]),
        ("portrait.references.0.view", "near"),
        ("portrait.makeup.liner_hex", "#xxxxxx"),
        ("portrait.proportions.eye_width", float("nan")),
        ("portrait.proportions.canthus_deg", 46),
        ("portrait.lashes.density", 4),
        ("portrait.lashes.taper", False),
        ("portrait.makeup.shadow", 1.01),
        ("hair.groom.device", "unknown"),
        ("hair.style", "braided"),
        ("face.eyes.shape", []),
        ("face.eyes.eyelid_angle", 3),
        ("face.eyes.size", 0.4),
        ("body.height_cm", True),
        ("clothing.0.accent_hex", "pink"),
        ("instructions", "import bpy"),
        ("export.format", "vrm1"),
    ],
)
def test_bad_data_rejected(key, value):
    d = copy.deepcopy(REF)
    at = d
    for token in key.split(".")[:-1]:
        at = at[int(token) if token.isdigit() else token]
    last = key.split(".")[-1]
    at[int(last) if last.isdigit() else last] = value
    with pytest.raises(ValueError):
        Spec.from_dict(d)


def test_duplicate_yaml_key(tmp_path):
    p = tmp_path / "duplicate.yaml"
    p.write_text("name: Alice\nname: Eve\n")
    with pytest.raises(ValueError, match="Duplicate YAML key"):
        Spec.from_yaml(p)


def test_paths_topology_and_side_controls():
    spec = Spec.from_dict(REF).to_dict()
    cut = spec["portrait"]["cut"]
    hair = spec["hair"]
    both = design(hair, cut)
    assert len([lock for lock in both if lock.name.startswith("Tail ")]) == 8
    left = design(hair, dict(cut, left_length=0.7))
    assert all(x == y for x, y in zip(both, left, strict=True) if x.side < 0)
    assert any(x != y for x, y in zip(both, left, strict=True) if x.side > 0)
    for style in ("bob", "straight", "wavy"):
        locks = design(dict(hair, style=style), cut)
        assert not any(lock.name.startswith("Tail ") for lock in locks)
    for key in ("bob", "twin-tails", "straight"):
        short = design(dict(hair, style=key, length="short"), cut)
        long = design(dict(hair, style=key, length="very-long"), cut)
        assert min(p[2] for x in short for p in x.path) > min(p[2] for x in long for p in x.path)


@pytest.mark.blender
def test_cli_image_recipe_is_not_a_fixed_avatar(tmp_path):
    launcher = (
        [os.environ["HAMR_CLI"]] if "HAMR_CLI" in os.environ else [sys.executable, "-m", "hamr.cli"]
    )
    for tag in ("base", "bob", "jaw", "eye"):
        data = copy.deepcopy(REF)
        if tag == "bob":
            data["hair"]["style"] = "bob"
        if tag == "jaw":
            data["face"]["jaw"] = "square"
        if tag == "eye":
            data["face"]["eyes"]["shape"] = "round"
        data["name"] = "SameName"
        p = tmp_path / (tag + ".yaml")
        p.write_text(yaml.safe_dump(data))
        subprocess.run(
            [
                *launcher,
                "build",
                str(p),
                "--base",
                "portrait",
                "--keep-temp",
                "-o",
                str(tmp_path / tag),
            ],
            cwd=tmp_path,
            check=True,
            timeout=100,
        )
        raw = json.loads((tmp_path / tag / ".hamr_samename_spec.json").read_text())
        assert raw["portrait"]["cut"]["guides"] == data["portrait"]["cut"]["guides"]
    result = run_inline_script(f"""
from pathlib import Path
import bpy, json
data={{}}
for tag in ("base","bob","jaw","eye"):
    bpy.ops.wm.open_mainfile(filepath=str(Path({str(tmp_path)!r})/tag/"samename.blend"),use_scripts=False)
    actor=bpy.data.objects['SameName']
    m=actor.data
    assert m.materials.find("Camellia")==-1
    guides=bpy.data.objects['Swept locks']
    assert guides.parent_bone=='head' and guides.parent==actor.parent
    profiles=json.loads(guides.data['profiles'])
    assert any(p[0].startswith("Tail ") for p in profiles)==(tag!="bob")
    data[tag]=[tuple(v.co) for v in m.vertices]
    assert "Hamr resolved spec.json" in bpy.data.texts
assert data["jaw"]!=data["base"] and data["eye"]!=data["base"]
print("GENERAL_OK")
""")
    assert result.success and "GENERAL_OK" in result.stdout, result.stdout + result.stderr
