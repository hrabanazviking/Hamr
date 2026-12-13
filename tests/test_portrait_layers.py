"""Data-only portrait layers and their actual evaluated Blender result."""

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
from hamr.core.portrait_qa import contour, coverage, crossing, trace_distance
from hamr.scripts.portrait_hair import design

ROOT = Path(__file__).resolve().parents[1]
PRESET = ROOT / "examples/portrait-layers.yaml"
SOURCE = yaml.safe_load(PRESET.read_text())


@pytest.mark.parametrize(
    ("key", "v"),
    [
        ("eye_fit.left.panels.0.name", "../read"),
        ("eye_fit.left.panels.0.name", "Colored pool"),
        ("eye_fit.left.panels.0.role", "script"),
        ("eye_fit.left.panels.0.shadow", 1),
        ("eye_fit.left.panels.0.color", "blue"),
        ("eye_fit.left.panels.0.sections", [[0, 0, 0.5]] * 3),
        ("eye_fit.left.panels.0.sections.1", [-0.8, -0.5, 0.89]),
        ("eye_fit.left.panels.0.sections.1", [-0.6, 0.3, -0.5]),
        ("eye_fit.left.panels.0.sections.1", [-0.6, float("inf"), 0.1]),
        ("eye_fit.right.panels", None),
        ("eye_fit.right.brush", [0.25] * 6),
        ("eye_fit.left.brush", [True] * 7),
        ("eye_fit.left.inner_lift", -0.3),
        ("proportions.neck_follow", 1.4),
        ("eye_fit.right.outer_lift", 0.3),
        ("eye_fit.left.travel", 0.43),
        ("eye_fit.right.pupil_slant", -0.57),
        ("cut.lock_fit.Arc 2.depth", 0.1),
        ("cut.lock_fit.Arc 2.offsets", [[1, 0, 0, 0, 1]]),
        ("cut.lock_fit.Arc 2.path", [[0.1, -0.2, 99, 0.6]]),
        ("cut.lock_fit.Arc 2.path.0", [11, 0, 99, 1]),
        ("cut.lock_fit.Arc 2.path.6", [-2, -4, 92, 1]),
    ],
)
def test_malformed_layers(key, v):
    data = deepcopy(SOURCE)
    val = data["portrait"]
    parts = [int(x) if x.isdigit() else x for x in key.split(".")]
    for p in parts[:-1]:
        val = val[p]
    val[parts[-1]] = v
    with pytest.raises(ValueError, match="portrait"):
        Spec.from_dict(data)


@pytest.mark.parametrize("name", ["portrait-layers", "portrait-layers-copper"])
def test_edits_and_roundtrip(name, tmp_path):
    spec = Spec.from_yaml(ROOT / f"examples/{name}.yaml")
    data = spec.to_dict()
    assert Spec.from_yaml(spec.to_yaml(tmp_path / "copy.yaml")).to_dict() == data
    cut = data["portrait"]["cut"]
    locks = {g.name: g for g in design(data["hair"], cut)}
    for key, fit in cut["lock_fit"].items():
        if fit["path"]:
            lock = locks[key]
            assert lock.depth == fit["depth"]
            for i, (point, target) in enumerate(zip(lock.path, fit["path"], strict=True)):
                actual = np.array(point) * [12.86, 10.48, 13, 12.88] + [0, -0.24, 86, 0]
                u = i / (len(lock.path) - 1)
                actual[1] += fit["layer"] * np.sin(min(1.6 * u, 1) * np.pi / 2) ** 2
                assert np.allclose(actual, target)


