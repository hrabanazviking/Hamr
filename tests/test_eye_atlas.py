"""Offline evidence, geometry, ordinary portrait parsing and native shot contracts."""

import json
import subprocess
import sys
from copy import deepcopy
from dataclasses import asdict
from pathlib import Path

import numpy as np
import pytest
import yaml

from hamr import Spec
from hamr.core.portrait_spec import eye_fit
from hamr.direct.shot import Recipe, mesh
from hamr.eyes.atlas import draw
from hamr.eyes.build import packet, save
from hamr.eyes.curves import library, paths, strips, template
from hamr.eyes.retarget import controls

ROOT = Path(__file__).resolve().parents[1]


def test_sampled_stations_match_source_records():
    models, index = library()
    assert len(models) == 37
    assert len({r["name"] for r in index.values()}) == 36
    assert len({r["image_sha256"] for r in index.values()}) == 36
    assert len({r["title"] for r in index.values()}) == 8
    assert len({json.dumps(m) for m in models.values()}) == len(models)
    assert index["T19"]["image_sha256"] == index["T37"]["image_sha256"]
    for code, meta in index.items():
        assert meta["image"].startswith("https://") and meta["page"].startswith("https://")
        for key in ("image_sha256", "page_sha256"):
            assert len(meta[key]) == 64 and int(meta[key], 16) > 0
        model = models[code]
        x0, y0 = meta["upper_px"][0]
        w = meta["canthal_px"]
        sign = 1 if meta["side"] == "left" else -1
        a, b, c, d = meta["crop_px"]
        assert 0 <= a < meta["dimensions"][0] and 0 <= b < d <= meta["dimensions"][1]
        assert a < c <= meta["dimensions"][0]
        high, low, width = paths(model, np.linspace(0, 1, 7))
        for path, key in ((high, "upper_px"), (low, "lower_px")):
            xy = np.array(meta[key])
            assert np.allclose(xy[:, 0], x0 + sign * w * np.linspace(0, 1, 7), atol=0.0001)
            assert np.allclose(xy[:, 1], y0 + w * path, atol=0.0001)
        assert np.allclose(meta["ink_px"], w * width, atol=0.0001)
        assert bool(model["lower_fans"]) == (meta["lower_state"] == "observed")
        assert meta["lower_state"] in {"observed", "obscured", "unresolved", "absent"}


@pytest.mark.parametrize("code", list(library()[0]))
def test_clip_blink_and_taper(code):
    m = template(code)
    u = np.linspace(0, 1, 241)
    rest = None
    for blink in (0, 0.25, 0.5, 0.75, 1):
        hi, lo, ink = paths(m, u, blink)
        assert np.all(hi <= lo + 1e-9) and ink.min() > 0
        if rest is None:
            rest = lo - hi
        assert np.allclose(lo - hi, rest * (1 - blink))
        layers = list(strips(m, blink))
        liner = next(a for k, a, b in layers if k == "liner")
        for key, group in (("fans", "fan"), ("lower_fans", "lower")):
            strokes = [(a, b) for k, a, b in layers if k == group]
            for (anchor, _dx, _dy, w), (a, b) in zip(m[key], strokes, strict=True):
                root = (a[0] + b[0]) * 0.5
                top, bottom, _ = paths(m, anchor, blink)
                expected = [anchor, bottom]
                if group == "fan":
                    edge = [np.interp(anchor, np.linspace(0, 1, len(x)), x) for x in liner.T]
                    expected = 0.52 * np.array([anchor, top]) + 0.48 * np.array(edge)
                assert np.allclose(root, expected)
                assert np.isclose(np.linalg.norm(a[0] - b[0]), w)
                assert np.allclose(a[-1], b[-1])
        for k, a, b in layers:
            if k in ("glint", "pupil", "rim", "iris"):
                assert blink < 1
                top, bot, _ = paths(m, a[:, 0], blink)
                assert np.all(a[:, 1] >= top - 1e-8) and np.all(b[:, 1] <= bot + 1e-8)


