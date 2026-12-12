"""Exercise real exports, including a Blender install with no extra add-ons."""

import json
import struct
import subprocess
import sys
from pathlib import Path

import pytest

from hamr.blender_bridge.runner import check_blender_available, run_inline_script
from hamr.core.constants import VRM_25_BONE_NAMES
from hamr.core.pipeline import BuildPipeline
from hamr.export.vrm_validator import VRMValidator, parse_vrm_bytes
from hamr.rigs.verify import VRM_BONE_HIERARCHY

SPEC = Path(__file__).resolve().parents[1] / "examples/minimal.yaml"


def cli(*args):
    return subprocess.run(
        [sys.executable, "-m", "hamr.cli", "--json", *args],
        capture_output=True,
        text=True,
        timeout=90,
    )


def test_invalid_override_cannot_reuse_old_output(tmp_path):
    old = tmp_path / "quick_avatar.blend"
    old.write_bytes(b"previous work")
    result = BuildPipeline(blender_path=str(tmp_path / "Missing.app")).build(
        SPEC,
        tmp_path,
        format="blend",
    )
    assert not result.success
    assert "Missing.app" in str(result.errors)
    assert list(tmp_path.iterdir()) == [old]
    assert old.read_bytes() == b"previous work"


def test_mac_bundle_and_override(tmp_path, monkeypatch):
    from hamr.blender_bridge.runner import resolve_blender

    bundle = tmp_path / "Blender 5.app"
    binary = bundle / "Contents/MacOS/Blender"
    binary.parent.mkdir(parents=True)
    binary.touch(mode=0o755)
    monkeypatch.setenv("BLENDER_PATH", str(bundle))
    assert Path(resolve_blender()) == binary
    assert resolve_blender("/explicit/bin/blender") == "/explicit/bin/blender"
    monkeypatch.delenv("BLENDER_PATH")
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setenv("PATH", str(tmp_path))
    installed = Path("/Applications/Blender.app/Contents/MacOS/Blender")
    monkeypatch.setattr("hamr.blender_bridge.runner.os.access", lambda p, mode: p == installed)
    assert resolve_blender() == str(installed)


@pytest.mark.blender
@pytest.mark.skipif(not check_blender_available(), reason="Blender required")
@pytest.mark.parametrize("fmt", ["blend", "glb", "vrm1"])
def test_native_build_and_variants(fmt, tmp_path):
    out = tmp_path / "試作 1"
    proc = cli("build", str(SPEC), "--base", "builtin", "--format", fmt, "--out", str(out))
    assert proc.returncode == 0, proc.stderr
    path = Path(json.loads(proc.stdout)["output_path"])
    assert list(out.iterdir()) == [path]
    if fmt == "blend":
        check = run_inline_script(f"""
import bpy
bpy.ops.wm.open_mainfile(filepath={str(path)!r})
assert len(bpy.data.armatures[0].bones) == 25
mesh = next(obj for obj in bpy.data.objects if obj.type == 'MESH')
assert abs(mesh.dimensions.z - 1.65) < .01
assert all(key.value == 0 for key in list(mesh.data.shape_keys.key_blocks)[1:])
assert bpy.context.scene.camera
assert all(abs(sum(g.weight for g in v.groups) - 1) < 1e-6 for v in mesh.data.vertices)
blink = mesh.data.shape_keys.key_blocks["blinkLeft"]
assert any((v.co - b.co).length > .01 for v, b in zip(mesh.data.vertices, blink.data))
assert any(m.polygons for m in bpy.data.meshes)
assert bpy.data.materials['Hair'].diffuse_color[0] > 0
print('AVATAR_OK')
""")
        assert "AVATAR_OK" in check.stdout, check.stderr
        return
    assert path.suffix == (".vrm" if fmt == "vrm1" else ".glb")
    raw = path.read_bytes()
    data = parse_vrm_bytes(raw)
    assert data["meshes"][0]["weights"] == [0] * 5
    joints = data["skins"][0]["joints"]
    assert {data["nodes"][i]["name"] for i in joints} == set(VRM_25_BONE_NAMES)
    parents = {
        child: n["name"]
        for n in data["nodes"]
        if n["name"] in VRM_BONE_HIERARCHY
        for child in n.get("children", [])
    }
    assert {data["nodes"][i]["name"]: parents.get(i) for i in joints} == VRM_BONE_HIERARCHY
    if fmt == "vrm1":
        assert VRMValidator(strict=True).validate_vrm_structure(data).valid
        vrm = data["extensions"]["VRMC_vrm"]
        assert vrm["specVersion"] == "1.0"
        assert vrm["meta"]["name"] == "Quick Avatar"
        assert {
            k: data["nodes"][v["node"]]["name"] for k, v in vrm["humanoid"]["humanBones"].items()
        } == {k: k for k in VRM_25_BONE_NAMES}
    else:
        assert "VRMC_vrm" not in data.get("extensions", {})
    proc = cli("variants", str(path), "Hair", "ff0000", "#00ff00", "-o", str(out))
    assert proc.returncode == 0, proc.stderr
    outputs = json.loads(proc.stdout)["outputs"]
    assert len(outputs) == 2
    for file, rgb in zip(outputs, ([1, 0, 0], [0, 1, 0]), strict=True):
        variant = Path(file).read_bytes()
        assert struct.unpack_from("<I", variant, 8)[0] == len(variant)
        assert (
            variant[20 + struct.unpack_from("<I", variant, 12)[0] :]
            == (raw[20 + struct.unpack_from("<I", raw, 12)[0] :])
        )
        hair = next(m for m in data["materials"] if m["name"] == "Hair")
        hair["pbrMetallicRoughness"]["baseColorFactor"] = [*rgb, 1]
        assert parse_vrm_bytes(variant) == data
    assert path.read_bytes() == raw
    assert cli("variants", str(path), "Absent", "ff0000", "-o", str(out)).returncode
    # Reject the entire batch on a collision or malformed color.
    for bad in ("FF0000", "invalid", "#112233"):
        assert cli("variants", str(path), "Hair", "112233", bad, "-o", str(out)).returncode
    assert len(list(out.iterdir())) == 3
