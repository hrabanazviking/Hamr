"""Acceptance checks for the opt-in portrait groom and its lightweight exports."""

from pathlib import Path

import pytest

from hamr import BuildPipeline, Spec, SpecValidationError
from hamr.blender_bridge.runner import run_inline_script
from hamr.export.vrm_validator import VRMValidator, parse_vrm_bytes

SPEC = Path(__file__).resolve().parents[1] / "examples/tsubaki-groom.yaml"


def test_presets_and_round_trip(tmp_path):
    spec = Spec.from_yaml(SPEC)
    groom = spec.character.hair.groom
    assert (groom.guide_count, groom.strand_count, groom.device) == (1500, 120000, "metal")
    assert Spec.from_yaml(spec.to_yaml(tmp_path / "copy.yaml")).to_dict() == spec.to_dict()
    anime = Spec.from_dict({"hair": {"groom": {"preset": "anime", "samples": 64}}})
    assert anime.character.hair.groom.strand_count == 24000
    assert anime.character.hair.groom.samples == 64
    assert Spec.from_dict({}).character.hair.groom is None


@pytest.mark.parametrize(
    "invalid",
    [
        {"seed": True},
        {"guide_count": 5000},
        {"viewport_ratio": 0},
        {"device": "gpu"},
        {"strand_count": 1500},
        {"tip_radius": 0.00008},
        {"samples": 1.5},
        {"preset": "other"},
        {"melanin": float("nan")},
        {"dynamics": "yes"},
        {"points": 200},
    ],
)
def test_groom_validation(invalid):
    with pytest.raises(SpecValidationError, match="hair.groom"):
        Spec.from_dict({"hair": {"groom": invalid}})


@pytest.mark.blender
def test_groom_scene(tmp_path):
    spec = Spec.from_yaml(SPEC)
    # No rendering in this test. Check the saved graph on CI machines without Metal too.
    spec.character.hair.groom.device = "auto"
    result = BuildPipeline().build(spec, tmp_path, "blend", "portrait")
    assert result.success, result.errors
    check = run_inline_script(f"""
import bpy
import numpy as np
bpy.ops.wm.open_mainfile(filepath={str(result.output_path)!r})
scene = bpy.context.scene
assert scene.cycles_curves.shape == "THICK"
assert scene.cycles.samples == 512 and scene.cycles.use_adaptive_sampling
assert scene.cycles.denoiser == "OPENIMAGEDENOISE"
from hamr.scripts.cycles_device import metal_devices
if metal_devices():
    assert scene.cycles.device == 'GPU' and scene.cycles.denoising_use_gpu
objects = bpy.data.collections["Groom"].objects
for obj in objects:
    assert obj.type == "CURVES"
    assert obj.parent_type == "BONE"
    assert np.allclose(np.array(obj.matrix_world), np.eye(4), atol=1e-6)
    mat = obj.data.materials[0]
    shader = mat.node_tree.nodes["Principled Hair BSDF"]
    assert shader.model == "HUANG" and shader.parametrization == "MELANIN"
    assert shader.outputs[0].is_linked

def evaluated(obj):
    return obj.evaluated_get(bpy.context.evaluated_depsgraph_get()).data

scalp = objects["Scalp"]
assert len(scalp.data.curves) == 1500
assert len(objects["Flyaways"].data.curves) == 2400
assert len(objects["Baby hair"].data.curves) and len(objects["Peach fuzz"].data.curves)
assert len(evaluated(scalp).curves) == 11760
assert abs(evaluated(scalp).points[0].radius - 4e-5) < 1e-9
assert abs(evaluated(scalp).points[31].radius - 4e-6) < 1e-9
# Force the render branch without starting a render.
tree = scalp.modifiers[-1].node_group
tree.nodes.remove(tree.nodes["Is Viewport"])
assert len(evaluated(scalp).curves) + len(objects["Flyaways"].data.curves) == 120000
scalp.modifiers[-1].show_viewport = False

def coords(obj):
    data = evaluated(obj)
    xyz = np.empty((len(data.points), 3), dtype=np.float32)
    data.position_data.foreach_get("vector", xyz.ravel())
    return xyz.reshape(-1, 12, 3)

from mathutils import Vector
keys = bpy.data.meshes["Portrait"].shape_keys.key_blocks
for side, other in (("left", "right"), ("right", "left")):
    assert len(objects["Brow." + side].data.curves) > 0
    obj = objects["Lashes." + side]
    eye = objects["Lashes." + other]
    original = coords(eye)
    opened = coords(obj)
    assert opened.shape == (200, 12, 3)
    lengths = np.linalg.norm(np.diff(opened, axis=1), axis=-1).sum(axis=1)
    assert lengths[:140].max() <= 0.01201 and lengths[140:].max() <= 0.00701
    assert np.all(opened[:140, -1, 2] > opened[:140, 0, 2])
    assert np.all(opened[140:, -1, 2] < opened[140:, 0, 2])
    key = keys["blink" + side.title()]
    key.value = 1
    closed = coords(obj)
    assert np.all(closed[:140, 0, 2] < opened[:140, 0, 2])
    assert np.array_equal(coords(eye), original)
    # Check the evaluated mesh, including an independent bone rotation.
    bone = obj.parent.pose.bones[side + "Eye"]
    bone.rotation_mode = "XYZ"
    bone.rotation_euler.x = 0.14
    posed = coords(obj)
    mesh = evaluated(scene.objects["Tsubaki"])
    for i in (0, 75, 139, 140, 199):
        vertex = obj.data.attributes["lid_vertex"].data[i].value
        f = obj.data.attributes["lid_fraction"].data[i].value
        root = mesh.vertices[vertex].co.lerp(mesh.vertices[vertex+1].co, f)
        assert np.allclose(obj.matrix_world @ Vector(posed[i,0]), root, atol=1e-6)
    bone.rotation_euler.x = 0
    key.value = 0.5
    assert np.allclose(coords(obj), (opened + closed)/2, atol=1e-6)
    key.value = 0
print("GROOM_OK")
""")
    assert check.success and "GROOM_OK" in check.stdout, check.stdout + check.stderr


