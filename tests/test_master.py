"""Pinning and deformation contract, plus an opt-in real Blender regression."""

import json
import os
import subprocess

import pytest

from hamr.blender_bridge.runner import resolve_blender
from hamr.master.cli import select
from hamr.master.schema import Asset, Fit, Select
from hamr.movie.project import fingerprint, sha256


def example():
    return dict(
        version="astrally.master/1",
        id="study",
        revision="2.0.0",
        provenance="Original regression fixture",
        license="Test fixture",
        source_sha256="a" * 64,
        body=["Body"],
        rig="Root",
        poses=[1],
        controls=[
            dict(
                name="reach",
                targets=["Body"],
                axis="x",
                operation="scale",
                lower=[-3, -3, -3],
                upper=[3, 3, 3],
                feather=[0.2, 0.2, 0.2],
                limit=0.16,
                side="positive",
            )
        ],
    )


def recipe(asset):
    return dict(
        version="astrally.master-fit/1",
        master=dict(id=asset.id, revision=asset.revision, pin=fingerprint(asset.document())),
        values={"reach": 0.09},
    )


def test_stable_default_pin_and_routing():
    a = Asset.model_validate(example())
    first = fingerprint(a.document())
    assert fingerprint(Asset.model_validate_json(a.model_dump_json()).document()) == first
    assert Asset.model_validate({**example(), "fittings": []}).document() == a.document()
    other = example()
    other["fittings"] = ["Trim"]
    other["controls"].append({**other["controls"][0], "name": "hem", "targets": ["Trim"]})
    assert fingerprint(Asset.model_validate(other).document()) != first
    other["controls"][1]["targets"].append("Body")
    with pytest.raises(ValueError, match="fittings"):
        Asset.model_validate(other)


@pytest.mark.parametrize(
    "broken",
    [
        {"targets": ["Trim"]},
        {"targets": ["Body", "Body"]},
        {"operation": "exec"},
        {"operation": "shift", "limit": 0.2},
        {"feather": [0, 0.1, 0.1]},
        {"origin": float("nan")},
        {"name": "x" * 60},
        {"side": "front"},
    ],
)
def test_bad_channels(broken):
    data = example()
    data["controls"][0].update(broken)
    with pytest.raises(ValueError):
        Asset.model_validate(data)


@pytest.mark.parametrize(
    "bad",
    [
        {"not_a_control": 0.02},
        {"reach": 0.17},
        {"reach": "0.1"},
        {"reach": float("inf")},
        {"reach": True},
    ],
)
def test_invalid_fit(bad):
    a = Asset.model_validate(example())
    with pytest.raises(ValueError):
        Fit.model_validate({**recipe(a), "values": bad}).validate_for(a)


def test_reference_frame_mesh_and_id():
    a = Asset.model_validate(example())
    m = dict(id="spine", object="Body", vertex=1, xy=[50, 60])
    ref = dict(
        image={"path": "ref.png", "sha256": "a" * 64},
        camera="Front",
        role="fit",
        frame=1,
        note="Fixed view",
        marks=[m],
    )
    for patch in [dict(frame=4), dict(marks=[m, m]), dict(marks=[dict(m, object="Unknown")])]:
        with pytest.raises(ValueError):
            Fit.model_validate({**recipe(a), "reference": {**ref, **patch}}).validate_for(a)


def test_reject_unregistered_corrupt_or_replaced(tmp_path):
    a = Asset.model_validate(example())
    choice = Select.model_validate(recipe(a)["master"])
    with pytest.raises(ValueError, match="unknown master"):
        select(tmp_path, choice)
    p = tmp_path / a.id / a.revision
    p.mkdir(parents=True)
    (p / "asset.json").write_text(a.model_dump_json())
    (p / "master.blend").write_bytes(b"changed")
    with pytest.raises(ValueError, match="hash mismatch"):
        select(tmp_path, choice)
    (p / "asset.json").write_text(a.model_copy(update={"license": "replaced"}).model_dump_json())
    with pytest.raises(ValueError, match="descriptor"):
        select(tmp_path, choice)


@pytest.mark.blender
def test_installed_master_roundtrip(tmp_path):
    script = tmp_path / "author.py"
    script.write_text("""
import bpy as b,sys
o=b.data.objects['Cube']
o.name='Body'
b.ops.object.armature_add()
rig=b.context.object
rig.name='Root'
o.vertex_groups.new(name='Bone').add([v.index for v in o.data.vertices],1.,'REPLACE')
o.modifiers.new("Skin","ARMATURE").object=rig
o.shape_key_add(name="Basis")
o.shape_key_add(name="Keep").data[0].co.z+=.02
b.ops.wm.save_as_mainfile(filepath=sys.argv[-1])
""")
    src = tmp_path / "author.blend"
    subprocess.run(
        [
            resolve_blender(),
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
            str(src),
        ],
        check=True,
        timeout=60,
    )
    doc = Asset.model_validate({**example(), "source_sha256": sha256(src)})
    (tmp_path / "asset.json").write_text(doc.model_dump_json())
    (tmp_path / "fit.json").write_text(json.dumps(recipe(doc)))

    def cli(*args, code=0):
        result = subprocess.run(
            [os.environ.get("ASTRALLY_CLI", "astrally"), "master", *args, "--library", "library"],
            cwd=tmp_path,
            text=True,
            capture_output=True,
            timeout=90,
        )
        assert result.returncode == code, (result.stdout, result.stderr)
        return json.loads(result.stdout)

    register = ["register", "asset.json", "--scene", "author.blend"]
    assert cli(*register)["pin"] == recipe(doc)["master"]["pin"]
    assert "exists" in cli(*register, code=2)["error"]
    params = ["fit.json", "--out", "result"]
    result = cli("fit", *params)
    assert result["changed"]["reach"]["Body"] == {"positive": 4, "midline": 0, "negative": 0}
    assert cli("verify", *params)["geometry"] == result["geometry"]
    assert cli("fit", "fit.json", "--out", "repeat")["geometry"] == result["geometry"]
    seen = json.loads((tmp_path / "result/observed.json").read_bytes())
    assert seen["before"] != seen["evaluated"]
    info = seen["invariants"]["meshes"]["Body"]
    assert info["uv"] and info["bound"] == 8 and "Keep" in info["keys"]
    assert sha256(src) == doc.source_sha256
    record = tmp_path / "result/report.json"
    original = record.read_bytes()
    edited = json.loads(original)
    edited["observed"]["changed"] = {}
    record.write_text(json.dumps(edited))
    assert "report mismatch" in cli("verify", *params, code=2)["error"]
    record.write_bytes(original)
    with (tmp_path / "result/result.blend").open("ab") as f:
        f.write(b"tampered")
    assert "stale" in cli("verify", *params, code=2)["error"]
