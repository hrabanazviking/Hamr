"""Face evidence and editable textile regressions, independent of the study subject."""

import json
import os
import subprocess

import pytest
from PIL import Image, ImageDraw

from hamr.blender_bridge.runner import resolve_blender
from hamr.detail.schema import Compare, Detail
from hamr.detail.trace import compare
from hamr.movie.project import sha256


def face(path, *, square=False):
    im = Image.new("RGB", (240, 240), (220, 200, 190))
    d = ImageDraw.Draw(im)
    x = 18 if square else 5
    for side in [-1, 1]:
        a = 120 + x * side
        d.rectangle((a - 2, 125, a + 2, 132), fill=(90, 45, 43))
    im.save(path)
    return dict(
        image=dict(path=path.name, sha256=sha256(path)),
        note="Constructed trace test",
        expression="closed",
        projection="ortho",
        pitch_deg=0,
        yaw_deg=0,
        eyes=[[70, 85], [170, 85]],
        nose=[120, 128],
        alae=[[120 - x, 128], [120 + x, 128]],
        cheek=[[34, 130], [206, 130]],
        jaw=[[36, 158], [204, 158]] if square else [[61, 158], [179, 158]],
        mouth=[120, 163],
        chin=[120, 195],
        profile=dict(path=path.name, sha256=sha256(path)),
        profile_scale_px=100,
        profile_bridge_tip=[[120, 95], [120 + x, 128]],
        uncertainty_px=1,
    )


def pair(ref, other):
    return Compare.model_validate(
        dict(
            version="astrally.face-trace/1",
            reference=ref,
            candidate=other,
            ratio_tolerance=0.06,
            angle_tolerance_deg=5,
            tone_tolerance=0.06,
        )
    )


def test_reference_decides_shape_and_split_strokes(tmp_path):
    narrow = face(tmp_path / "n.png")
    square = face(tmp_path / "s.png", square=True)
    for a in (narrow, square):
        match = compare(pair(a, a), tmp_path)
        assert not match["repair"] and not match["unassessed"] and not match["release"]
    for a, b in ((narrow, square), (square, narrow)):
        result = compare(pair(a, b), tmp_path)
        assert {
            "alar_width_ipd",
            "nose_span_ipd",
            "profile_projection_ipd",
            "jaw_to_cheek",
            "jaw_width_ipd",
            "left_slope_deg",
            "right_angle_deg",
        } <= set(result["repair"])
        assert result["measurements"]["nose_mark_width_ipd"]["status"] == "consistent"


def test_occlusion_and_unknown_profile_do_not_pass(tmp_path):
    a = face(tmp_path / "sample.png")
    b = dict(
        a,
        cheek=[None, [206, 130]],
        hidden=["nose", "alae"],
        profile=None,
        profile_scale_px=None,
        profile_bridge_tip=None,
    )
    missed = compare(pair(a, b), tmp_path)["unassessed"]
    assert {
        "left_angle_deg",
        "nose_span_ipd",
        "alar_width_ipd",
        "profile_projection_ipd",
        "jaw_to_cheek",
    } <= set(missed)
    assert "right_angle_deg" not in missed
    with pytest.raises(ValueError, match="profile"):
        pair(a, dict(a, profile=None))


@pytest.mark.parametrize(
    "patch",
    [
        dict(expression="speaking"),
        dict(pitch_deg=2.01),
        dict(yaw_deg=None),
        dict(projection="unknown"),
        dict(projection="perspective", lens_mm=45),
    ],
)
def test_camera_and_expression(tmp_path, patch):
    a = face(tmp_path / "sample.png")
    result = compare(pair(a, dict(a, **patch)), tmp_path)
    assert result["unmatched"] and all(
        r["status"] == "unassessed" for r in result["measurements"].values()
    )
    a.update(projection="perspective", lens_mm=40)
    assert compare(pair(a, dict(a, lens_mm=43)), tmp_path)["unmatched"] == ["lens"]


@pytest.mark.parametrize(("change", "repair"), [(5.999, False), (6, False), (6.001, True)])
def test_width_threshold(tmp_path, change, repair):
    a = face(tmp_path / "sample.png")
    b = dict(a, alae=[[115, 128], [125 + change, 128]])
    assert ("alar_width_ipd" in compare(pair(a, b), tmp_path)["repair"]) == repair


def test_trace_bounds_and_source(tmp_path):
    a = face(tmp_path / "sample.png")
    with pytest.raises(ValueError, match="outside"):
        compare(pair(a, dict(a, nose=[0, 0])), tmp_path)
    with pytest.raises(ValueError, match="Reference changed"):
        compare(pair(a, dict(a, image=dict(a["image"], sha256="b" * 64))), tmp_path)