def test_actual_shape_not_a_recolor():
    observed = []
    for code in ("T07", "T19", "T31"):
        m = template(code)
        hi, lo, ink = paths(m, np.array([0.03, 0.5, 0.8]))
        observed.append(
            (round(lo[1] - hi[1], 3), round(ink[0], 4), round(ink[2], 4), len(m["lower_fans"]))
        )
        assert ink[0] < ink[2]
        assert draw(m).tobytes() != draw(m, blink=1).tobytes()
    assert all(len(set(x)) == 3 for x in zip(*observed, strict=True))
    m = template("T07")
    without = deepcopy(m)
    without["lower_fans"] = []
    assert draw(m).tobytes() != draw(without).tobytes()
    assert (
        packet({"left": m, "right": m}, 0)[1].shape
        != packet({"left": m, "right": without}, 0)[1].shape
    )


def test_portrait_selection_roundtrip():
    doc = yaml.safe_load((ROOT / "examples/portrait-layers.yaml").read_text())
    doc["portrait"]["eye_fit"]["left"] = {"template": "T19", "flare": 0.5, "upper_length": 0}
    resolved = Spec.from_dict(doc).to_dict()
    fit = resolved["portrait"]["eye_fit"]["left"]
    assert fit["template"] == "T19"
    assert controls(fit)["fans"] == []
    assert controls(fit)["flare"] == template("T19")["flare"] * 0.5
    assert Spec.from_dict(resolved).to_dict() == resolved
    assert "template" not in resolved["portrait"]["eye_fit"]["right"]
    assert "template" not in asdict(eye_fit({}, "left"))


@pytest.mark.parametrize(
    "invalid",
    [
        {"template": "unknown"},
        {"template": None},
        {"lower_length": -1},
        {"flare": float("nan")},
        {"iris_shift": 0.23},
        {"panels": []},
        {"slope_mix": True},
        {"liner": 0},
        {"travel": 0.2},
    ],
)
def test_no_unrecognized_or_mixed_controls(invalid):
    with pytest.raises(ValueError):
        eye_fit({"template": "T19", **invalid}, "left")


def test_blink_recipes_reproducible_and_pinned(tmp_path):
    for dest in ("a", "b"):
        root = tmp_path / dest
        save(root, "T19", "T37", [0, 0.5, 1.0])
        recipe = Recipe.model_validate_json((root / "metal.json").read_bytes())
        files = recipe.inputs(root)
        assert len({mesh(f)[:2] for f in files}) == 1
        assert len({f.read_bytes() for f in files}) == 3
    assert (tmp_path / "a/metal.json").read_bytes() == (root / "metal.json").read_bytes()
    files[0].write_bytes(files[1].read_bytes())
    with pytest.raises(ValueError, match="stale"):
        recipe.inputs(root)
    with pytest.raises(FileExistsError):
        save(root, "T19", None, [0])
    for invalid in ([], [float("nan")], [-0.5], [1.1], [0] * 49):
        with pytest.raises(ValueError):
            save(tmp_path / "reject", "T19", None, invalid)


@pytest.mark.blender
def test_ordinary_cli_template_blink(tmp_path):
    doc = yaml.safe_load((ROOT / "examples/portrait-layers.yaml").read_text())
    doc["portrait"]["eye_fit"] = {"left": {"template": "T19"}, "right": {"template": "T07"}}
    source = tmp_path / "actor.yaml"
    source.write_text(yaml.safe_dump(doc))
    subprocess.run(
        [
            sys.executable,
            "-m",
            "hamr.cli",
            "build",
            str(source),
            "--base",
            "portrait",
            "-f",
            "blend",
            "-o",
            str(tmp_path),
        ],
        check=True,
        timeout=120,
    )
    from hamr.blender_bridge.runner import resolve_blender

    check = """
import bpy
obj=next(o for o in bpy.data.objects if o.type=='MESH' and o.vertex_groups.get('Atlas.left.liner'))
assert obj.vertex_groups.get('Atlas.right.lower')
keys=obj.data.shape_keys.key_blocks
for i,v in enumerate([0,.5,1]):
    keys['blinkLeft'].value=v
    bpy.context.scene.frame_set(i+1)
    assert abs(keys['atlasHalfLeft'].value-(1-abs(2*v-1)))<.0001
    assert keys['atlasHalfRight'].value==0
"""
    subprocess.run(
        [
            resolve_blender(),
            "-b",
            "--factory-startup",
            "--disable-autoexec",
            "-t",
            "2",
            str(next(tmp_path.glob("*.blend"))),
            "--python-exit-code",
            "1",
            "--python-expr",
            check,
        ],
        check=True,
        timeout=90,
    )
