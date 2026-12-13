"""Blender worker for trusted local, metric assets. No script content comes from the JSON."""

import hashlib
import json
import runpy
import sys
from pathlib import Path

import bpy
import numpy as np


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def digest(x):
    return hashlib.sha256(json.dumps(x, sort_keys=True, allow_nan=False).encode()).hexdigest()


def stamp(x):
    return hashlib.sha256(np.rint(np.asarray(x) * 1e6).astype("<i8").tobytes()).hexdigest()


def vertices(o):
    pts = np.empty(len(o.data.vertices) * 3, dtype=np.float64)
    o.data.vertices.foreach_get("co", pts)
    return pts.reshape(-1, 3)


def world(o):
    m = np.array(o.matrix_world)
    return vertices(o) @ m[:3, :3].T + m[:3, 3]


def load_scene(src):
    bpy.ops.wm.open_mainfile(filepath=str(src), load_ui=False, use_scripts=False)
    s = bpy.context.scene
    require(
        not bpy.data.libraries and s.unit_settings.scale_length == 1, "use a local scene in metres"
    )
    s.frame_set(doc["frames"][0])
    require(s.camera and s.camera.name == doc["camera"], "camera mismatch")
    return s


def groups(o, face):
    slots = {m.name: i for i, m in enumerate(o.data.materials) if m}
    require({face["skin"], *face["follow"]} <= slots.keys(), "missing face material")
    selected = {slots[n] for n in face["follow"]}
    mask = np.zeros(len(o.data.vertices), bool)
    skin = np.zeros_like(mask)
    marks = np.zeros_like(mask)
    protected = np.zeros_like(mask)
    for p in o.data.polygons:
        if p.material_index == slots[face["skin"]]:
            skin[list(p.vertices)] = True
        elif p.material_index in selected:
            mask[list(p.vertices)] = True
            if o.data.materials[p.material_index].name in face["nose_marks"]:
                marks[list(p.vertices)] = True
        else:
            protected[list(p.vertices)] = True
    if face["bounds"]:
        lo, hi = face["bounds"]
        require(hi < len(mask), "skin indices out of range")
        skin[:lo] = False
        skin[hi + 1 :] = False
    mask |= skin
    require(skin.any() and not (mask & protected).any(), "empty patch or shared protected vertices")
    return mask, skin, marks


def projection(s):
    cam = s.camera
    w, h = doc["pixels"]
    require(
        cam.data.type == "ORTHO"
        and cam.data.sensor_fit == "HORIZONTAL"
        and not cam.data.shift_x
        and not cam.data.shift_y
        and s.render.pixel_aspect_x == s.render.pixel_aspect_y,
        "face edits require a centered horizontal-fit orthographic camera",
    )
    mat = cam.matrix_world.to_3x3().normalized()
    return np.array(mat) @ np.diag([1, -1, -1]) * (w / cam.data.ortho_scale), np.array(
        [w / 2, h / 2, 0.0]
    )


def smooth(t):
    t = np.clip(t, 0, 1)
    return t * t * (3 - 2 * t)


def rebind(s, mesh, skin, delta, name):
    """Transfer the nearest skin triangle's displacement to every hair in its root frame."""
    from mathutils import Vector
    from mathutils.bvhtree import BVHTree
    from mathutils.geometry import barycentric_transform

    obj = s.objects[name]
    require(
        obj.type == "CURVES" and not obj.modifiers and obj.data.users == 1 and not obj.data.surface,
        "vellus requires single-user free hair curves in the neutral pose",
    )
    source = [v.co.copy() for v in mesh.data.vertices]
    target = [Vector(np.array(v) + d) for v, d in zip(source, delta, strict=True)]
    mesh.data.calc_loop_triangles()
    triangles = [
        tuple(t.vertices) for t in mesh.data.loop_triangles if all(skin[i] for i in t.vertices)
    ]
    require(triangles, "need skin triangles")
    tree = BVHTree.FromPolygons(source, triangles, all_triangles=True)
    to_skin = mesh.matrix_world.inverted() @ obj.matrix_world
    to_curve = to_skin.inverted().to_3x3()
    moved = 0
    for strand in obj.data.curves:
        p = to_skin @ strand.points[0].position
        hit, _, i, dist = tree.find_nearest(p)
        require(hit is not None and dist < 0.008, "vellus root outside selected patch")
        triangle = triangles[i]
        new = barycentric_transform(
            hit, *[source[j] for j in triangle], *[target[j] for j in triangle]
        )
        d = to_curve @ (new - hit)
        if d.length < 1.0e-7:
            continue
        moved += 1
        for point in strand.points:
            point.position += d
    obj.data.update_tag()
    return moved


