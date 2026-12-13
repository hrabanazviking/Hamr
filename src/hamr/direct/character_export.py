"""Blender-only writer. One world-space draw stream, no image inputs."""

import hashlib
import json
import math
import struct
import sys
import time
from pathlib import Path

import bpy
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree


def read(seq, attr, n, dtype=np.float32):
    a = np.empty((len(seq), n), dtype=dtype)
    seq.foreach_get(attr, a.ravel())
    return a


def unit(x):
    return x / np.maximum(1e-12, np.linalg.norm(x, axis=-1, keepdims=True))


def tube(data):
    p = read(data.attributes["position"].data, "vector", 3)
    r = read(data.attributes["radius"].data, "value", 1)
    lengths = np.array([len(c.points) for c in data.curves])
    if lengths.min() < 2 or (r < 0).any() or len(data.materials) != 1:
        raise ValueError("need positive-radius single-material strands")
    ends = np.cumsum(lengths) - 1
    starts = ends - lengths + 1
    i = np.arange(len(p))
    prev = i - 1
    prev[starts] = starts
    nxt = i + 1
    nxt[ends] = ends
    t = unit(p[nxt] - p[prev])
    # Minimal twist across consecutive points. Use a stable root axis per strand.
    axis = np.eye(3)[np.argmin(abs(t[starts]), axis=1)]
    u = np.zeros_like(p)
    u[starts] = unit(np.cross(t[starts], axis))
    for j in range(1, int(lengths.max())):
        ix = starts[lengths > j] + j
        u[ix] = unit(np.cross(t[ix], np.cross(u[ix - 1], t[ix])))
    v = np.cross(t, u)
    normals = np.stack([u, v, -u, -v], axis=1).reshape(-1, 3)
    coords = np.repeat(p, 4, axis=0) + normals * np.repeat(r, 4, axis=0)
    a = (i[nxt != i, None] * 4 + np.arange(4)).ravel()
    b = np.where(a % 4 == 3, a - 3, a + 1)
    tri = np.stack([np.c_[a, b, a + 4], np.c_[b, b + 4, a + 4]], 1).reshape(-1, 3)
    return coords, tri, normals[tri.ravel()], np.zeros(len(tri), int), None


def mesh(data):
    xyz = read(data.vertices, "co", 3)
    tri = read(data.loop_triangles, "vertices", 3, np.int32)
    loops = read(data.loop_triangles, "loops", 3, np.int32).ravel()
    normals = read(data.corner_normals, "vector", 3)[loops]
    mat = read(data.loop_triangles, "material_index", 1, np.int32).ravel()
    attr = data.color_attributes.get("Paint")
    paint = None
    if attr:
        if attr.domain != "POINT":
            raise ValueError("unsupported paint")
        paint = read(attr.data, "color", 4)[:, :3]
    return xyz, tri, normals, mat, paint


def packet(path, objects, shot, cam, palette, actor):
    parts = []
    indices = []
    normals = []
    colors = []
    records = {}
    count = 0
    eye = None
    hairs = None
    lashes = []
    offroot = []
    roots = []
    pface = None
    for o in objects:
        d = o.data
        if o.type == "MESH":
            xyz, tri, n, slot, paint = mesh(d)
        else:
            xyz, tri, n, slot, paint = tube(d)
        if not len(tri):
            raise ValueError("no geometry " + o.name)
        mats = [s.material for s in o.material_slots]
        mid = np.array([palette.index(m.name) for m in mats])[slot]
        rgb = np.array([tuple(m.diffuse_color[:3]) for m in mats])[slot].repeat(3, 0)
        if paint is not None:
            rgb *= paint[tri.ravel()]
        world = np.array(o.matrix_world)
        p = (xyz @ world[:3, :3].T + world[:3, 3]).astype("<f4")
        normal = unit(n @ np.linalg.inv(world[:3, :3]))
        if not (np.isfinite(p).all() and np.isfinite(normal).all() and np.isfinite(rgb).all()):
            raise ValueError("nonfinite attribute")
        parts.append(p)
        indices.append(np.c_[tri + count, mid].astype("<u4"))
        colors.append(np.c_[rgb, np.ones(len(rgb))].astype("<f4"))
        normals.append(np.c_[normal, np.ones(len(n))].astype("<f4"))
        count += len(p)
        rec = records[o.name] = dict(
            vertices=len(p),
            triangles=len(tri),
            xyz=hashlib.sha256(p).hexdigest(),
            slots={m.name: int((slot == k).sum()) for k, m in enumerate(mats) if (slot == k).any()},
        )
        if o.type == "CURVES":
            rec["strands"] = len(d.curves)
            if "lid_vertex" in d.attributes and "lid_fraction" in d.attributes:
                points = np.array([c.first_point_index for c in d.curves])
                iv = read(d.attributes["lid_vertex"].data, "value", 1, np.int32).ravel()
                frac = read(d.attributes["lid_fraction"].data, "value", 1).reshape(-1, 1)
                positions = read(d.attributes["position"].data, "vector", 3)[points]
                roots.append((o.name, iv, frac, positions @ world[:3, :3].T + world[:3, 3]))
                lashes.append(BVHTree.FromPolygons(p.tolist(), tri.tolist(), all_triangles=True))
                roots_world = np.repeat(
                    roots[-1][-1], [len(c.points) * 4 for c in d.curves], axis=0
                )
                distant = (np.linalg.norm(p - roots_world, axis=1)[tri] > 0.0005).all(axis=1)
                if distant.any():
                    offroot.append(
                        BVHTree.FromPolygons(p.tolist(), tri[distant].tolist(), all_triangles=True)
                    )
        if o.name == actor:
            # Explicit diagnostic only on meshes with named portrait layers.
            def tree(names, slot=slot, mats=mats, p=p, tri=tri):
                sel = np.isin(slot, [j for j, m in enumerate(mats) if m.name in names])
                if sel.any():
                    return BVHTree.FromPolygons(p.tolist(), tri[sel].tolist(), all_triangles=True)

            pface = p
            eye = tree(["Iris", "Ivory", "Pupil"])
            hairs = tree(["Hair"])
    for name, iv, frac, pos in roots:
        reference = pface[iv] * (1 - frac) + pface[iv + 1] * frac
        records[name]["max_root_error_mm"] = float(
            np.max(np.linalg.norm(reference - pos, axis=1)) * 1000
        )
    ntri = sum(map(len, indices))
    if ntri > 1500000 or count > 2500000:
        raise ValueError("packet too large")
    w, h = shot["width"], shot["height"]
    span = shot["span"]
    projection = np.diag([2 / span, 2 * w / h / span, -1 / 7.9, 1.0])
    projection[2, 3] = -0.1 / 7.9
    clip = projection @ np.linalg.inv(cam)
    with path.open("xb") as f:
        f.write(struct.pack("<4I", w, h, count, ntri))
        f.write(clip.astype("<f4").tobytes())
        for blocks in (parts, indices, normals, colors):
            for block in blocks:
                f.write(block.tobytes())
    return dict(
        shot=shot,
        camera=cam.tolist(),
        clip=clip.tolist(),
        triangles=ntri,
        vertices=count,
        objects=records,
        lash_eye_offroot=sum(len(eye.overlap(g)) for g in offroot) if eye and offroot else None,
        lash_eye_pairs=sum(len(eye.overlap(g)) for g in lashes) if eye and lashes else None,
        eye_hair_crossings=len(eye.overlap(hairs)) if eye and hairs else None,
        digest=hashlib.sha256(path.read_bytes()).hexdigest(),
    )


