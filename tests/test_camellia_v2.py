"""Controls, authored paths and eye surface checks for the versioned portrait."""

from pathlib import Path

import pytest

from hamr import Spec, SpecValidationError
from hamr.blender_bridge.runner import run_inline_script
from hamr.scripts.flow import layered_locks, woven_locks

ROOT = Path(__file__).resolve().parents[1]
PRESET = ROOT / "examples" / "camellia-v2.yaml"


def test_camellia_preserves_silhouette_controls_and_roundtrips(tmp_path):
    old = Spec.from_yaml(ROOT / "examples" / "moonrelay-flow.yaml")
    spec = Spec.from_yaml(PRESET)
    face = spec.character.face
    assert spec.character.hair.fringe == "woven"
    assert spec.character.hair.finish == "satin"
    assert (face.eyes.makeup, face.eyes.lashes) == ("rose", "fans")
    assert old.character.face.eyes.makeup == old.character.face.eyes.lashes == "standard"
    assert face.eyes.iris_hex == old.character.face.eyes.iris_hex
    assert Spec.from_yaml(spec.to_yaml(tmp_path / "full.yaml")).to_dict() == spec.to_dict()
    for gain in (0, 0.68, 1):
        a, b = layered_locks(gain), woven_locks(gain)
        assert b[: len(a)] == a and len(b) == 33
        assert len({item.name for item in b[len(a) :]}) == 3
        for lock in b[len(a) :]:
            assert 0 < lock.path[-1][3] < 0.001


@pytest.mark.parametrize("key", ["makeup", "lashes"])
def test_invalid_portrait_accent_is_not_silently_ignored(key):
    with pytest.raises(SpecValidationError, match="face.eyes." + key):
        Spec.from_dict({"face": {"eyes": {key: "invented"}}})


@pytest.mark.blender
def test_eye_controls_do_independent_work():
    result = run_inline_script("""
import numpy as np
from hamr.scripts.portrait import Surface,eye,face_y,eyelashes
from hamr.scripts.lid_art import rouge

for width in (.83,1.,1.18):
    x,z=np.meshgrid(np.linspace(-4,4,41),np.linspace(89,94,41))
    tint=rouge(x,z,width,np.ones(x.shape+(3,)))
    assert np.allclose(tint,tint[:,::-1])
    assert tint[:,:,1].min()<.6 and np.isfinite(tint).all()
    for side,s in (("left",1),("right",-1)):
        for lower in (False,True):
            t=np.linspace(-.999,.999,33)
            opened=np.zeros((3,len(t),3))
            closed=opened.copy()
            opened[:,:,0]=closed[:,:,0]=s*t
            opened[:,:,2]=.45
            closed[:,:,2]=.15
            m=Surface()
            m.fans=True
            eyelashes(m,side,s,t,(opened,closed),lower=lower)
            assert len(m.points)==(6 if lower else 13)
            a=np.array(m.points).reshape(len(m.points),7,4,3)
            target=m.morphs["blink"+side.title()][0][1]
            for w in (0,.25,.5,.75,1):
                v=a*(1-w)+target*w
                center=v.mean(2)
                assert np.allclose(center[:,0,2],.45-.30*w)
                assert np.all(np.diff(np.linalg.norm(v[:,:,0]-center,axis=2),axis=1)<0)
                assert np.all(center[:,-1,1]<center[:,0,1])
                assert np.all(s*(center[:,-1,0]-center[:,0,0])>0)
        for rose,fans in ((0,1),(1,0),(1,1)):
            m=Surface()
            m.eye_size=width
            m.rose,m.fans=rose,fans
            eye(m,s,side)
            blink=m.morphs["blink"+side.title()]
            assert all(np.isfinite(b).all() for _,b in blink)
            assert len(blink)>15
            # The first closed surface is the sclera, tucked beneath the skin.
            x,y,z=blink[0][1].transpose(2,0,1)
            assert np.all(y>face_y(x,z))
print("EYE_OK")
""")
    assert result.success and "EYE_OK" in result.stdout, result.stdout + result.stderr


@pytest.mark.blender
def test_camellia_cli_and_nine_view_review(tmp_path):
    import json
    import shutil
    import subprocess
    import sys
    from hashlib import sha256

    blender = shutil.which("blender")
    if not blender:
        pytest.skip("portrait_orbit requires Blender on PATH")
    build = subprocess.run(
        [
            sys.executable,
            "-m",
            "hamr.cli",
            "build",
            str(PRESET),
            "--base",
            "portrait",
            "-f",
            "blend",
            "-o",
            str(tmp_path),
        ],
        capture_output=True,
        text=True,
        timeout=100,
    )
    assert build.returncode == 0, build.stdout + build.stderr
    actor = tmp_path / "tsubaki.blend"
    digest = sha256(actor.read_bytes()).hexdigest()
    check = run_inline_script(f"""
import bpy
bpy.ops.wm.open_mainfile(filepath={str(actor)!r},load_ui=False,use_scripts=False)
s=bpy.context.scene
m=s.objects["Tsubaki"].data
assert len(s.objects["Swept locks"].data.splines)==33
assert "Satin ribbons" in m.materials["Hair"].node_tree.nodes
assert len(m.loop_triangles)<=50000
def count(name):
    i=m.materials.find(name)
    return len(set(v for p in m.polygons if p.material_index==i for v in p.vertices))
# This version uses fewer, broader fans and two separated lid marks.
assert count("Lashes")==1208 and count("Rouge")==208
print("V2_OK")
""")
    assert check.success and "V2_OK" in check.stdout, check.stdout + check.stderr
    folder = tmp_path / "orbit"
    keys = [f"az{a:03}" for a in range(0, 360, 45)] + ["overhead"]
    result = subprocess.run(
        [
            blender,
            "-b",
            "--factory-startup",
            "--disable-autoexec",
            "-t",
            "2",
            "--python-exit-code",
            "1",
            str(actor),
            "-P",
            str(ROOT / "tools/portrait_orbit.py"),
            "--",
            str(folder),
            "96",
            "1",
            *keys,
        ],
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    views = json.loads((folder / "cameras.json").read_text())
    assert views["source_sha256"] == digest == sha256(actor.read_bytes()).hexdigest()
    shots = views["views"]
    assert list(shots) == keys and len({v["scale"] for v in shots.values()}) == 1
    assert shots["az090"]["position"][0] < 0 < shots["az270"]["position"][0]
    assert shots["overhead"]["camera_matrix"][2][:3] == [0, 0, 1]
    for key in keys:
        assert (folder / (key + ".png")).read_bytes().startswith(b"\x89PNG")