def face_fit(s, f):
    o = s.objects[f["object"]]
    require(o.type == "MESH" and o.data.users == 1, "need single-user face mesh")
    keys = o.data.shape_keys
    if not keys:
        o.shape_key_add(name="Basis")
        keys = o.data.shape_keys
    require(
        keys.use_relative and "Detail.Face" not in keys.key_blocks,
        "need unmodified relative face keys",
    )
    mask, skin, marks = groups(o, f)
    raw = world(o)
    e = o.evaluated_get(bpy.context.evaluated_depsgraph_get())
    require(
        len(e.data.vertices) == len(raw) and np.max(np.abs(world(e)[mask] - raw[mask])) < 0.00001,
        "fit the face at rest, without topology changes",
    )
    mat, offset = projection(s)
    p = (raw - np.array(s.camera.matrix_world.translation)) @ mat + offset
    ipd = f["eyes"][1][0] - f["eyes"][0][0]
    cx, cy = np.mean(f["eyes"], axis=0)
    nx, ny = f["nose"]
    x = (p[:, 0] - cx) / ipd
    z = (p[:, 1] - cy) / ipd
    u = (p[:, 0] - nx) / ipd
    v = (p[:, 1] - ny) / ipd
    drop = float(z[skin].max())
    require(0.55 < drop < 2.1, "invalid registration or neck included in patch")
    # Fit broad cheeks and the lower mandible separately. Protect the eye line.
    blend = smooth((z - 0.37) / 0.55)
    scale = (f["cheek_scale"] - 1) * (1 - blend) + (f["mandible_scale"] - 1) * blend
    dx = x * scale * smooth((z - 0.08) / 0.4) * smooth((np.abs(x) - 0.22) / 0.48)
    dz = np.clip((z - 0.15) / (drop - 0.15), 0, 1) * f["chin_shift"]
    # Local alar span and projection are independent. Depth pivots at the nasal base.
    wings = skin & (np.abs(v) < 0.075) & (np.abs(u) > 0.17) & (np.abs(u) < 0.34)
    require(wings.any(), "no nose support on registered face")
    base = np.percentile(p[wings, 2], 22)
    # A short blend above a moved tip can compress the bridge into a shelf.
    # Extend the depth and vertical transition independently of the width of the alae.
    lateral = 1 - smooth((np.abs(u) - 0.08) / 0.23)
    falloff = lateral * (1 - smooth((np.abs(v) - 0.05) / 0.21))
    front = smooth((base + 0.22 * ipd - p[:, 2]) / (0.20 * ipd))
    weight = falloff * front
    width_weight = weight
    if "bridge_ipd" in f:
        upper = lateral * (1 - smooth((-v - 0.05) / f["bridge_ipd"]))
        weight = np.where(v < 0, upper * front, weight)
    dz += weight * f["nose_shift"]
    if f["warmth"]:
        attr = o.data.color_attributes.get(f["paint_layer"])
        require(
            attr and attr.domain == "POINT" and attr.data_type == "FLOAT_COLOR",
            "need point float color",
        )
        colors = np.empty(4 * len(mask))
        attr.data.foreach_get("color", colors)
        backup = o.data.color_attributes.new("Detail.Original", "FLOAT_COLOR", "POINT")
        backup.data.foreach_set("color", colors)
        amount = np.exp(-((u / 0.067) ** 2 + ((v - 0.019) / 0.065) ** 2)) * front * skin
        colors.reshape(-1, 4)[:, :3] *= 1 - np.outer(amount, [0.022, 0.41, 0.39]) * f["warmth"]
        o.data.color_attributes[f["paint_layer"]].data.foreach_set("color", colors)
    dx += width_weight * u * (f["nose_scale"] - 1)
    dy = (p[:, 2] - base) * weight * (f["projection_scale"] - 1)
    # Authored short ink/glint strokes can be softened without changing a shared lip shader.
    detail = marks & (np.abs(v) < 0.115) & (np.abs(u) < 0.155)
    if f["mark_strength"] < 1 and f["nose_marks"]:
        require(detail.any(), "no marked nose detail in patch")
        dy[detail] += (1 - f["mark_strength"]) * 0.058 * ipd
    delta = (
        np.column_stack((dx * ipd, dz * ipd, dy))
        @ np.linalg.inv(mat)
        @ np.linalg.inv(np.array(o.matrix_world)[:3, :3]).T
    )
    delta[~mask] = 0
    delta[np.abs(delta) < 1.0e-9] = 0
    moved = rebind(s, o, skin, delta, f["vellus"]) if f.get("vellus") else 0
    key = o.shape_key_add(name="Detail.Face", from_mix=False)
    for i in np.flatnonzero(np.linalg.norm(delta, axis=1) > 1e-8):
        key.data[int(i)].co = np.array(keys.key_blocks[0].data[int(i)].co) + delta[i]
    key.value = 1.0
    o.data.update()
    return dict(
        rebound_hairs=moved,
        edited_vertices=int(np.count_nonzero(np.linalg.norm(delta, axis=1) > 1e-8)),
        marks=int(detail.sum()),
        nose_pivot_px=float(base),
        chin_drop_ipd=drop,
    )