def test_visible_edges_and_depth():
    mask = np.zeros((22, 28), bool)
    mask[10:18, 4:25] = True
    trace = [[[4.5, 10.5], [24.5, 10.5]]]
    assert trace_distance(trace, contour(mask))["mean"] == 0
    assert coverage(mask, [(15, 13, 1)])[0]["match"]
    mask[10:18, 11:20] = False
    assert trace_distance(trace, contour(mask))["mean"] > 0
    assert not coverage(mask, [(15, 13, 1)])[0]["match"]
    assert crossing([1, 2, np.nan], [3, 4, 2])["ordered"]
    assert not crossing([4, 2, np.nan], [3, 4, 2])["ordered"]
    assert not crossing([np.nan], [2])["ordered"]
    with pytest.raises(ValueError):
        trace_distance(trace, contour(np.zeros_like(mask)))


@pytest.mark.blender
def test_edited_layers_cli(tmp_path):
    launcher = (
        [os.environ["HAMR_CLI"]] if "HAMR_CLI" in os.environ else [sys.executable, "-m", "hamr.cli"]
    )
    for tag in ("full", "mutant"):
        raw = deepcopy(SOURCE)
        raw["name"] = "Test"
        raw["portrait"]["proportions"]["neck_follow"] = 1.0
        if tag == "mutant":
            fit = raw["portrait"]["eye_fit"]["left"]
            fit["panels"].pop(6)
            fit["clusters"].pop(0)
            raw["portrait"]["cut"]["lock_fit"]["Arc 2"]["path"][-1][1] += 1.78
        path = tmp_path / (tag + ".yaml")
        path.write_text(yaml.safe_dump(raw))
        subprocess.run(
            [
                *launcher,
                "build",
                str(path),
                "--base",
                "portrait",
                "-f",
                "blend",
                "-o",
                str(tmp_path / tag),
            ],
            cwd=tmp_path,
            check=True,
            timeout=90,
        )
    script = f"""
import bpy as b
from pathlib import Path
import numpy as np

def inspect(tag):
    f=next((Path({str(tmp_path)!r})/tag).glob("*.blend"))
    b.ops.wm.open_mainfile(filepath=str(f),use_scripts=False)
    a=b.data.objects["Test"]
    m=a.data
    grp=a.vertex_groups
    pairs=[{{grp[g.group].name:g.weight for g in v.groups}}
           for v in m.vertices if any(grp[g.group].name=="neck" for g in v.groups)]
    assert any(0<t["neck"]<1 and abs(t["neck"]+t["head"]-1)<1e-5 for t in pairs)
    assert any(t["neck"]==1 for t in pairs)
    assert ('light.left.Corneal window' in grp)==(tag=='full')
    assert ('Ink.left.2' in grp)==(tag=='full')
    assert 'light.right.Corneal window' in grp and 'Ink.right.2' in grp
    def group(name,mesh):
        j=grp[name].index
        return np.array([v.co[:] for v in mesh.vertices if any(g.group==j for g in v.groups)])
    keys=m.shape_keys.key_blocks
    dg=b.context.evaluated_depsgraph_get()
    right=group('rightEye',m)
    a['Lid.left']=-.57
    a.update_tag()
    b.context.view_layer.update()
    assert abs(keys["softLeft"].value-.57)<1e-5 and not keys["softRight"].value
    assert not np.array_equal(group("Ink.left.0",m),group("Ink.left.0",a.evaluated_get(dg).data))
    for w in (.25,.5,.75,1.):
        keys["blinkLeft"].value=w
        b.context.view_layer.update()
        assert abs(keys["inbetweenLeft"].value-(1-abs(2*w-1)))<1e-6
        assert all(d.driver.is_valid for d in m.shape_keys.animation_data.drivers)
        assert np.allclose(right,group("rightEye",a.evaluated_get(dg).data),atol=2e-6)
    assert keys["softLeft"].value==0
    return group("Lock.Arc 2",m),right
a,before=inspect("full")
c,after=inspect("mutant")
assert np.max(abs(a-c))>.005 and np.array_equal(before,after)
print('LAYERS_CHECKED')
"""
    result = run_inline_script(script)
    assert result.success and "LAYERS_CHECKED" in result.stdout, result.stdout + result.stderr
