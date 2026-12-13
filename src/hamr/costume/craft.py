"""Small editable costume construction tools for Astra inside Blender.

Use runpy.run_path on this file. Coordinates are metres except pattern edges
and explicitly named millimetre arguments. Object origins are authored separately.
"""

import math

import bpy
from mathutils import Vector


def material(name, kind, color, repeat_mm=20.0):
    """Millimetre UVs are created by mesh(). One UV unit equals one metre."""
    rough, metal, scale = {
        "fabric": (0.72, 0, 1.0),
        "leather": (0.43, 0, 0.65),
        "metal": (0.25, 1, 0.12),
        "gem": (0.18, 0.08, 0.06),
        "skin": (0.55, 0, 0.04),
        "other": (0.5, 0, 0.1),
    }[kind]
    if repeat_mm <= 0:
        raise ValueError("positive repeat_mm")
    m = bpy.data.materials.new(name)
    if not m.node_tree:
        m.use_nodes = True
    tree = m.node_tree
    shader = tree.nodes.get("Principled BSDF")
    m.diffuse_color = (*color, 1)
    shader.inputs["Base Color"].default_value = m.diffuse_color
    shader.inputs["Roughness"].default_value = rough
    shader.inputs["Metallic"].default_value = metal
    uv = tree.nodes.new("ShaderNodeTexCoord").outputs["UV"]
    texture = tree.nodes.new("ShaderNodeTexWave" if kind == "fabric" else "ShaderNodeTexNoise")
    texture.inputs["Scale"].default_value = 1000 / repeat_mm
    tree.links.new(uv, texture.inputs["Vector"])
    bump = tree.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.22 * scale
    bump.inputs["Distance"].default_value = 0.0003
    tree.links.new(texture.outputs["Fac"], bump.inputs["Height"])
    tree.links.new(bump.outputs["Normal"], shader.inputs["Normal"])
    m["repeat_mm"] = repeat_mm
    m["finish"] = kind
    return m


def mesh(name, owner, verts, faces, mat, uv=None):
    data = bpy.data.meshes.new(name)
    data.from_pydata(verts, [], faces)
    data.update()
    obj = bpy.data.objects.new(name, data)
    bpy.context.collection.objects.link(obj)
    obj["astrally_id"] = owner
    data.materials.append(mat)
    layer = data.uv_layers.new(name="Pattern_m")
    for poly in data.polygons:
        axis = max(range(3), key=lambda i: abs(poly.normal[i]))
        for loop in poly.loop_indices:
            i = data.loops[loop].vertex_index
            layer.data[loop].uv = (
                uv[i] if uv is not None else [c for j, c in enumerate(verts[i]) if j != axis]
            )
    return obj


def panel(profile, offset=(0.0, 0.0, 0.0)):
    """Non-rendering 1:1 editable seam-line curve with exact quadratic conversion."""
    curve = bpy.data.curves.new(profile["id"], "CURVE")
    curve.dimensions = "2D"
    sp = curve.splines.new("BEZIER")
    edges = profile["edges"]
    sp.bezier_points.add(len(edges) - 1)
    sp.use_cyclic_u = True

    def xy(v):
        return Vector((*v, 0)) / 1000

    for i, e in enumerate(edges):
        p = sp.bezier_points[i]
        p.co = xy(e["start"])
        p.handle_left_type = p.handle_right_type = "FREE"
    for i, e in enumerate(edges):
        a, b = sp.bezier_points[i], sp.bezier_points[(i + 1) % len(edges)]
        h = list(map(xy, e.get("handles", [])))
        a.handle_right = (
            h[0] if len(h) == 2 else a.co.lerp(h[0], 2 / 3) if h else a.co.lerp(b.co, 1 / 3)
        )
        b.handle_left = (
            h[1] if len(h) == 2 else b.co.lerp(h[0], 2 / 3) if h else b.co.lerp(a.co, 1 / 3)
        )
    obj = bpy.data.objects.new("Pattern." + profile["id"], curve)
    obj.location = offset
    obj.hide_render = True
    obj["grain"] = profile["grain"]
    obj["allowance_mm"] = profile["allowance_mm"]
    obj["owner"] = profile["part"]
    bpy.context.collection.objects.link(obj)
    return obj


