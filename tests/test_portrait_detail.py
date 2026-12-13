"""Typed asymmetric fitting, guardrails and the saved Blender result."""

import json
import os
import subprocess
import sys
from copy import deepcopy
from pathlib import Path

import numpy as np
import pytest
import yaml

from hamr import Spec
from hamr.blender_bridge.runner import run_inline_script
from hamr.scripts.portrait_features import configure, lids
from hamr.scripts.portrait_hair import design

ROOT = Path(__file__).resolve().parents[1]
PRESET = ROOT / "examples/portrait-detail.yaml"
SOURCE = yaml.safe_load(PRESET.read_text())


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("eye_fit.middle", {}),
        ("eye_fit.right.upper", [1, 1]),
        ("eye_fit.left.lower", [1, 1, 0.1, 1, 1]),
        ("eye_fit.left.width", False),
        ("eye_fit.left.iris_x", 0.36),
        ("eye_fit.left.iris_height", float("nan")),
        ("eye_fit.left.pupil_width", 1),
        ("eye_fit.left.rim", 0),
        ("eye_fit.left.facets", 2),
        ("eye_fit.left.glints", [[0.8, 0.7, 0.12, 0.11]]),
        ("eye_fit.left.glints", [[0.2, 0, 0.12, 0.11]] * 5),
        ("eye_fit.left.clusters", [[0.8, 0.4, 0.1, 0.5, 0.4], [0.2, 0.3, 0.1, 0.3, 0.2]]),
        ("eye_fit.left.script", "import bpy"),
        ("cut.lock_fit.Tail -1/8", {}),
        ("cut.lock_fit.Arc 3.offsets", [[0, 0.1, 0, 0, 1]]),
        ("cut.lock_fit.Arc 3.offsets", [[0.4, 0.2, 0, 0, 1], [0.4, 0.3, 0, 0, 0.9]]),
        ("cut.lock_fit.Arc 3.offsets", [[1, 7, 0, 0, 1]]),
        ("cut.lock_fit.Arc 3.layer", 3),
        ("cut.lock_fit.Arc 3.ridge", -2),
        ("cut.lock_fit.Arc 3.crest", float("inf")),
        ("cut.stroke_contrast", 1.1),
        ("cut.ribbon_light", False),
    ],
)
def test_bad_fit(key, value):
    raw = deepcopy(SOURCE)
    target = raw["portrait"]
    parts = key.split(".")
    for tok in parts[:-1]:
        target = target[tok]
    target[parts[-1]] = value
    with pytest.raises(ValueError, match="portrait"):
        Spec.from_dict(raw)


def test_lids_and_anchored_locks(tmp_path):
    from types import SimpleNamespace

    for file in ("portrait-detail", "portrait-copper"):
        full = Spec.from_yaml(ROOT / f"examples/{file}.yaml")
        raw = full.to_dict()
        assert Spec.from_yaml(full.to_yaml(tmp_path / "full.yaml")).to_dict() == raw
        surface = SimpleNamespace(eye_size=raw["face"]["eyes"]["size"], groom=None)
        configure(surface, raw)
        t = np.linspace(-1, 1, 105)
        for side in ("left", "right"):
            a, b = lids(surface, t, side)
            assert np.all(a[1:-1] > b[1:-1]) and a[0] == b[0] and a[-1] == b[-1]
        cut = raw["portrait"]["cut"]
        locks = design(raw["hair"], cut)
        base = design(raw["hair"], dict(cut, lock_fit={}))
        assert {x.name for x, y in zip(locks, base, strict=True) if x != y} == set(cut["lock_fit"])
        assert all(x.path[0] == y.path[0] for x, y in zip(locks, base, strict=True))
    wrong = deepcopy(SOURCE)
    wrong["hair"]["style"] = "bob"
    with pytest.raises(ValueError, match="Tail"):
        Spec.from_dict(wrong)
    wrong = deepcopy(SOURCE)
    wrong["hair"]["length"] = "custom"
    with pytest.raises(ValueError, match="hair.length"):
        Spec.from_dict(wrong)
    wrong = deepcopy(SOURCE)
    wrong["hair"]["finish"] = "standard"
    with pytest.raises(ValueError, match="ribbon_light"):
        Spec.from_dict(wrong)


@pytest.mark.blender
def test_cli_local_fit_changes_on_saved_mesh(tmp_path):
    launcher = (
        [os.environ["HAMR_CLI"]] if "HAMR_CLI" in os.environ else [sys.executable, "-m", "hamr.cli"]
    )
    for tag in ("base", "left", "arc", "band"):
        data = deepcopy(SOURCE)
        p = data["portrait"]
        if tag == "left":
            p["eye_fit"]["left"]["iris_width"] = 0.77
        if tag == "arc":
            p["cut"]["lock_fit"]["Arc 3"]["offsets"][-1][1] = 0.49
        if tag == "band":
            p["cut"]["ribbon_light"] = 0.05
        src = tmp_path / f"{tag}.yaml"
        src.write_text(yaml.safe_dump(data))
        subprocess.run(
            [
                *launcher,
                "build",
                str(src),
                "--base",
                "portrait",
                "-f",
                "blend",
                "--keep-temp",
                "-o",
                str(tmp_path / tag),
            ],
            check=True,
            cwd=tmp_path,
            timeout=90,
        )
        cfg = json.loads((tmp_path / tag / ".hamr_keqing_spec.json").read_text())
        assert (
            cfg["portrait"]["eye_fit"]["left"]["iris_width"] == p["eye_fit"]["left"]["iris_width"]
        )
    result = run_inline_script(f"""
import bpy, numpy as np
from pathlib import Path
def inspect(tag):
    bpy.ops.wm.open_mainfile(filepath=str(Path({str(tmp_path)!r})/tag/'keqing.blend'),use_scripts=False)
    actor=bpy.data.objects['Keqing']
    dg=bpy.context.evaluated_depsgraph_get()
    mesh=actor.evaluated_get(dg).data
    pts=np.array([v.co[:] for v in mesh.vertices])
    def part(mat):
        ix=mesh.materials.find(mat)
        subset=set(i for p in mesh.polygons if p.material_index==ix for i in p.vertices)
        return pts[sorted(subset)]
    iris=part('Iris')
    hair=part('Hair')
    mix=mesh.materials['Hair'].node_tree.nodes["Ribbon with strokes"].inputs[1].default_value
    return iris[iris[:,0]<0],iris[iris[:,0]>0],hair,mix
def diff(t):
    return [not np.array_equal(a,b) for a,b in zip(base,inspect(t))]
base=inspect('base')
assert diff('left')==[False,True,False,False]
assert diff('arc')==[False,False,True,False]
assert diff('band')==[False,False,False,True]
print('LOCAL_DETAIL_OK')
""")
    assert result.success and "LOCAL_DETAIL_OK" in result.stdout, result.stdout + result.stderr
