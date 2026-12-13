"""Cycles textile study. Calibrated UVs on panels, generated axial UVs on ring strips."""

import hashlib
import math

import bpy
import numpy as np


def check(condition, reason):
    if not condition:
        raise ValueError(reason)


def points(mesh):
    co = np.empty(3 * len(mesh.vertices))
    mesh.vertices.foreach_get("co", co)
    return co.reshape(-1, 3)


def rings(o, settings):
    n = settings["ring_size"]
    p = points(o.evaluated_get(bpy.context.evaluated_depsgraph_get()).data)
    check(len(p) % n == 0 and len(p) >= 3 * n, "need a tube with consecutive equal rings")
    check(not o.modifiers and len(p) == len(o.data.vertices), "braids require stable local trim")
    pairs = {tuple(sorted(e.vertices)) for e in o.data.edges}
    for i in range(len(p)):
        j = i - i % n + (i + 1) % n
        check(
            tuple(sorted((i, j))) in pairs and (i + n >= len(p) or (i, i + n) in pairs),
            "invalid ring connectivity: " + o.name,
        )
    co = p.reshape(-1, n, 3)
    centers = co.mean(axis=1)
    dist = np.r_[0.0, np.cumsum(np.linalg.norm(np.diff(centers, axis=0), axis=1))]
    check(np.all(np.diff(dist) > 1e-8), "zero length ring interval")
    check(np.min(np.linalg.norm(co - centers[:, None], axis=2)) > 1.0e-7, "collapsed section")
    return co, dist


