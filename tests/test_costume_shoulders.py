"""Reference-driven shoulder checks for the optional costume-v1 extension."""

import json
import subprocess
from pathlib import Path

import numpy as np
import pytest

from hamr.costume.route import plan
from hamr.costume.schema import Brief, ShoulderArc, load
from hamr.costume.shoulder import measure_arc

ROOT = Path(__file__).resolve().parents[1]


def arc(ys, profile="exposed", owner="torso"):
    return ShoulderArc(
        id="near",
        owner=owner,
        profile=profile,
        xy=[[20 + 4 * i, y] for i, y in enumerate(ys)],
        band_px=10,
        tolerance_px=2.0,
        bend_tolerance_px=1.0,
    )


def mask(trace, shifts):
    ids = np.zeros((72, 72), np.uint8)
    for (x, y), s in zip(trace.xy, shifts, strict=True):
        if s is not None:
            ids[y - s :, x] = 53
    return ids


@pytest.mark.parametrize(
    ("profile", "owner", "ys"),
    [
        ("exposed", "torso", [23, 24, 26, 29, 33]),
        ("puff", "waistcoat", [34, 27, 23, 27, 34]),
        ("angular", "flap", [35, 20, 20, 20, 35]),
    ],
)
def test_reference_shape_wins(profile, owner, ys):
    trace = arc(ys, profile, owner)
    assert measure_arc(trace, mask(trace, [0] * 5), 53).passed
    # A wholesale lift changes position only. A local bump changes chord height.
    lifted = measure_arc(trace, mask(trace, [4] * 5), 53)
    assert not lifted.passed and lifted.bend_error_px == 0 and lifted.peak_rise_px == 4
    bump = measure_arc(trace, mask(trace, [0, 0, 2, 0, 0]), 53)
    assert not bump.passed and bump.bend_error_px == 2 and bump.max_error_px == 2
    for bad in [None, 10, -11]:
        assert not measure_arc(trace, mask(trace, [0, bad, 0, 0, 0]), 53).passed


def test_optional_and_owned():
    spec, pin, _ = load(ROOT / "examples/costume/brief.json")
    assert not plan(spec, pin)["shoulder_arcs"]
    raw = spec.model_dump()
    trace = arc([25, 26, 27, 28, 29]).model_dump()
    raw["views"][0]["shoulder_arcs"] = [trace]
    result = plan(Brief.model_validate(raw), pin)
    assert result["shoulder_arcs"][0]["owner"] == "torso"
    assert any(s["step"] == "structure" and "torso" in s["parts"] for s in result["stages"])
    trace["owner"] = "flap"
    with pytest.raises(ValueError, match="shoulder owner type"):
        Brief.model_validate(raw)
    trace["profile"] = "angular"
    Brief.model_validate(raw)
    trace["xy"][3][0] += 2
    with pytest.raises(ValueError, match="equal nonzero"):
        Brief.model_validate(raw)


@pytest.mark.blender
def test_asymmetric_bridge_and_socket(tmp_path):
    """Use a small second shape, with a narrower and lower right shoulder."""
    script = tmp_path / "asymmetric.py"
    script.write_text("""
import sys, runpy, json, bpy, math
from mathutils import Vector
craft=runpy.run_path(sys.argv[-2])
build=craft["shoulder_bridge"]
mat=bpy.data.materials.new("neutral")
socket=bpy.data.objects.new("driver",None)
bpy.context.collection.objects.link(socket)
socket.location=(.17,0,1.28)
def sec(x,top,bottom,r,w):
    return ((x,0,top),(x,0,bottom),r,w)
center=sec(0,1.36,1.20,.06,0)
left=[sec(-.09,1.34,1.2,.054,.1),sec(-.17,1.33,1.21,.046,.45),
      sec(-.24,1.29,1.18,.044,1)]
right=[sec(.08,1.33,1.19,.05,(0,.18)),sec(.14,1.30,1.15,.04,(.56,.62)),
       sec(.19,1.22,1.12,.03,1)]
obj=build("Joint","upper",mat,center,left,right,[None,socket],16)
def evaluated():
    bpy.context.view_layer.update()
    o=obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    return [(o.matrix_world@p.co).copy() for p in o.data.vertices]
rest=evaluated()
socket.rotation_euler.y=-math.radians(16)
pose=evaluated()
assert len(rest)==len(pose)>1000
assert max((q-p).length for p,q in zip(rest,pose) if p.x>.16)>.01
assert max((q-p).length for p,q in zip(rest,pose) if p.x<-.1)<.000001
assert all(poly.use_smooth for poly in obj.data.polygons)
try:
    build("Invalid","upper",mat,center,left,right[::-1],[None,None])
except ValueError as e:
    assert "influence" in str(e)
else:
    raise AssertionError("declining influence accepted")
with open(sys.argv[-1],'w') as file: json.dump(dict(verts=len(rest)),file)
""")
    report = tmp_path / "check.json"
    subprocess.run(
        [
            "blender",
            "-b",
            "--factory-startup",
            "--disable-autoexec",
            "-t",
            "2",
            "--python-exit-code",
            "1",
            "-P",
            str(script),
            "--",
            str(ROOT / "src/hamr/costume/craft.py"),
            str(report),
        ],
        check=True,
        timeout=45,
    )
    assert json.loads(report.read_text())["verts"] > 1000
