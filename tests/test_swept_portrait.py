"""Verify the rendered portrait path at the saved scene boundary."""

import subprocess
import sys
from pathlib import Path

import pytest

from hamr import Spec, SpecValidationError
from hamr.blender_bridge.runner import run_inline_script
from hamr.scripts.swept import swept_locks

SPEC = Path(__file__).resolve().parents[1] / "examples/moonrelay.yaml"


def test_fringe_is_opt_in_and_round_trips(tmp_path):
    assert Spec.from_dict({"hair": {"style": "wavy"}}).character.hair.fringe == "classic"
    spec = Spec.from_yaml(SPEC)
    assert spec.character.hair.fringe == "swept"
    assert spec.character.hair.highlight_strength == 0.72
    assert Spec.from_yaml(spec.to_yaml(tmp_path / "sweep.yaml")).to_dict() == spec.to_dict()
    for invalid in [
        {"fringe": "unknown"},
        {"highlight_strength": -1},
        {"highlight_strength": 1.1},
        {"highlight_strength": True},
    ]:
        with pytest.raises(SpecValidationError, match="hair"):
            Spec.from_dict({"hair": invalid})


def test_fullness_changes_cross_sections_without_moving_centerlines():
    low, high = swept_locks(0), swept_locks(1)
    assert len(low) == len(high) == 27
    assert {g.side for g in high} == {-1, 0, 1}
    for a, b in zip(low, high, strict=True):
        for left, right in zip(a.path, b.path, strict=True):
            assert left[:3] == right[:3]
            assert 0 < left[3] < right[3]
        assert b.path[-1][3] < 0.25 * max(p[3] for p in b.path)


@pytest.mark.blender
def test_sweep_changes_guide_paths_and_volume(tmp_path):
    spec = Spec.from_yaml(SPEC)
    paths = []
    for name, fringe, volume in [
        ("old", "classic", 0.68),
        ("new", "swept", 0.68),
        ("low", "swept", 0.0),
    ]:
        spec.character.hair.fringe = fringe
        spec.character.hair.volume = volume
        out = tmp_path / name
        yaml = spec.to_yaml(tmp_path / f"{name}.yaml")
        build = subprocess.run(
            [
                sys.executable,
                "-m",
                "hamr.cli",
                "build",
                str(yaml),
                "--base",
                "portrait",
                "-f",
                "blend",
                "-o",
                str(out),
            ],
            capture_output=True,
            text=True,
            timeout=90,
        )
        assert build.returncode == 0, build.stdout + build.stderr
        paths.append(str(out / "tsubaki.blend"))
    result = run_inline_script(f"""
import bpy, numpy as np
from pathlib import Path
from hamr.scripts.portrait import materials
mesh=bpy.data.meshes.new("Legacy")
palette=dict(body=dict(skin=dict(base_hex="#ffeedd")),
             face=dict(eyes=dict(iris_hex="#ffa500")), clothing=[])
materials(palette, mesh, True, (.75,.65,.55))
assert mesh.materials["Hair"].node_tree.nodes.get("Silk band") is None

def load(path):
    bpy.ops.wm.open_mainfile(filepath=path,load_ui=False,use_scripts=False)
    obj=bpy.data.objects['Scalp']
    assert obj.parent_type=='BONE' and obj.parent_bone=='head'
    assert len(obj.data.curves)==320
    assert len(bpy.data.objects['Flyaways'].data.curves)==51
    pts=np.empty((len(obj.data.points),3),np.float32)
    obj.data.position_data.foreach_get('vector',pts.ravel())
    assert np.isfinite(pts).all()
    m=bpy.data.objects['Tsubaki'].data
    xyz=np.empty((len(m.vertices),3),np.float32)
    m.vertices.foreach_get('co',xyz.ravel())
    tree=m.materials["Hair"].node_tree
    paths=bpy.data.objects.get("Swept locks")
    if paths:
        from hamr.scripts.swept import read_locks,swept_locks
        assert paths.parent_bone=='head' and paths.hide_render
        decoded=read_locks(paths.data)
        orig=swept_locks(.68 if "new" in Path(path).parts else 0.)
        for a,b in zip(decoded,orig,strict=True):
            assert a.name==b.name and np.allclose(a.path,b.path,atol=1e-6)
        assert tree.nodes["Highlight strength"].inputs[1].default_value > .71
    return xyz,pts,bool(paths and tree.nodes.get("Silk band"))
old,new,low = [load(p) for p in {paths!r}]
assert not np.array_equal(new[1],old[1]), 'swept style did not reach the hair guides'
assert new[0].shape==low[0].shape and np.max(abs(new[0]-low[0]))>.001, 'volume was inert'
assert np.max(abs(new[1]-low[1]))>.001
assert not old[2] and new[2] and low[2], 'silk band shader was not wired'
assert np.array_equal(new[0],load({paths[1]!r})[0])
print('SWEEP_OK')
""")
    assert result.success and "SWEEP_OK" in result.stdout, result.stdout + result.stderr
