"""Acceptance tests for the portrait generator and its Blender hand-off."""

from pathlib import Path

import pytest

from hamr import BuildPipeline
from hamr.export.variants import linear_rgb
from hamr.export.vrm_validator import VRMValidator, parse_vrm_bytes

SPEC = Path(__file__).resolve().parents[1] / "examples/tsubaki.yaml"


@pytest.mark.blender
def test_lashes_follow_lids():
    from hamr.blender_bridge.runner import run_inline_script

    check = run_inline_script("""
import numpy as np
from hamr.scripts.portrait import Surface, eyelashes

t = np.linspace(-1, 1, 33)
for side, sign in (("left", 1), ("right", -1)):
    for lower in (True, False):
        mesh = Surface()
        lid = np.zeros((3, len(t), 3))
        lid[:, :, 0] = sign * t
        lid[:, :, 2] = 0.0 if lower else 1.0
        closed = lid.copy()
        closed[:, :, 2] = 0.15
        eyelashes(mesh, side, sign, t, (lid, closed), lower=lower)
        points = np.concatenate(mesh.points)
        changes = mesh.morphs["blink" + side.title()]
        assert len(changes) == len(mesh.points) > 0
        for section, target in changes:
            strand = points[section].reshape(target.shape)
            axis = strand.mean(axis=1)
            if lower:
                assert sign * axis[0, 0] > 0, 'lower lashes should leave the inner lid clear'
            assert np.isclose(axis[0, 2], lid[1, 0, 2])
            assert np.isclose(target[0, :, 2].mean(), 0.15)
            assert axis[-1, 1] < axis[0, 1]
            assert (axis[-1, 2] < axis[0, 2]) == lower
            radius = np.linalg.norm(strand[:, 0] - axis, axis=1)
            assert np.all(np.diff(radius) < 0)
print("LASHES_OK")
""")
    assert check.success and "LASHES_OK" in check.stdout, check.stdout + check.stderr


@pytest.mark.blender
def test_portrait_liner_and_glints_follow_blink():
    from hamr.blender_bridge.runner import run_inline_script

    check = run_inline_script("""
from types import SimpleNamespace
import numpy as np
from hamr.scripts.portrait import Surface, eye, face_y

for size in (.83, 1., 1.18):
    for side, sign in (("left", 1), ("right", -1)):
        groom = SimpleNamespace(lids={}, lid_starts={}, brows={}, options={"preset": "cinematic"})
        mesh = Surface(groom)
        mesh.eye_size = size
        eye(mesh, sign, side)
        _, t, upper, lower = groom.lids[side]
        assert np.allclose(upper[1][0], lower[1][0]), "gap between closed lids"
        opened = np.concatenate(mesh.points)
        changes = mesh.morphs["blink" + side.title()]
        patches = [(mat, opened[section].reshape(target.shape), target)
                   for (mat, _), (section, target) in zip(mesh.materials, changes)]
        wing = next((rest, blink) for mat, rest, blink in patches
                    if mat == "Lashes" and rest.shape[0] == 2)
        for liner, tip in zip(upper, wing, strict=True):
            assert np.allclose(liner[[0, -1], -1], tip[:, 0]), "wing split from liner"
        for mat, rest, blink in patches:
            if mat in ("Iris", "Ivory", "Honey", "Glint", "Pearl"):
                x, y, z = blink.transpose(2, 0, 1)
                assert (y > face_y(x, z)).all(), mat
print("BLINK_OK")
""")
    assert check.success and "BLINK_OK" in check.stdout, check.stdout + check.stderr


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
flow = np.empty((len(mesh.vertices), 3), dtype=np.float32)
mesh.attributes['HairFlow'].data.foreach_get('vector', flow.ravel())
hair = mesh.materials.find('Hair')
ids = np.unique([v for p in mesh.polygons if p.material_index == hair for v in p.vertices])
assert len(ids) and np.allclose(np.linalg.norm(flow[ids], axis=1), 1)
shader = mesh.materials[hair].node_tree.nodes.get('Principled BSDF')
band = mesh.materials[hair].node_tree.nodes['Silk band'].color_ramp
stops = np.array([e.position for e in band.elements])
assert np.all(np.diff(stops) > 0), 'reflection stops collapsed at the ramp boundary'
assert shader.inputs['Anisotropic'].default_value > 0
assert shader.inputs['Tangent'].is_linked and shader.inputs['Normal'].is_linked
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
        if material["name"] == "Hair":
            pbr = material["pbrMetallicRoughness"]
            assert pbr["baseColorFactor"][:3] == pytest.approx(linear_rgb("#E1CFDE"))
            assert pbr["roughnessFactor"] < 0.5
    if fmt == "vrm1":
        assert VRMValidator(strict=True).validate_vrm_structure(model).valid
        assert model["extensions"]["VRMC_vrm"]["meta"]["name"] == "Tsubaki"