@pytest.mark.blender
@pytest.mark.parametrize("fmt", ["glb", "vrm1"])
def test_groom_mesh_fallback(tmp_path, fmt):
    result = BuildPipeline().build(SPEC, tmp_path, fmt, "portrait")
    assert result.success, result.errors
    data = result.output_path.read_bytes()
    if fmt == "vrm1":
        assert VRMValidator(strict=True).validate_vrm_structure(parse_vrm_bytes(data)).valid
    model = parse_vrm_bytes(data)
    assert len(model["meshes"]) == 1
    assert "Hair fibres" not in {mat["name"] for mat in model["materials"]}
    assert {"Hair", "Lashes", "Brow"} <= {mat["name"] for mat in model["materials"]}
    for prim in model["meshes"][0]["primitives"]:
        assert "COLOR_0" in prim["attributes"]
        assert "baseColorFactor" in model["materials"][prim["material"]]["pbrMetallicRoughness"]


@pytest.mark.blender
def test_experimental_guide_dynamics(tmp_path):
    spec = Spec.from_yaml(SPEC)
    opt = spec.character.hair.groom
    opt.device = "auto"
    opt.dynamics = True
    opt.guide_count, opt.strand_count = 80, 2000
    result = BuildPipeline().build(spec, tmp_path, "blend", "portrait")
    if not result.success and "Hair Dynamics requires Blender's" in str(result.errors):
        pytest.skip("Blender installation lacks the experimental solver")
    assert result.success, result.errors
    check = run_inline_script(f"""
import bpy
import numpy as np
bpy.ops.wm.open_mainfile(filepath={str(result.output_path)!r})
scene = bpy.context.scene
assert scene.render.use_motion_blur
obj = scene.objects["Scalp"]
assert obj.modifiers[0].name == "Hair Dynamics"
obj.modifiers[-1].show_viewport = False

def guides(frame):
    scene.frame_set(frame)
    data = obj.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
    xyz = np.empty((len(data.points), 3), dtype=np.float32)
    data.position_data.foreach_get("vector", xyz.ravel())
    return xyz.reshape(80, 32, 3)

start, moved = guides(1), guides(2)
assert np.isfinite(moved).all()
assert np.allclose(start[:, 0], moved[:, 0], atol=1e-6)
assert np.linalg.norm(start[:, -1] - moved[:, -1], axis=1).max() > 1e-5
print("DYNAMICS_OK")
""")
    assert check.success and "DYNAMICS_OK" in check.stdout, check.stdout + check.stderr
