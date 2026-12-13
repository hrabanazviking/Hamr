"""Run via Blender only. One saved costume scene, evaluated across locked cameras."""

import json
import math
import sys
from itertools import combinations
from pathlib import Path

import bpy
import numpy as np
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Euler, Vector
from mathutils.bvhtree import BVHTree


def need(ok, message):
    if not ok:
        raise ValueError(message)


class Mesh:
    def __init__(self, o, dg):
        self.o = o
        obj = o.evaluated_get(dg)
        self.m = obj.data
        self.m.calc_loop_triangles()
        self.points = [obj.matrix_world @ v.co for v in self.m.vertices]
        self.faces = [list(f.vertices) for f in self.m.loop_triangles]
        need(self.faces and len(self.faces) <= 2_000_000, f"{o.name}: empty or oversized mesh")
        self.tree = BVHTree.FromPolygons(self.points, self.faces, all_triangles=True)
        self.xyz = np.asarray(self.points)
        self.edges = np.array([list(e.vertices) for e in self.m.edges])
        self.lengths = np.linalg.norm(
            self.xyz[self.edges[:, 0]] - self.xyz[self.edges[:, 1]], axis=1
        )
        self.lo = self.xyz.min(axis=0)
        self.hi = self.xyz.max(axis=0)
        from collections import Counter

        usage = Counter(tuple(sorted((f[j - 1], f[j]))) for f in self.faces for j in range(3))
        self.closed = all(n == 2 for n in usage.values())


