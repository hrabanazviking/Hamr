"""Blender-only worker. Input is a validated local request. No expression evaluation."""

import hashlib
import json
import math
import sys
from pathlib import Path

import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector


def require(ok, why):
    if not ok:
        raise ValueError(why)


def digest(data):
    return hashlib.sha256(
        json.dumps(data, separators=(",", ":"), allow_nan=False).encode()
    ).hexdigest()


def vector(v):
    return [round(x * 1e6) for x in v]


def matrix(m):
    return [vector(v) for v in m]


def read_scene(path):
    bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=False, use_scripts=False)
    s = bpy.context.scene
    require(not bpy.data.libraries, "use a local, self-contained master")
    require(s.unit_settings.scale_length == 1, "expected one Blender unit per metre")
    s.frame_set(asset["poses"][0])
    return s


def objects(scene):
    rig = scene.objects.get(asset["rig"])
    require(rig and rig.type == "ARMATURE" and len(rig.data.bones) > 0, "missing skeleton")
    targets = {}
    for name in asset["body"] + asset.get("fittings", []):
        o = scene.objects.get(name)
        require(
            o and o.type == "MESH" and o.data.vertices and o.data.polygons, "invalid mesh " + name
        )
        require(
            o.data.users == 1 and abs(o.matrix_world.determinant()) > 1e-9,
            "shared or singular mesh " + name,
        )
        require(
            not o.data.shape_keys or o.data.shape_keys.use_relative,
            "absolute shape keys unsupported",
        )
        targets[name] = o
    protected = {
        o.name: o
        for o in scene.objects
        if o.type == "MESH" and any(m.type == "ARMATURE" and m.object == rig for m in o.modifiers)
    }
    return rig, targets, {**protected, **targets}


def structure(o):
    m = o.data
    blocks = m.shape_keys.key_blocks if m.shape_keys else []

    def pos(coordinates):
        return digest([list(v.co) for v in coordinates])

    return dict(
        vertices=len(m.vertices),
        faces=len(m.polygons),
        topology=digest(
            [[list(e.vertices) for e in m.edges], [list(p.vertices) for p in m.polygons]]
        ),
        basis=pos(blocks[0].data if blocks else m.vertices),
        uv={uv.name: digest([list(v.uv) for v in uv.data]) for uv in m.uv_layers},
        groups=[g.name for g in o.vertex_groups],
        weights=digest([[(g.group, g.weight) for g in v.groups] for v in m.vertices]),
        bound=sum(bool(v.groups) for v in m.vertices),
        parent=o.parent.name if o.parent else None,
        modifiers=[
            (
                mod.type,
                mod.object.name if getattr(mod, "object", None) else None,
                getattr(mod, "vertex_group", None),
            )
            for mod in o.modifiers
        ],
        keys={k.name: pos(k.data) for k in list(blocks)[1:] if not k.name.startswith("Fit.")},
    )


def smooth(a):
    t = min(max(a, 0), 1)
    return t * t * (3 - 2 * t)


def deform(targets, values):
    changes = {}
    for c in asset["controls"]:
        name = c["name"]
        if values is not None and name not in values:
            continue
        rows = changes[name] = {}
        axis = "xyz".index(c["axis"])
        for target in c["targets"]:
            o = targets[target]
            keyname = "Fit." + name
            keys = o.data.shape_keys
            require(
                not keys or keyname not in keys.key_blocks, "occupied shape-key name " + keyname
            )
            base = keys.key_blocks[0].data if keys else o.data.vertices
            inverse = o.matrix_world.to_3x3().inverted()
            counts = rows[target] = {"positive": 0, "negative": 0, "midline": 0}
            if values is not None:
                if not keys:
                    o.shape_key_add(name="Basis", from_mix=False)
                base = o.data.shape_keys.key_blocks[0].data
                key = o.shape_key_add(name=keyname, from_mix=False)
                require(key.name == keyname, "truncated key name")
                key.relative_key = o.data.shape_keys.key_blocks[0]
                key.slider_min = -c["limit"]
                key.slider_max = c["limit"]
                key.value = values[name]
            active = 0
            for i, v in enumerate(base):
                p = o.matrix_world @ v.co
                weight = math.prod(
                    smooth(min(x - lo, hi - x) / f)
                    for x, lo, hi, f in zip(p, c["lower"], c["upper"], c["feather"], strict=True)
                )
                rel = p.x - asset["midline"]
                if c["side"] != "both":
                    signed = rel if c["side"] == "positive" else -rel
                    weight *= smooth(signed / c["feather"][0])
                if c["operation"] == "scale":
                    weight *= p[axis] - c["origin"]
                if abs(weight) < 1e-10:
                    continue
                active += 1
                if values is not None:
                    delta = Vector()
                    delta[axis] = weight
                    key.data[i].co = v.co + inverse @ delta
                    if abs(weight * values[name]) > 1e-7:
                        counts["positive" if rel > 0 else "negative" if rel < 0 else "midline"] += 1
            require(active > 0, "empty channel region: " + name + " / " + target)
            if values is not None:
                o.data.update()
    return changes