def folds(obj, direction, wavelength_mm, depth_mm, compression, tension):
    """Sculpt a shape key across an authored stress field. Pass zero on stitch edges."""
    if (
        wavelength_mm <= 0
        or len(compression) != len(obj.data.vertices)
        or len(tension) != len(compression)
    ):
        raise ValueError("wavelength or field count")
    axis = Vector(direction).normalized()
    if not axis.length:
        raise ValueError("fold direction")
    if not obj.data.shape_keys:
        obj.shape_key_add(name="Basis")
    key = obj.shape_key_add(name="Compression", from_mix=False)
    for i, v in enumerate(obj.data.vertices):
        amp = max(0, min(1, compression[i] - tension[i])) * depth_mm / 1000
        key.data[i].co = v.co + v.normal * amp * math.sin(
            2 * math.pi * v.co.dot(axis) * 1000 / wavelength_mm
        )
    key.value = 1
    return key


def layer(obj, thickness_mm, bevel_mm=0):
    """Offset an open cloth surface or decorative shell outward with editable modifiers."""
    if thickness_mm <= 0 or not 0 <= bevel_mm < thickness_mm / 2:
        raise ValueError("edge radius must fit shell")
    mod = obj.modifiers.new("Outer shell", "SOLIDIFY")
    mod.thickness = thickness_mm / 1000
    mod.offset = 1
    if bevel_mm:
        edge = obj.modifiers.new("Rolled edge", "BEVEL")
        edge.width = bevel_mm / 1000
        edge.segments = 3
        edge.limit_method = "ANGLE"
    return obj


def sweep(name, owner, path, sections, mat, up=(0, 0, 1), closed=False):
    """Transport variable closed cross sections along a strap, hoop, boot or finger."""
    path = list(map(Vector, path))
    count = len(sections[0])
    if (
        count < 3
        or len(path) != len(sections)
        or len(path) < 2
        or any(len(s) != count for s in sections)
    ):
        raise ValueError("one ring of equal resolution per path point")
    verts = []
    faces = []
    normal = Vector(up)
    for i, p in enumerate(path):
        prev = path[i - 1] if i or closed else p
        nxt = path[(i + 1) % len(path)] if i + 1 < len(path) or closed else p
        tangent = (nxt - prev).normalized()
        normal = (normal - tangent * normal.dot(tangent)).normalized()
        if not normal.length or not tangent.length:
            raise ValueError("degenerate path or parallel up vector")
        side = tangent.cross(normal)
        verts.extend(tuple(p + normal * x + side * y) for x, y in sections[i])
        if i or closed:
            a = (i - 1) % len(path) * count
            b = i * count
            for j in range(count):
                k = (j + 1) % count
                faces.append((a + j, a + k, b + k, b + j))
    if not closed:
        faces.extend([list(reversed(range(count))), list(range(len(verts) - count, len(verts)))])
    return mesh(name, owner, verts, faces, mat)


def mount(obj, socket):
    """Parent an ornament or rigid piece without changing world pose."""
    bpy.context.view_layer.update()
    before = obj.matrix_world.copy()
    obj.parent = socket
    obj.matrix_world = before
    return obj


def repeats(prototype, placements):
    """Use an explicit name and world transform for every observed repeat."""
    result = []
    for name, matrix, socket in placements:
        obj = prototype.copy()
        obj.name = name
        obj.data = prototype.data.copy()
        bpy.context.collection.objects.link(obj)
        obj.matrix_world = matrix
        result.append(mount(obj, socket))
    return result


def loft(name, owner, rows, mat, wrap=False):
    """Join authored arcs into shaped panels or an uncapped tube, with arc-length UVs.

    Each row follows the same winding. For a tube supply rings without repeating
    their first point. Change the opening, flare and tip freely per station.
    """
    if len(rows) < 2 or len(rows[0]) < (3 if wrap else 2):
        raise ValueError("loft requires at least two rows and enough points")
    width = len(rows[0])
    if any(len(row) != width for row in rows):
        raise ValueError("sample rows at equal intervals")
    verts = [Vector(v) for row in rows for v in row]
    faces = []
    uv = []
    across = [0.0] * width
    for j in range(len(rows) - 1):
        a, b = j * width, (j + 1) * width
        upper = 0.0
        lower = 0.0
        rise = [(verts[b + t] - verts[a + t]).length for t in range(width)]
        if min(rise) <= 1e-8:
            raise ValueError("collapsed loft between stations")
        for i in range(width if wrap else width - 1):
            k = (i + 1) % width
            bottom = (verts[a + k] - verts[a + i]).length
            top = (verts[b + k] - verts[b + i]).length
            if min(bottom, top) <= 1e-8:
                raise ValueError("collapsed loft section")
            faces.append((a + i, a + k, b + k, b + i))
            uv.extend(
                [
                    (lower, across[i]),
                    (lower + bottom, across[k]),
                    (upper + top, across[k] + rise[k]),
                    (upper, across[i] + rise[i]),
                ]
            )
            upper += top
            lower += bottom
        across = [x + y for x, y in zip(across, rise, strict=True)]
    obj = mesh(name, owner, verts, faces, mat)
    for loop, pair in zip(obj.data.uv_layers.active.data, uv, strict=True):
        loop.uv = pair
    return obj