def ring_uv(o, co, dist):
    # +U follows the centreline and V wraps once. Split at the longitudinal seam.
    layer = o.data.uv_layers.new(name="Thread_m", do_init=False)
    check(layer and layer.name == "Thread_m", "occupied thread UV")
    n = co.shape[1]
    edges = np.linalg.norm(np.roll(co, -1, axis=1) - co, axis=2)
    y = np.r_[0, np.cumsum(edges.mean(axis=0))]
    for poly in o.data.polygons:
        around = [i % n for i in poly.vertices]
        seam = max(around) == n - 1 and min(around) == 0
        for loop, i in zip(poly.loop_indices, poly.vertices, strict=True):
            j = i % n
            layer.data[loop].uv = (dist[i // n], y[n if seam and j == 0 else j])
    return layer


def calibrate(o, uv):
    p = points(o.data)
    lengths = [[], []]
    for poly in o.data.polygons:
        loops = list(poly.loop_indices)
        for a, b in zip(loops, loops[1:] + loops[:1], strict=True):
            du, dv = (abs(i) for i in (uv.data[a].uv - uv.data[b].uv))
            axis = int(dv > du)
            if max(du, dv) > 1e-8 and min(du, dv) < 0.3 * max(du, dv):
                distance = np.linalg.norm(
                    p[o.data.loops[a].vertex_index] - p[o.data.loops[b].vertex_index]
                )
                if distance > 1e-7:
                    lengths[axis].append(distance / max(du, dv))
    check(all(lengths), "need nondegenerate UVs with edges along both grain axes")
    return [float(np.median(a)) for a in lengths]


def fabric(mat, layer, f, scale, macro):
    t = mat.node_tree
    bs = next(n for n in t.nodes if n.type == "BSDF_PRINCIPLED")

    def node(kind, x, y):
        n = t.nodes.new("ShaderNode" + kind)
        n.location = (x, y)
        return n

    def link(src, dest):
        if isinstance(src, (int, float)):
            dest.default_value = src
        else:
            t.links.new(src, dest)

    def op(name, a, b, x, y):
        n = node("Math", x, y)
        n.operation = name
        link(a, n.inputs[0])
        link(b, n.inputs[1])
        return n.outputs[0]

    tangent = node("Tangent", -620, -1460)
    tangent.direction_type = "UV_MAP"
    tangent.uv_map = layer.name
    link(tangent.outputs[0], bs.inputs["Tangent"])
    bs.inputs["Anisotropic Rotation"].default_value = 0.25 if f["warp"] == "v" else 0
    bs.inputs["Anisotropic"].default_value = f["anisotropy"]
    bs.inputs["Sheen Weight"].default_value = f["sheen"]
    bs.inputs["Sheen Roughness"].default_value = 0.64
    tex = node("UVMap", -2400, -1030)
    tex.uv_map = layer.name
    split = node("SeparateXYZ", -2190, -1060)
    link(tex.outputs[0], split.inputs[0])
    # At shot scale remove thread relief. Retain only broad directional variation.
    period = f["pitch_mm"] * 0.001 * (1 if macro else 24)
    axes = []
    for i in range(2):
        y = -900 - i * 220
        k = math.tau * scale[i] / period
        if i == int(f["warp"] == "v"):
            k *= 0.81
        phase = op("MULTIPLY", split.outputs[i], k, -1980, y)
        axes.append(op("SINE", phase, 0, -1770, y))
    crossing = op("MULTIPLY", axes[0], axes[1], -1550, -1320)
    warp = axes[1 if f["warp"] == "u" else 0]
    ridges = op("ADD", op("MULTIPLY", warp, 0.36, -1550, -960), crossing, -1340, -1160)
    if macro:
        bump = node("Bump", -940, -970)
        bump.inputs["Strength"].default_value = 0.42
        bump.inputs["Distance"].default_value = f["bump_mm"] * 0.001
        link(ridges, bump.inputs["Height"])
        link(bump.outputs[0], bs.inputs["Normal"])
    else:
        for edge in list(bs.inputs["Normal"].links):
            t.links.remove(edge)
    diffuse = bs.inputs["Base Color"]
    source = diffuse.links[0].from_socket if diffuse.links else None
    tone = op(
        "ADD",
        op("MULTIPLY", ridges, 0.092 if macro else 0.008, -1110, -640),
        0.97 if macro else 0.992,
        -900,
        -640,
    )
    mix = node("MixRGB", -500, -640)
    mix.blend_type = "MULTIPLY"
    mix.inputs[0].default_value = 1.0
    if source is not None:
        link(source, mix.inputs[1])
    else:
        mix.inputs[1].default_value = diffuse.default_value
    link(tone, mix.inputs[2])
    link(mix.outputs[0], diffuse)


def fibre_materials(curve, source):
    # Dye follows the authored base swatch. No scene-wide material edits.
    color = np.array(
        next(n for n in source.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
        .inputs[0]
        .default_value[:3]
    )
    for name, gain in [("Shadow", 0.77), ("Body", 0.98), ("Light", 1.16)]:
        m = bpy.data.materials.new(curve.name + " " + name)
        m.use_nodes = True
        bs = m.node_tree.nodes["Principled BSDF"]
        bs.inputs[0].default_value = (*np.clip(color * gain, 0, 1), 1)
        bs.inputs["Roughness"].default_value = 0.55
        bs.inputs["Sheen Weight"].default_value = 0.20
        bs.inputs["Anisotropic"].default_value = 0.36
        curve.materials.append(m)


def make_fibres(s, o, settings, co, dist, seed, budget):
    # Interpolate actual ring sides instead of fitting a cylinder inside the trim.
    n = co.shape[1]
    length = dist[-1]
    radius = settings["diameter_mm"] * 0.0005
    pitch = settings["pitch_mm"] * 0.001
    sign = 1 if settings["hand"] == "S" else -1
    count = settings["strands"]
    pieces = max(12, int(math.ceil(length / min(0.00034, pitch / 32))))
    fuzz = int(round(settings["fuzz_per_cm"] * length * 100))
    twins = range(0, count, 3)
    total = (pieces + 1) * (count + len(twins)) + fuzz * 7
    check(total <= budget, "macro point budget exceeded")
    rng = np.random.default_rng(
        seed + int.from_bytes(hashlib.sha256(o.name.encode()).digest()[:4], "big")
    )

    def surface(t, phase):
        rows = np.clip(np.searchsorted(dist, t) - 1, 0, len(dist) - 2)
        q = ((t - dist[rows]) / (dist[rows + 1] - dist[rows]))[:, None, None]
        r = (1 - q) * co[rows] + q * co[rows + 1]
        a = np.arange(len(t))
        j = np.floor(phase * n).astype(int)
        u = (phase * n - j)[:, None]
        # Catmull-Rom follows the hull smoothly across the sides of a coarse cord.
        prev, b, c, nxt = [r[a, (j + step) % n] for step in (-1, 0, 1, 2)]
        v = b + 0.5 * u * (
            c - prev + u * (2 * prev - 5 * b + 4 * c - nxt + u * (-prev + 3 * b - 3 * c + nxt))
        )
        normal = v - r.mean(axis=1)
        normal /= np.maximum(1.0e-10, np.linalg.norm(normal, axis=1)[:, None])
        return v, normal

    name = "Fibre." + o.name
    check(len(name.encode()) <= 63 and name not in bpy.data.objects, "curve name collision")
    curve = bpy.data.curves.new(name, "CURVE")
    curve.dimensions = "3D"
    curve.resolution_u = 1
    curve.bevel_depth = radius
    curve.bevel_resolution = 0
    curve.use_fill_caps = False
    curve.twist_mode = "MINIMUM"
    obj = bpy.data.objects.new(name, curve)
    s.collection.objects.link(obj)
    obj.parent = o
    fibre_materials(curve, o.data.materials[0])

    def add(p, profile, idx):
        k = curve.splines.new("POLY")
        k.points.add(len(p) - 1)
        k.points.foreach_set("co", np.column_stack((p, np.ones(len(p)))).astype("f").ravel())
        k.points.foreach_set("radius", np.asarray(profile, dtype="f"))
        k.material_index = idx

    t = np.linspace(0, length, pieces + 1)
    rel = t / length
    taper = np.minimum(1, np.minimum(rel, 1 - rel) * 34 + 0.06)
    for j in range(count):
        phase = sign * t / pitch + j / count + rng.uniform(-0.22, 0.22) / count
        phase += 0.009 * np.sin(t * 941 + j * 0.44) + 0.016 * np.sin(t * 173 + j * 0.27)
        p, norm = surface(t, phase)
        lengthwise = np.sin(t * 1830 + j * 0.32)
        add(
            p + norm * (0.23 * radius * taper[:, None]),
            taper * (1 + 0.08 * lengthwise) * rng.uniform(0.81, 1.09),
            int(rng.choice([0, 1, 2], p=[0.21, 0.56, 0.23])),
        )
        if j in twins:
            # A finer ply crosses between soft and highlight sides of the core.
            second, radial = surface(t, phase + (0.36 + 0.09 * lengthwise) / count)
            add(second + radial * (0.63 * radius * taper[:, None]), taper * 0.46, 2)
    for _ in range(fuzz):
        q = np.linspace(0, 1, 7)
        size = min(length * 0.2, 0.001 * settings["fuzz_mm"] * rng.uniform(0.42, 1.0))
        t0 = rng.uniform(0, length - size)
        p, norm = surface(t0 + q * size * 0.76, rng.random() + q * rng.uniform(-0.033, 0.033))
        add(
            p + norm * (size * (q**1.4) * rng.uniform(0.40, 0.86))[:, None],
            0.34 * (1 - q**1.5) + 0.014,
            2,
        )
    return dict(
        length_mm=float(length * 1000),
        plies=count,
        fuzz=fuzz,
        points=total,
        diameter_mm=radius * 2000,
    )


def apply_textile(s, doc):
    braids = {b["object"]: b for b in doc["braids"]}
    stats = {}
    budget = 280000
    for f in doc["surfaces"]:
        name = f["object"]
        o = s.objects[name]
        check(
            o.type == "MESH" and o.data.users == 1 and len(o.data.materials) == 1,
            "use single-user single-fabric meshes",
        )
        check(max(abs(v - 1) for v in o.matrix_world.to_scale()) < 1.0e-5, "apply textile scale")
        uv = o.data.uv_layers.get(f["uv"])
        check(uv is not None, "missing textile UV")
        src = o.data.materials[0]
        bs = (
            [n for n in src.node_tree.nodes if n.type == "BSDF_PRINCIPLED"] if src.node_tree else []
        )
        check(
            len(bs) == 1
            and not bs[0].inputs["Metallic"].is_linked
            and bs[0].inputs["Metallic"].default_value < 0.3,
            "require a nonmetallic Principled fabric",
        )
        row = stats[name] = {}
        if name in braids:
            co, dist = rings(o, braids[name])
            if doc["shader"]:
                check(f["warp"] == "u", "axial UV uses U for trim")
                uv = ring_uv(o, co, dist)
            if doc["geometry"] and doc["lod"] == "macro":
                row.update(make_fibres(s, o, braids[name], co, dist, doc["seed"], budget))
                budget -= row["points"]
        if doc["shader"]:
            material = src.copy()
            material.name = "Weave." + o.name
            o.data.materials[0] = material
            row["uv"] = uv.name
            row["metres_per_uv"] = calibrate(o, uv)
            fabric(material, uv, f, row["metres_per_uv"], doc["lod"] == "macro")
    return stats


def inspect_textile(s, doc):
    result = {}
    for b in doc["braids"]:
        name = b["object"]
        o = s.objects.get("Fibre." + name)
        if not doc["geometry"] or doc["lod"] == "shot":
            check(not o, "unexpected geometry in reduced LOD")
            continue
        check(o and not o.hide_render and o.data.bevel_depth > 0, "missing fibre geometry")
        h = hashlib.sha256()
        size = 0
        for k in o.data.splines:
            size += len(k.points)
            for key, width in [("co", 4), ("radius", 1)]:
                a = np.empty(len(k.points) * width, dtype="f")
                k.points.foreach_get(key, a)
                check(np.all(np.isfinite(a)), "nonfinite fibres")
                h.update(a.tobytes())
            h.update(bytes([k.material_index]))
        result[name] = dict(
            points=size,
            curves=len(o.data.splines),
            radius_mm=round(o.data.bevel_depth * 1000, 6),
            digest=h.hexdigest(),
        )
    mats = {}
    for f in doc["surfaces"]:
        o = s.objects[f["object"]]
        m = o.data.materials[0]
        bs = next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
        if doc["shader"]:
            check(
                bs.inputs["Tangent"].is_linked
                and bs.inputs["Base Color"].is_linked
                and bs.inputs["Normal"].is_linked == (doc["lod"] == "macro"),
                "shader wiring",
            )
        mats[o.name] = dict(
            material=m.name,
            sheen=bs.inputs["Sheen Weight"].default_value,
            anisotropy=bs.inputs["Anisotropic"].default_value,
            normal=bs.inputs["Normal"].is_linked,
        )
    return dict(fibres=result, surfaces=mats)