def topology(m):
    """Count connected shells, boundary loops and handles of orientable triangle meshes."""
    from collections import Counter, defaultdict

    directed = Counter((f[j - 1], f[j]) for f in m.faces for j in range(3))
    graph = defaultdict(set)
    boundaries = defaultdict(set)
    for (a, b), n in directed.items():
        if n != 1 or a == b:
            raise ValueError("nonmanifold edges or inconsistent winding")
        graph[a].add(b)
        graph[b].add(a)
        if (b, a) not in directed:
            boundaries[a].add(b)
            boundaries[b].add(a)
    if len(graph) != len(m.points) or any(len(v) != 2 for v in boundaries.values()):
        raise ValueError("loose vertices or branched boundary")

    def count(g):
        unseen = set(g)
        groups = 0
        while unseen:
            groups += 1
            todo = [unseen.pop()]
            while todo:
                neighbors = g[todo.pop()] & unseen
                unseen.difference_update(neighbors)
                todo.extend(neighbors)
        return groups

    n = count(graph)
    loops = count(boundaries)
    chi = len(graph) - sum(map(len, graph.values())) // 2 + len(m.faces)
    twice = 2 * n - loops - chi
    if twice < 0 or twice % 2:
        raise ValueError("inconsistent Euler characteristic")
    return dict(components=n, boundaries=loops, genus=twice // 2)


def section(meshes, own, origin, direction):
    """The nearest surface of each part and the next hit of that same object."""
    hits = {}
    for name, mesh in meshes.items():
        point, _, _, dist = mesh.tree.ray_cast(origin, direction)
        if point is None:
            continue
        pid = own[name]["id"]
        if pid in hits and hits[pid]["depth_m"] <= dist:
            continue
        ray_start = point + direction * 0.000002
        point2 = mesh.tree.ray_cast(ray_start, direction)[0]
        hits[pid] = dict(
            object=name,
            depth_m=dist,
            thickness_mm=(
                (point2 - point).length * 1000 if point2 is not None and mesh.closed else None
            ),
        )
    return hits


def inside(mesh, point):
    # Count crossings of a closed surface. Skip tangencies by a tiny step.
    if (
        not mesh.closed
        or not np.all(np.asarray(point) > mesh.lo)
        or not np.all(np.asarray(point) < mesh.hi)
    ):
        return False
    d = Vector((0.731, 0.109, 0.31)).normalized()
    for n in range(256):
        a = mesh.tree.ray_cast(point, d)[0]
        if a is None:
            return bool(n % 2)
        point = a + d * 0.000002
    raise ValueError("Too many nested layers for parity check")


def clearance(a, b, limit):
    lower = float(np.linalg.norm(np.maximum(0, np.maximum(a.lo - b.hi, b.lo - a.hi))))
    if lower > limit:
        return None
    hits = len(a.tree.overlap(b.tree))
    if hits:
        return dict(triangle_pairs=hits, gap_mm=0.0)
    # Vertex-face gap is an upper bound, not a continuous edge/edge solver.
    nearest = 1e10
    for one, two in ((a, b), (b, a)):
        for v in one.points:
            if inside(two, v):
                return dict(contained=True, gap_mm=0.0)
            nearest = min(nearest, two.tree.find_nearest(v)[3])
    if nearest + 1e-7 < limit:
        return dict(gap_mm=1000 * nearest)
    return None


def sampled_line(mesh, end):
    indices = end["vertices"]
    edges = {tuple(sorted(e)) for e in mesh.edges}
    need(
        all(tuple(sorted(pair)) in edges for pair in zip(indices, indices[1:], strict=False)),
        "disconnected seam",
    )
    pts = mesh.xyz[indices]
    arc = np.r_[0, np.cumsum(np.linalg.norm(np.diff(pts, axis=0), axis=1))]
    need(np.min(np.diff(arc)) > 1e-8, "collapsed seam edge")
    return np.column_stack(
        [np.interp(np.linspace(0, arc[-1], 65), arc, col) for col in pts.T]
    ), float(arc[-1] * 1000)


def socket(scene, anchor, dg):
    ob = scene.objects[anchor["object"]].evaluated_get(dg)
    matrix = ob.matrix_world.copy()
    if anchor["bone"]:
        matrix = matrix @ ob.pose.bones[anchor["bone"]].matrix
    return matrix


def capture(spec, root, sizes, stage, scene_path):
    bpy.ops.wm.open_mainfile(filepath=str(scene_path), use_scripts=False, load_ui=False)
    scene = bpy.context.scene
    need(
        not bpy.data.libraries
        and not any(a.source == "FILE" and not a.packed_file for a in bpy.data.images),
        "pack images and localize linked files first",
    )
    need(abs(scene.unit_settings.scale_length - 1) < 1e-6, "one Blender unit must be one metre")
    parts = {p["id"]: p for p in spec["parts"]}
    own = {n: p for p in parts.values() for n in p["objects"]}
    issues = []

    def fail(p, gate, at, detail):
        issues.append(dict(part=p, gate=gate, at=str(at), detail=str(detail)[:600]))

    raw = dict(version=bpy.app.version_string, issues=issues, poses=[], views={})
    rest = {}
    travelled = set()
    active = [v for v in spec["views"] if stage == "audit" or v["role"] != "holdout"]
    for frame in spec["poses"]:
        scene.frame_set(frame)
        dg = bpy.context.evaluated_depsgraph_get()
        observed = {i: [] for i in parts}

        def available(col):
            if col.hide_render:
                return set()
            return {o.name for o in col.objects}.union(*(available(c) for c in col.children))

        included = available(scene.collection)
        for obj in scene.objects:
            if (
                obj.name not in included
                or obj.hide_render
                or obj.type in ("CAMERA", "LIGHT", "ARMATURE", "EMPTY", "LATTICE")
            ):
                continue
            if obj.name not in own or obj.type != "MESH":
                fail(
                    obj.get("astrally_id", "scene")
                    if isinstance(obj.get("astrally_id"), str)
                    else "scene",
                    "unowned",
                    frame,
                    obj.name,
                )
                continue
            p = own[obj.name]
            if not obj.visible_camera or obj.name not in bpy.context.view_layer.objects:
                fail(p["id"], "visibility", frame, obj.name)
                continue
            if obj.get("astrally_id") != p["id"]:
                fail(p["id"], "ownership", frame, obj.name)
            else:
                observed[p["id"]].append(obj.name)
        for p in parts.values():
            if sorted(observed[p["id"]]) != sorted(p["objects"]):
                fail(p["id"], "count", frame, observed[p["id"]])
        for obj in dg.object_instances:
            if obj.is_instance and obj.object.type == "MESH":
                fail("scene", "unowned", frame, "realize instances before count QA")
        measurements = {}
        meshes = {}
        for name, p in own.items():
            obj = scene.objects.get(name)
            if not obj or obj.type != "MESH" or obj.hide_render:
                continue
            pid = p["id"]
            m = meshes[name] = Mesh(obj, dg)
            materials = {
                m.m.materials[q.material_index].name
                if q.material_index < len(m.m.materials) and m.m.materials[q.material_index]
                else ""
                for q in m.m.polygons
            }
            if materials != {p["material"]}:
                fail(pid, "material", frame, sorted(materials))
            else:
                mat = bpy.data.materials[p["material"]]
                if mat.get("finish") != p["finish"]:
                    fail(pid, "material", frame, "missing or changed finish tag on " + mat.name)
                if p["repeat_mm"] is not None and mat.get("repeat_mm") != p["repeat_mm"]:
                    fail(pid, "uv", frame, "wrong swatch pitch on " + mat.name)
            if p["uv_required"]:
                uv = m.m.uv_layers.active
                if (
                    not uv
                    or not len(uv.data)
                    or float(np.min(np.ptp(np.asarray([q.uv[:] for q in uv.data]), axis=0))) < 1e-7
                ):
                    fail(pid, "uv", frame, name)
            offset = float((m.hi[0] + m.lo[0]) * 0.5 - spec["midline_x_m"])
            if frame == spec["poses"][0] and (
                (p["side"] == "left" and offset <= 0) or (p["side"] == "right" and offset >= 0)
            ):
                fail(pid, "side", frame, name)
            metrics = measurements[name] = dict(
                x=offset,
                extent_m=(m.hi - m.lo).tolist(),
                vertices=len(m.points),
                materials=sorted(materials),
            )
            if p["construction"]:
                try:
                    measured = metrics["construction"] = topology(m)
                    if any(measured[k] != p["construction"][k] for k in measured):
                        fail(pid, "construction", frame, f"{name} measured {measured}")
                except ValueError as err:
                    fail(pid, "construction", frame, f"{name}: {err}")
            if m.lengths.min() < 1e-8:
                fail(pid, "collapsed", frame, name)
            local = m.xyz
            if name in p["anchors"]:
                a = p["anchors"][name]
                try:
                    mat = socket(scene, a, dg)
                    inverse = mat.inverted()
                    local = np.array([inverse @ pt for pt in m.points])
                    err = (m.points[a["vertex"]] - mat @ Vector(a["offset_m"])).length * 1000
                    metrics["anchor_mm"] = err
                    if err > a["tolerance_mm"]:
                        fail(pid, "attachment", frame, f"{name} {err:.3f} mm")
                except (KeyError, IndexError, ValueError, AttributeError):
                    fail(pid, "attachment", frame, name + " missing socket, bone or vertex")
            if name not in rest:
                rest[name] = (m.xyz, local, m.edges, m.lengths)
            xyz, rel, edges, lengths = rest[name]
            if m.xyz.shape != xyz.shape or not np.array_equal(edges, m.edges):
                fail(pid, "topology", frame, name)
                continue
            drift = np.linalg.norm(m.xyz - xyz, axis=1).max()
            if drift > 1e-5:
                travelled.add(name)
            if p["binding"] == "fixed" and drift > 1e-5:
                fail(pid, "fixed", frame, name)
            stretch = float(np.max(abs(m.lengths / np.maximum(lengths, 1e-8) - 1)))
            metrics["strain"] = stretch
            if stretch > p["max_stretch"]:
                fail(pid, "stretch", frame, f"{name} {stretch:.5f}")
            if p["binding"] == "rigid" and (
                np.linalg.norm(local - rel, axis=1).max() > 1e-5 or stretch > 1e-4
            ):
                fail(pid, "rigid", frame, name)
        for p in parts.values():
            if p["side"] == "bilateral" and frame == spec["poses"][0]:
                group = [meshes[n] for n in p["objects"] if n in meshes]
                if group and not min(q.lo[0] for q in group) < spec["midline_x_m"] < max(
                    q.hi[0] for q in group
                ):
                    fail(p["id"], "side", frame, "bilateral group only on one side")
        for a, b in combinations(meshes, 2):
            u, w = own[a], own[b]
            if u["category"] == w["category"] == "body":
                continue
            detail = clearance(meshes[a], meshes[b], max(u["min_gap_mm"], w["min_gap_mm"]) / 1000)
            if detail:
                for i, j in ((a, b), (b, a)):
                    if own[i]["category"] != "body":
                        fail(
                            own[i]["id"],
                            "skin_collision" if own[j]["category"] == "body" else "layer_collision",
                            frame,
                            f"{i} vs {j} {detail}",
                        )
        seams = {}
        for s in spec["seams"]:
            try:
                (a, la), (b, lb) = [sampled_line(meshes[e["object"]], e) for e in (s["a"], s["b"])]
                gap = float(np.linalg.norm(a - b[::-1], axis=1).max() * 1000)
                seams[s["id"]] = dict(gap_mm=gap, edge_mm=[la, lb])
                need(
                    gap <= s["gap_mm"] and max(la, lb) <= min(la, lb) * (1 + s["ease"]) + 0.001,
                    f"gap {gap:.3f} mm or length mismatch",
                )
            except (ValueError, IndexError, KeyError) as exc:
                for e in (s["a"], s["b"]):
                    fail(own[e["object"]]["id"], "seam", frame, f"{s['id']} {exc}")
        raw["poses"].append(dict(frame=frame, objects=measurements, seams=seams))
        for v in active:
            if v["frame"] != frame:
                continue
            cam = configure(scene, v, sizes)
            world = cam.matrix_world
            c = v["camera"]
            w, h = sizes[v["id"]]
            fixed = (
                Euler(tuple(math.radians(x) for x in c["rotation_xyz_deg"]), "XYZ")
                .to_matrix()
                .to_4x4()
            )
            fixed.translation = Vector(c["position_m"])
            shift = [cam.data.shift_x, cam.data.shift_y]
            projection = (
                cam.data.type == "ORTHO"
                and c["projection"] == "ortho"
                and abs(cam.data.ortho_scale - c["width_m"]) < 1e-5
            )
            projection |= (
                cam.data.type == "PERSP"
                and c["projection"] == "perspective"
                and abs(cam.data.lens - c["focal_mm"]) < 1e-4
                and abs(cam.data.sensor_width - c["sensor_mm"]) < 1e-4
            )
            if (
                not projection
                or cam.data.sensor_fit != "HORIZONTAL"
                or np.max(abs(np.asarray(world) - np.asarray(fixed))) > 1e-5
                or np.max(abs(np.array(shift) - c["shift"])) > 1e-5
            ):
                fail(
                    "scene",
                    "camera",
                    v["id"],
                    "pose, projection, sensor fit or principal point changed",
                )
            marks = {}
            for pid, obs in v["observations"].items():
                marks[pid] = []
                for pt in obs["landmarks"]:
                    try:
                        p = meshes[pt["object"]].points[pt["vertex"]]
                        uv = world_to_camera_view(scene, cam, p)
                        need(uv.z > 0, "behind camera")
                        marks[pid].append([uv.x * w, (1 - uv.y) * h])
                    except (KeyError, IndexError, ValueError):
                        marks[pid].append(None)
            depths = []
            for ray in v["crossings"]:
                origin, d = cast(cam, scene, (ray["x"] + 0.5) / w, 1 - (ray["y"] + 0.5) / h)

                def nearest(part, meshes=meshes, origin=origin, d=d):
                    ts = [
                        meshes[n].tree.ray_cast(origin, d)[3]
                        for n in parts[part]["objects"]
                        if n in meshes
                    ]
                    return min((t for t in ts if t is not None), default=None)

                depths.append([nearest(ray["front"]), nearest(ray["back"])])
            sections = {}
            for s in v["sections"]:
                origin, d = cast(cam, scene, (s["x"] + 0.5) / w, 1 - (s["y"] + 0.5) / h)
                sections[s["id"]] = section(meshes, own, origin, d)
            raw["views"][v["id"]] = dict(
                matrix=np.asarray(world).tolist(), marks=marks, depths=depths, sections=sections
            )
    raw["moved"] = sorted(travelled)
    if not any(own[n]["category"] != "body" for n in travelled):
        fail("scene", "motion", "poses", "No costume movement measured")
    render(scene, root, active, sizes, own, any(p["construction"] for p in parts.values()))
    (root / "samples.json").write_text(json.dumps(raw, allow_nan=False))


def configure(sc, v, sizes):
    sc.camera = sc.objects[v["camera"]["object"]]
    need(sc.camera.type == "CAMERA", "Expected camera")
    sc.render.resolution_x, sc.render.resolution_y = sizes[v["id"]]
    sc.render.resolution_percentage = 100
    sc.render.pixel_aspect_x = sc.render.pixel_aspect_y = 1
    sc.render.use_border = False
    bpy.context.view_layer.update()
    return sc.camera


def cast(cam, scene, u, v):
    corners = cam.data.view_frame(scene=scene)
    point = cam.matrix_world @ (
        (1 - u) * ((1 - v) * corners[2] + v * corners[3])
        + u * ((1 - v) * corners[1] + v * corners[0])
    )
    if cam.data.type == "ORTHO":
        return point, cam.matrix_world.to_quaternion() @ Vector((0, 0, -1))
    return cam.matrix_world.translation, (point - cam.matrix_world.translation).normalized()


def render(sc, root, views, sizes, own, structural):
    r = sc.render
    r.engine = "CYCLES"
    r.threads_mode = "FIXED"
    r.threads = 2
    sc.cycles.device = "CPU"
    sc.cycles.samples = 4
    sc.cycles.seed = 37
    sc.cycles.use_animated_seed = False
    sc.cycles.use_denoising = False
    sc.cycles.max_bounces = 2
    r.use_compositing = False
    r.use_sequencer = False
    r.use_motion_blur = False
    r.image_settings.file_format = "PNG"
    r.image_settings.color_depth = "8"
    r.image_settings.color_mode = "RGB"
    r.dither_intensity = 0
    modes = ["beauty", "ids"]
    if structural or any(v["sections"] or v.get("shoulder_arcs") for v in views):
        modes.insert(1, "clay")
    for mode in modes:
        if mode == "clay":
            mat = bpy.data.materials.new("Structure grey")
            if not mat.node_tree:
                mat.use_nodes = True
            shader = mat.node_tree.nodes.get("Principled BSDF")
            shader.inputs["Base Color"].default_value = (0.48, 0.48, 0.48, 1)
            shader.inputs["Roughness"].default_value = 0.82
            for obj in sc.objects:
                if obj.type == "MESH":
                    if not obj.material_slots:
                        obj.data.materials.append(mat)
                    for slot in obj.material_slots:
                        slot.link = "OBJECT"
                        slot.material = mat
        if mode == "ids":
            sc.view_settings.view_transform = "Raw"
            sc.view_settings.look = "None"
            sc.view_settings.exposure = 0
            sc.view_settings.gamma = 1
            sc.view_settings.use_curve_mapping = False
            r.film_transparent = True
            sc.cycles.samples = 1
            sc.cycles.max_bounces = 0
            sc.cycles.pixel_filter_type = "BOX"
            for obj in sc.objects:
                if obj.type != "MESH":
                    continue
                label = own.get(obj.name, {}).get("label", 0)
                mat = bpy.data.materials.new("Part ID")
                if not mat.node_tree:
                    mat.use_nodes = True
                tree = mat.node_tree
                tree.nodes.clear()
                out = tree.nodes.new("ShaderNodeOutputMaterial")
                node = tree.nodes.new("ShaderNodeEmission")
                node.inputs[0].default_value = (label / 255,) * 3 + (1.0,)
                tree.links.new(node.outputs[0], out.inputs[0])
                if not obj.material_slots:
                    obj.data.materials.append(mat)
                for slot in obj.material_slots:
                    slot.link = "OBJECT"
                    slot.material = mat
        for v in views:
            sc.frame_set(v["frame"])
            cam = configure(sc, v, sizes)
            if mode == "ids":
                cam.data.dof.use_dof = False
            r.filepath = str(root / (v["id"] + "-" + mode + ".png"))
            need("FINISHED" in bpy.ops.render.render(write_still=True), "render failed")


if __name__ == "__main__":
    request, scene, folder = sys.argv[sys.argv.index("--") + 1 :]
    data = json.loads(Path(request).read_text())
    capture(data["spec"], Path(folder), data["sizes"], data["stage"], scene)