def evaluate(s, applied):
    f = doc["portrait"]
    names = set(doc["protected"]) | {item["object"] for item in doc["surfaces"]}
    if f:
        names.add(f["object"])
    protected = {}
    tracking = {}
    shapes = {}
    local = {}
    for frame in doc["frames"]:
        s.frame_set(frame)
        dg = bpy.context.evaluated_depsgraph_get()
        safe = protected[str(frame)] = {}
        for name in sorted(names):
            o = s.objects[name]
            e = o.evaluated_get(dg)
            if e.type == "MESH":
                p = world(e)
                if f and f["object"] == name:
                    mask, skin, _ = groups(o, f)
                    safe[name] = stamp(p[~mask])
                    mat, offset = projection(s)
                    q = (p - np.array(s.camera.matrix_world.translation)) @ mat + offset
                    shapes[str(frame)] = dict(
                        skin=stamp(p[skin]), all=stamp(p), chin_y=float(np.max(q[skin, 1]))
                    )
                    if f.get("vellus"):
                        fuzz = s.objects[f["vellus"]].evaluated_get(dg)
                        shapes[str(frame)]["vellus"] = stamp(
                            [p.position[:] for p in fuzz.data.points]
                        )
                    if f["paint_layer"]:
                        colors = np.empty(4 * len(mask))
                        o.data.color_attributes[f["paint_layer"]].data.foreach_get("color", colors)
                        shapes[str(frame)]["paint"] = stamp(colors)
                else:
                    safe[name] = stamp(p)
                    if name in braids:
                        a = vertices(e)
                        if name not in local:
                            local[name] = a
                        require(
                            a.shape == local[name].shape
                            and np.max(np.abs(a - local[name])) < 0.000001,
                            "deforming trim needs surface binding: " + name,
                        )
                        if applied and do_geo:
                            obj = s.objects["Fibre." + name]
                            require(obj.parent == o, "missing parent")
                            error = float(
                                np.max(
                                    np.abs(
                                        np.array(obj.evaluated_get(dg).matrix_world)
                                        - np.array(e.matrix_world)
                                    )
                                )
                            )
                            require(error < 1e-6, "trim attachment drift")
                            tracking.setdefault(name, []).append(error)
            elif e.type == "CURVES":
                safe[name] = stamp([p.position[:] for p in e.data.points])
            elif e.type == "CURVE":
                safe[name] = stamp(
                    [
                        p.co[:3]
                        for spline in e.data.splines
                        for p in [*spline.points, *spline.bezier_points]
                    ]
                )
            else:
                raise ValueError("unsupported protected object " + name)
    s.frame_set(doc["frames"][0])
    return dict(protected=protected, shape=shapes, tracking=tracking)


def inspect(s):
    result = evaluate(s, True)
    if doc["surfaces"]:
        result.update(textile["inspect_textile"](s, doc))
    else:
        result.update(surfaces=[], fibres={})
    return result


def run():
    s = load_scene(request["scene"])
    if request["build"]:
        before = evaluate(s, False)
        changed = face_fit(s, doc["portrait"]) if doc["portrait"] else {}
        stats = textile["apply_textile"](s, doc) if doc["surfaces"] else {}
        actual = inspect(s)
        require(actual["protected"] == before["protected"], "protected geometry changed")
        path = root / "result.blend"
        bpy.ops.wm.save_as_mainfile(filepath=str(path), compress=True, relative_remap=False)
        saved = inspect(load_scene(path))
        require(saved == actual, "reload mismatch")
        data = dict(saved=saved, baseline=before, changes=changed, authoring=stats)
    else:
        data = dict(saved=inspect(s))
    with (root / "observed.json").open("x") as fp:
        json.dump(data, fp, indent=2, allow_nan=False)


if __name__ == "__main__":
    path = Path(sys.argv[-1])
    root = path.parent
    request = json.loads(path.read_text())
    doc = request["doc"]
    braids = {b["object"] for b in doc["braids"]}
    do_geo = doc["geometry"] and doc["lod"] == "macro"
    if doc["surfaces"]:
        textile = runpy.run_path(str(Path(__file__).with_name("textile.py")))
    run()