def observe(scene):
    rig, targets, protected = objects(scene)
    inv = {n: structure(o) for n, o in protected.items()}
    bones = [
        (
            b.name,
            b.parent.name if b.parent else None,
            b.use_deform,
            matrix(b.matrix_local),
            vector(b.tail_local),
        )
        for b in rig.data.bones
    ]
    summary = dict(name=rig.name, bones=len(bones), rest=digest(bones), pose={})
    evaluated = {}
    marks = {}
    values = {}
    if resolved:
        for name, o in targets.items():
            if o.data.shape_keys:
                values[name] = {
                    k.name: round(k.value, 7)
                    for k in o.data.shape_keys.key_blocks
                    if k.name.startswith("Fit.")
                }
    for f in asset["poses"]:
        scene.frame_set(f)
        graph = bpy.context.evaluated_depsgraph_get()
        arm = rig.evaluated_get(graph)
        summary["pose"][str(f)] = digest(
            [matrix(arm.matrix_world)] + [matrix(p.matrix) for p in arm.pose.bones]
        )
        arrays = {}
        for n, o in protected.items():
            e = o.evaluated_get(graph)
            arrays[n] = [e.matrix_world @ v.co for v in e.data.vertices]
        evaluated[str(f)] = {n: digest([vector(v) for v in vs]) for n, vs in arrays.items()}
        ref = resolved and resolved["document"]["reference"]
        if ref and f == ref["frame"]:
            w, h = resolved["size"]
            cam = scene.objects.get(ref["camera"])
            require(
                cam and cam.type == "CAMERA" and cam.data.type in {"PERSP", "ORTHO"},
                "invalid camera",
            )
            cam = cam.evaluated_get(graph)
            render = scene.render
            old = (render.resolution_x, render.resolution_y)
            require(render.pixel_aspect_x == render.pixel_aspect_y, "square pixels required")
            render.resolution_x = w
            render.resolution_y = h
            for m in ref["marks"]:
                coords = arrays[m["object"]]
                require(m["vertex"] < len(coords), "missing evaluated vertex")
                x, y, z = world_to_camera_view(scene, cam, coords[m["vertex"]])
                require(
                    cam.data.clip_start < z < cam.data.clip_end, "landmark outside clipping range"
                )
                xy = [round(x * w, 4), round((1 - y) * h, 4)]
                marks[m["id"]] = dict(xy=xy, error_px=round(math.dist(xy, m["xy"]), 4))
            render.resolution_x, render.resolution_y = old
    scene.frame_set(asset["poses"][0])
    return dict(
        rig=summary,
        meshes={
            n: {k: r[k] for k in ("vertices", "faces", "bound", "groups")} for n, r in inv.items()
        },
        invariants=dict(rig=summary, meshes=inv),
        evaluated=evaluated,
        landmarks=marks,
        key_values=values,
    )


def run():
    scene = read_scene(request["source"])
    rig, targets, _ = objects(scene)
    if request["fit"]:
        before = observe(scene)
        changes = deform(targets, request["fit"]["values"])
        actual = observe(scene)
        require(actual["invariants"] == before["invariants"], "structure changed")
        for n in targets:
            active = any(
                n in c["targets"] and request["fit"]["values"].get(c["name"], 0)
                for c in asset["controls"]
            )
            moved = any(
                actual["evaluated"][f][n] != before["evaluated"][f][n] for f in actual["evaluated"]
            )
            require(moved == active, "inactive fit or unintended coupled movement: " + n)
        result = work / "result.blend"
        bpy.ops.wm.save_as_mainfile(filepath=str(result), compress=True, relative_remap=False)
        saved = observe(read_scene(result))
        require(saved == actual, "geometry or binding changed after reload")
        actual.update(changed=changes, before_marks=before["landmarks"], before=before["evaluated"])
    else:
        if not resolved:
            deform(targets, None)
        actual = observe(scene)
    if resolved:
        for c in asset["controls"]:
            name = c["name"]
            if name in resolved["document"]["values"]:
                for n in c["targets"]:
                    value = actual["key_values"][n]["Fit." + name]
                    require(
                        abs(value - resolved["document"]["values"][name]) < 1e-6,
                        "incorrect key value",
                    )
    with (work / "observed.json").open("x") as stream:
        json.dump(actual, stream, indent=2, allow_nan=False)


if __name__ == "__main__":
    path = Path(sys.argv[-1])
    work = path.parent
    request = json.loads(path.read_text())
    asset = request["asset"]
    record = work / "resolved.json"
    resolved = json.loads(record.read_text()) if record.exists() else None
    run()
