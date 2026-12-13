"""Check a registered Blender camera and protected mesh subset across two saved scenes."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from array import array
from pathlib import Path

PREFIX = "ASTRALLY_CAPTURE "
EPS = 1e-5


def vector(matrix):
    return [round(float(x), 7) for row in matrix for x in row]


def mesh_hash(obj):
    h = hashlib.sha256()
    mesh = obj.to_mesh()
    try:
        for collection, prop, dtype, stride in (
            (mesh.vertices, "co", "f", 3),
            (mesh.edges, "vertices", "i", 2),
            (mesh.loops, "vertex_index", "i", 1),
            (mesh.polygons, "loop_total", "i", 1),
        ):
            vals = array(dtype, [0]) * (stride * len(collection))
            collection.foreach_get(prop, vals)
            h.update(len(vals).to_bytes(8, "big"))
            if sys.byteorder != "little":
                vals.byteswap()
            h.update(vals.tobytes())
    finally:
        obj.to_mesh_clear()
    return h.hexdigest()


def capture(frames, anchors):
    import bpy
    scene = bpy.context.scene
    render = scene.render
    if render.use_border or render.use_multiview:
        raise ValueError("Disable render border and multiview for matched captures")
    if any(not scene.frame_start <= f <= scene.frame_end for f in frames):
        raise ValueError("A requested frame is outside the scene range")
    rubrics = {
        "gate": [render.resolution_x, render.resolution_y,
                 render.resolution_percentage, render.pixel_aspect_x, render.pixel_aspect_y],
        "timing": [render.fps, render.fps_base],
        "color": [scene.display_settings.display_device,
                  scene.view_settings.view_transform, scene.view_settings.look,
                  scene.view_settings.exposure, scene.view_settings.gamma],
    }
    records = {}
    for frame in frames:
        scene.frame_set(frame)
        dg = bpy.context.evaluated_depsgraph_get()
        if not scene.camera or scene.camera.data.type not in {"PERSP", "ORTHO"}:
            raise ValueError(f"Frame {frame} needs a perspective or orthographic camera")
        camera = scene.camera.evaluated_get(dg)
        projection = camera.calc_matrix_camera(
            dg, x=render.resolution_x, y=render.resolution_y,
            scale_x=render.pixel_aspect_x, scale_y=render.pixel_aspect_y,
        )
        result = {"camera": vector(camera.matrix_world),
                  "projection": vector(projection), "anchors": {}}
        for name in anchors:
            obj = scene.objects.get(name)
            if obj is None or obj.type != "MESH":
                raise ValueError(f"Missing protected mesh: {name}")
            obj = obj.evaluated_get(dg)
            result["anchors"][name] = {"matrix": vector(obj.matrix_world), "mesh": mesh_hash(obj)}
        records[str(frame)] = result
    return {"schema": 1, "settings": rubrics, "frames": records}


def validate(c):
    if c["schema"] != 1 or not c["frames"] or set(c["settings"]) != {"gate", "timing", "color"}:
        raise ValueError("Unexpected schema or no frame/settings evidence")
    sets = set()
    for frame, state in c["frames"].items():
        if str(int(frame)) != frame or not state["anchors"]:
            raise ValueError("Invalid frame key or empty protected subset")
        sets.add(tuple(sorted(state["anchors"])))
        for values in (state["camera"], state["projection"],
                       *(a["matrix"] for a in state["anchors"].values())):
            if len(values) != 16 or not all(type(x) in (float, int) and math.isfinite(x) for x in values):
                raise ValueError("Invalid camera or transform matrix")
        for anchor in state["anchors"].values():
            if len(anchor["mesh"]) != 64 or any(x not in "0123456789abcdef" for x in anchor["mesh"]):
                raise ValueError("Invalid protected mesh hash")
    if len(sets) != 1:
        raise ValueError("Inconsistent protected subset across frames")
    return c


def compare(a, b):
    validate(a)
    validate(b)
    issues = []
    if a["settings"] != b["settings"]:
        issues.append("Camera image gate, timing or display settings differ")
    if a["frames"].keys() != b["frames"].keys():
        issues.append("Sampled frames differ")
    def different(x, y):
        return any(abs(v-w) > EPS for v, w in zip(x, y))
    for f in sorted(a["frames"].keys() & b["frames"].keys(), key=int):
        u, v = a["frames"][f], b["frames"][f]
        for key in ("camera", "projection"):
            if different(u[key], v[key]):
                issues.append(f"frame {f}: {key} differs")
        if u["anchors"].keys() != v["anchors"].keys():
            issues.append(f"frame {f}: protected mesh names differ")
        for name in sorted(u["anchors"].keys() & v["anchors"].keys()):
            p, q = u["anchors"][name], v["anchors"][name]
            if p["mesh"] != q["mesh"] or different(p["matrix"], q["matrix"]):
                issues.append(f"frame {f}: protected mesh {name} differs")
    return issues


def load_capture(path):
    with Path(path).open(encoding="utf-8") as stream:
        lines = [s[len(PREFIX):] for s in stream if s.startswith(PREFIX)]
    if len(lines) != 1:
        raise ValueError(f"{path}: expected exactly one capture record")
    return json.loads(lines[0])


def main(argv):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="op", required=True)
    save = sub.add_parser("capture")
    save.add_argument("--frames", required=True)
    save.add_argument("--anchor", action="append", required=True)
    chk = sub.add_parser("compare")
    chk.add_argument("baseline")
    chk.add_argument("candidate")
    args = parser.parse_args(argv)
    try:
        if args.op == "capture":
            frames = [int(f) for f in args.frames.split(",")]
            if not 1 <= len(frames) <= 64 or len(frames) != len(set(frames)):
                raise ValueError("Choose 1–64 unique frames")
            if len(args.anchor) != len(set(args.anchor)) or len(args.anchor) > 64:
                raise ValueError("Choose up to 64 unique protected meshes")
            data = validate(capture(sorted(frames), args.anchor))
            print(PREFIX + json.dumps(data, allow_nan=False, sort_keys=True))
            return 0
        problems = compare(load_capture(args.baseline), load_capture(args.candidate))
        if problems:
            for problem in problems:
                print(problem, file=sys.stderr)
            return 1
        print("Matched: sampled camera, projection, timing, display settings and protected meshes.")
        return 0
    except (KeyError, TypeError, AttributeError, ValueError, OSError, RuntimeError) as exc:
        print(f"Audit unavailable: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    argv = sys.argv
    raise SystemExit(main(argv[argv.index("--") + 1:] if "--" in argv else argv[1:]))
