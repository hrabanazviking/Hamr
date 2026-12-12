"""Acceptance tests for the portrait generator and its Blender hand-off."""

from pathlib import Path

import pytest

from hamr import BuildPipeline
from hamr.export.vrm_validator import VRMValidator, parse_vrm_bytes

SPEC = Path(__file__).resolve().parents[1] / "examples/tsubaki.yaml"


@pytest.mark.blender
@pytest.mark.parametrize("fmt", ["vrm1", "glb", "blend"])
def test_portrait_export(tmp_path, fmt):
    pipeline = BuildPipeline()
    result = pipeline.build(SPEC, tmp_path, fmt, base_mesh="portrait")
    assert result.success, result.errors
    assert result.output_path
    if fmt == "blend":
        from hamr.blender_bridge.runner import run_inline_script

        check = run_inline_script(f"""
import bpy
import numpy as np
bpy.ops.wm.open_mainfile(filepath={str(result.output_path)!r})
obj = next(o for o in bpy.context.scene.objects if o.type == 'MESH')
mesh = obj.data
assert not mesh.validate()
assert 0 < len(mesh.loop_triangles) <= 50000
assert mesh.attributes['Comb'] and mesh.color_attributes['Paint']
from hamr.scripts.cycles_device import configure, metal_devices
scene=bpy.context.scene
if metal_devices():
    assert configure(scene,'metal')=='metal'
    assert scene.cycles.device=='GPU' and scene.cycles.denoising_use_gpu
    devices = bpy.context.preferences.addons['cycles'].preferences.devices
    assert {{d.type for d in devices if d.use}}=={{'METAL'}}
else:
    try:
        configure(scene,'metal')
    except RuntimeError:
        pass
    else:
        raise AssertionError('Metal request must never fall back silently')
assert abs(obj.dimensions.z - 1.68) < .025
assert len(obj.parent.data.bones) == 25
assert all(len(v.groups) and abs(sum(g.weight for g in v.groups)-1)<1e-5 for v in mesh.vertices)
xyz = np.empty(len(mesh.vertices)*3, dtype=np.float32)
mesh.vertices.foreach_get('co', xyz)
for key in list(mesh.shape_keys.key_blocks)[1:]:
    posed = np.empty_like(xyz)
    key.data.foreach_get('co', posed)
    assert np.isfinite(posed).all() and np.any(posed != xyz)
    assert not key.value
assert bpy.context.scene.camera
print('PORTRAIT_OK')
""")
        assert check.success and "PORTRAIT_OK" in check.stdout, check.stderr
        return
    model = parse_vrm_bytes(result.output_path.read_bytes())
    assert len(model["skins"][0]["joints"]) == 25
    assert {"Hair", "Iris", "Skin", "Lashes"} <= {m["name"] for m in model["materials"]}
    for primitive in model["meshes"][0]["primitives"]:
        assert "COLOR_0" in primitive["attributes"]
        material = model["materials"][primitive["material"]]
        assert "baseColorFactor" in material["pbrMetallicRoughness"]
    if fmt == "vrm1":
        assert VRMValidator(strict=True).validate_vrm_structure(model).valid
        assert model["extensions"]["VRMC_vrm"]["meta"]["name"] == "Tsubaki"