def shoulder_bridge(name, owner, mat, center, negative, positive, sockets, ring_size=32):
    """Build one smooth skin strip through both clavicles, down the arms.

    Supply world space rest sections in metres, advancing from the sternum
    to each distal end. Each section is (superior/outer xyz, inferior/inner
    xyz, front-back radius, arm weight). Y is depth. The cross section can
    roll from vertical at the clavicle to horizontal down the upper arm.
    Give each weight as a scalar or an (outer, inner) pair to spread
    underarm deformation over more sections without moving the clavicle.
    The middle ring stays on the trunk. Two optional hook drivers follow
    the posed upper arms with the authored falloff. End rings stay open.
    """
    if not isinstance(ring_size, int) or not 8 <= ring_size <= 128 or ring_size % 4:
        raise ValueError("ring_size must be a multiple of four in [8, 128]")
    if not (3 <= len(negative) <= 256 and 3 <= len(positive) <= 256):
        raise ValueError("need 3 to 256 sections on each arm")
    if len(sockets) != 2 or center[3] != 0:
        raise ValueError("two arm sockets and a stationary central section required")
    rings = []
    weights = [[], []]
    # Index the centre ring first so vertex zero is a stable torso anchor.
    order = [center, *negative, *positive]
    for i, (outer, inner, radius, weight) in enumerate(order):
        a, b = Vector(outer), Vector(inner)
        top, bottom = weight if isinstance(weight, (tuple, list)) else (weight, weight)
        if (
            len(a) != 3
            or len(b) != 3
            or not all(math.isfinite(v) for v in (*a, *b, radius, top, bottom))
            or not 0 < radius <= 10
            or not (0 <= top <= 1 and 0 <= bottom <= 1)
            or math.hypot(a.x - b.x, a.z - b.z) < 1e-6
        ):
            raise ValueError(f"invalid shoulder section {i}")
        if i:
            side = int(i > len(negative))
            if weights[side] and (top < weights[side][-1][1] or bottom < weights[side][-1][2]):
                raise ValueError("arm influence must increase towards each hand")
            weights[side].append((i, top, bottom))
        rings.append(
            [
                (a + b) * 0.5 + (a - b) * (0.5 * math.cos(t)) + Vector((0, radius * math.sin(t), 0))
                for t in (2 * math.pi * j / ring_size for j in range(ring_size))
            ]
        )
    path = [*range(len(negative), -1, -1), *range(len(negative) + 1, len(order))]
    faces = []
    for u, v in zip(path, path[1:], strict=False):
        for j in range(ring_size):
            k = (j + 1) % ring_size
            faces.append(
                (u * ring_size + j, v * ring_size + j, v * ring_size + k, u * ring_size + k)
            )
    obj = mesh(name, owner, [p for ring in rings for p in ring], faces, mat)
    for face in obj.data.polygons:
        face.use_smooth = True
    bpy.context.view_layer.update()
    for index, driver in enumerate(sockets):
        if driver is None:
            continue
        group = obj.vertex_groups.new(name=f"Arm {index + 1}")
        for i, top, bottom in weights[index]:
            for j in range(ring_size):
                blend = 0.5 + 0.5 * math.cos(2 * math.pi * j / ring_size)
                group.add([i * ring_size + j], blend * top + (1 - blend) * bottom, "REPLACE")
        mod = obj.modifiers.new(group.name, "HOOK")
        mod.object = driver
        mod.vertex_group = group.name
        mod.matrix_inverse = driver.matrix_world.inverted() @ obj.matrix_world
        mod.falloff_type = "NONE"
    sub = obj.modifiers.new("Continuous shoulder surface", "SUBSURF")
    sub.levels = sub.render_levels = 2
    return obj