def main(base):
    job = json.loads((base / "job.json").read_text())
    doc = job["brief"]
    bpy.ops.wm.open_mainfile(filepath=job["scene"], load_ui=False, use_scripts=False)
    s = bpy.context.scene
    if bpy.data.libraries or abs(s.render.fps / s.render.fps_base - doc["fps"]) > 0.001:
        raise ValueError("need local scene at recorded fps")
    rig = s.objects[doc["rig"]]
    bone = rig.pose.bones[doc["bone"]]
    saved = bone.matrix_basis.copy()
    keys = s.objects[doc["face"]].data.shape_keys.key_blocks
    frames = []
    palette = sorted(m.name for m in bpy.data.materials if m.users)
    if len(palette) > 224:
        raise ValueError("ID palette exceeds capacity")
    for i, shot in enumerate(doc["shots"]):
        start = time.monotonic()
        bone.matrix_basis = saved
        s.frame_set(shot["frame"])
        for k in doc["keys"]:
            keys[k].value = shot["blink"]
        bpy.context.view_layer.update()
        initial = rig.matrix_world @ bone.matrix
        target = Matrix.Rotation(math.radians(shot["head"]), 4, "Z") @ initial
        target.translation = initial.translation
        bone.matrix = rig.matrix_world.inverted() @ target
        bpy.context.view_layer.update()
        dg = bpy.context.evaluated_depsgraph_get()
        if any(k.is_instance for k in dg.object_instances):
            raise ValueError("realize instances first")
        visible = []
        for obj in s.objects:
            if (
                obj.hide_render
                or not obj.visible_camera
                or obj.type in ("EMPTY", "LIGHT", "ARMATURE", "CAMERA")
            ):
                continue
            if obj.type not in ("MESH", "CURVES") or not obj.visible_get():
                raise ValueError("unsupported render object " + obj.name)
            visible.append(obj.evaluated_get(dg))
        a = math.radians(shot["angle"])
        center = Vector(shot["center"])
        loc = center + Vector((4 * math.sin(a), -4 * math.cos(a), 0))
        cam = (center - loc).to_track_quat("-Z", "Y").to_matrix().to_4x4()
        cam.translation = loc
        row = packet(base / f"{i:03}.bin", visible, shot, np.array(cam), palette, doc["face"])
        row["head_matrix"] = [list(v) for v in rig.matrix_world @ bone.matrix]
        row["blink"] = [keys[k].value for k in doc["keys"]]
        if max(abs(k - shot["blink"]) for k in row["blink"]) > 1e-5:
            raise ValueError("blink was overridden")
        row["seconds"] = time.monotonic() - start
        print(i, len(visible), row["triangles"], row["seconds"], flush=True)
        frames.append(row)
    (base / "geometry.json").write_text(
        json.dumps(
            dict(blender=bpy.app.version_string, palette=palette, frames=frames), allow_nan=False
        )
    )


if __name__ == "__main__":
    main(Path(sys.argv[-1]))