def document():
    return dict(
        version="astrally.detail/1",
        camera="Camera",
        pixels=[256, 256],
        frames=[1, 2],
        seed=67,
        lod="macro",
        source_sha256="1" * 64,
        surfaces=[
            dict(
                object="Ribbon",
                uv="UVMap",
                warp="u",
                role="binding",
                pitch_mm=0.55,
                bump_mm=0.03,
                sheen=0.12,
                anisotropy=0.24,
            )
        ],
        braids=[
            dict(
                object="Ribbon",
                ring_size=8,
                diameter_mm=0.08,
                pitch_mm=4,
                strands=6,
                hand="S",
                fuzz_per_cm=8,
                fuzz_mm=0.4,
            )
        ],
    )


@pytest.mark.parametrize(
    "patch",
    [
        dict(ring_size=1),
        dict(strands=999),
        dict(diameter_mm=-1),
        dict(pitch_mm=0.01),
        dict(object="Buckle"),
        dict(instruction="bad"),
    ],
)
def test_invalid_fibre_settings(patch):
    raw = document()
    raw["braids"][0].update(patch)
    with pytest.raises(ValueError):
        Detail.model_validate(raw)


@pytest.mark.parametrize("distance", [0.19, 0.65, float("nan")])
def test_bridge_stays_in_a_local_band(distance):
    portrait = dict(
        object="Face",
        skin="ShadedSkin",
        eyes=[[50, 60], [100, 60]],
        nose=[75, 85],
    )
    doc = dict(document(), portrait=portrait)
    assert Detail.model_validate(doc).portrait.bridge_ipd is None
    portrait["bridge_ipd"] = 0.52
    assert Detail.model_validate(doc).portrait.bridge_ipd == 0.52
    portrait["bridge_ipd"] = distance
    with pytest.raises(ValueError):
        Detail.model_validate(doc)


def test_protected_surface_blocked():
    with pytest.raises(ValueError, match="protected"):
        Detail.model_validate(dict(document(), protected=["Ribbon"]))


@pytest.mark.blender
def test_app_and_blender_ring_negative_and_stable_lod(tmp_path):
    src = tmp_path / "test.blend"
    script = tmp_path / "author.py"
    script.write_text("""
import bpy as b,sys,math
s=b.context.scene
m=b.data.meshes.new("Cord")
n=8
m.from_pydata([(.002*math.cos(i*math.pi/4),.002*math.sin(i*math.pi/4),j*.006)
               for j in range(5) for i in range(n)],[],
              [(j*n+i,j*n+(i+1)%n,(j+1)*n+(i+1)%n,(j+1)*n+i) for j in range(4) for i in range(n)])
o=b.data.objects.new("Ribbon",m)
s.collection.objects.link(o)
m.uv_layers.new(name='UVMap')
mat=b.data.materials.new('Thread');mat.use_nodes=True
m.materials.append(mat)
o.keyframe_insert('location',frame=1)
o.location.x=.1;o.keyframe_insert('location',frame=2)
s.frame_set(1)
b.ops.wm.save_as_mainfile(filepath=sys.argv[-1])
""")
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
        timeout=80,
    )
    doc = dict(document(), source_sha256=sha256(src))

    def cli(op, key, recipe, code=0):
        (tmp_path / "recipe.json").write_text(json.dumps(recipe))
        r = subprocess.run(
            [
                os.environ.get("ASTRALLY_CLI", "astrally"),
                "detail",
                op,
                "recipe.json",
                "--scene",
                src,
                "--out",
                key,
            ],
            cwd=tmp_path,
            timeout=80,
            capture_output=True,
            text=True,
        )
        assert r.returncode == code, (r.stdout, r.stderr)
        return json.loads(r.stdout)

    a = cli("build", "one", doc)
    assert a["curves"]["Ribbon"]["curves"] > 6
    assert cli("verify", "one", doc) == dict(a, operation="verify")
    assert cli("build", "two", doc)["curves"] == a["curves"]
    assert cli("build", "far", dict(doc, lod="shot"))["curves"] == {}
    assert "stale" in cli("verify", "one", dict(doc, seed=99), 2)["error"]
    wrong = dict(doc, braids=[dict(doc["braids"][0], ring_size=5)])
    assert "ring connectivity" in cli("build", "invalid", wrong, 2)["error"]
    assert not (tmp_path / "invalid").exists() and sha256(src) == doc["source_sha256"]
