"""Shared portrait surfaces. Coordinates are percentages of height, facing Blender -Y."""

from __future__ import annotations

from collections import defaultdict
from math import pi
from time import perf_counter

import bpy
import numpy as np
from mathutils import Matrix

from hamr.export.variants import linear_rgb
from hamr.scripts.cycles_device import configure
from hamr.scripts.starter import _frame, _rig, _studio


def spline(controls, count):
    """Uniform Catmull-Rom, interpolating both endpoints."""
    p = np.asarray(controls, dtype=float)
    u = np.linspace(0, len(p) - 1, count)
    i = np.minimum(u.astype(int), len(p) - 2)
    t = (u - i)[:, None]
    extended = np.vstack((2 * p[0] - p[1], p, 2 * p[-1] - p[-2]))
    a, b, c, d = (extended[i + j] for j in range(4))
    return b + 0.5 * t * ((c - a) + t * ((2 * a - 5 * b + 4 * c - d) + t * (3 * (b - c) + d - a)))


def normalize(v):
    return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-9)


def tube(axis, radius, normal, depth, sides):
    """Sweep a tapered elliptical section along a sampled curve."""
    tangent = normalize(np.gradient(axis, axis=-2))
    if normal is None:
        # On the crown the tangent turns from +Y to -Z. Keep the width
        # along X to avoid a frame flip where the curve turns downward.
        across = normalize(np.cross(tangent, np.cross((1, 0, 0), tangent)))
    else:
        across = normalize(np.cross(tangent, normal))
    outward = np.cross(across, tangent)
    a = (np.arange(sides) * 2 * pi / sides)[None, :, None]
    section = np.sin(a) * across[..., None, :] + depth * np.cos(a) * outward[..., None, :]
    return axis[..., None, :] + section * radius[..., None, None]


class Surface:
    """Accumulate structured grids. Each vertex belongs to one articulation."""

    def __init__(self, groom=None):
        self.groom = groom
        self.points = []
        self.quads = []
        self.colors = []
        self.guides = []
        self.lock_layouts = None
        self.rose = False
        self.fans = False
        self.features = None
        self.woven = False
        self.materials = []
        self.groups = defaultdict(list)
        self.morphs = defaultdict(list)
        self.count = 0

    def grid(self, mat, x, y, z, *, bone="head", wrap=False, reverse=False, tint=1.0, comb=None):
        xyz = np.stack(np.broadcast_arrays(x, y, z), axis=-1)
        # Leading batch dimension keeps neighbouring strips disconnected.
        rows, cols, _ = xyz.shape[-3:]
        start = self.count
        self.count += xyz.size // 3
        section = slice(start, self.count)
        self.points.extend(xyz.reshape(-1, rows * cols, 3))
        if comb is not None:
            if self.lock_layouts is not None:
                self.lock_layouts.append((start, sum(q.size for q in self.quads), xyz, wrap))
            flow = normalize(np.gradient(xyz, axis=-3))
            self.guides.append((section, comb.reshape(-1, 3), flow.reshape(-1, 3)))
        self.colors.append(np.broadcast_to(tint, xyz.shape).reshape(-1, 3))
        ids = np.arange(start, self.count, dtype=np.int32).reshape(-1, rows, cols)
        a = ids[:, :-1]
        if wrap:
            b = np.roll(a, -1, axis=-1)
        else:
            a, b = a[..., :-1], a[..., 1:]
        quads = np.stack((a, b, b + cols, a + cols), axis=-1).reshape(-1, 4)
        self.quads.append(quads[:, ::-1] if reverse else quads)
        self.materials.append((mat, len(quads)))
        self.groups[bone].extend(range(start, self.count))
        return section

    def loft(self, mat, rows, *, bone="head", n=24):
        """Rows are (height, horizontal radius, depth, center x, center y)."""
        z, w, d, x, y = np.asarray(rows).T[:, :, None]
        angle = np.arange(n) * 2 * pi / n
        return self.grid(mat, x + w * np.sin(angle), y - d * np.cos(angle), z, wrap=True, bone=bone)

    def lock(
        self,
        mat,
        controls,
        *,
        normal=(0, -1, 0),
        depth=0.55,
        steps=14,
        sides=8,
        bone="head",
        tint=1.0,
    ):
        """Sweep a convex lenticular section down a spatial guide with a width profile."""
        guide = spline(controls, steps)
        axis = guide[:, :3]
        xyz = tube(axis, np.maximum(0.003, guide[:, 3]), normal, depth, sides)
        return self.grid(mat, *np.moveaxis(xyz, -1, 0), wrap=True, bone=bone, tint=tint)

    def place(self, mesh, obj, unit, names):
        xyz = np.ascontiguousarray(np.concatenate(self.points) * unit, dtype=np.float32)
        faces = np.ascontiguousarray(np.concatenate(self.quads), dtype=np.int32)
        mesh.vertices.add(len(xyz))
        mesh.vertices.foreach_set("co", xyz.ravel())
        mesh.loops.add(faces.size)
        mesh.loops.foreach_set("vertex_index", faces.ravel())
        mesh.polygons.add(len(faces))
        mesh.polygons.foreach_set("loop_start", np.arange(0, faces.size, 4, dtype=np.int32))
        indices = np.repeat(
            [names.index(mat) for mat, _ in self.materials], [n for _, n in self.materials]
        ).astype(np.int32)
        mesh.polygons.foreach_set("material_index", indices)
        mesh.polygons.foreach_set("use_smooth", np.ones(len(faces), dtype=bool))
        attr = mesh.color_attributes.new(name="Paint", type="FLOAT_COLOR", domain="POINT")
        rgba = np.ones((len(xyz), 4), np.float32)
        rgba[:, :3] = np.concatenate(self.colors)
        attr.data.foreach_set("color", rgba.ravel())
        if self.guides:
            coords = np.zeros_like(xyz)
            tangents = np.zeros_like(xyz)
            for section, values, flow in self.guides:
                coords[section] = values
                tangents[section] = flow
            for name, data in (("Comb", coords), ("HairFlow", tangents)):
                attr = mesh.attributes.new(name=name, type="FLOAT_VECTOR", domain="POINT")
                attr.data.foreach_set("vector", data.ravel())
        mesh.update(calc_edges=True)
        for name, indices in self.groups.items():
            obj.vertex_groups.new(name=name).add(indices, 1.0, "REPLACE")
        if self.features and self.features["proportions"].get("neck_follow"):
            from hamr.scripts.portrait_features import weight_neck

            weight_neck(
                obj,
                self.groups["neck"],
                xyz[:, 2] / unit,
                self.features["proportions"]["neck_follow"],
            )
        obj.shape_key_add(name="Basis")
        for name, changes in self.morphs.items():
            key = obj.shape_key_add(name=name, from_mix=False)
            key.value = 0
            posed = xyz.copy()
            for section, target in changes:
                posed[section] = target.reshape(-1, 3) * unit
            key.data.foreach_set("co", posed.ravel())


def skeleton():
    joints = {}
    for key, z, h in (
        ("hips", 50, 55),
        ("spine", 55, 65),
        ("chest", 65, 72),
        ("upperChest", 72, 80),
        ("neck", 80, 86),
        ("head", 86, 97),
    ):
        joints[key] = ((0, 0, z), (0, 0, h))
    joints["jaw"] = ((0, -1, 89), (0, -4, 87))
    for side, s in (("left", 1), ("right", -1)):
        joints[side + "Eye"] = ((s * 2, -3, 92), (s * 2, -5, 92))
        for name, a, b in (
            ("Shoulder", 1, 9),
            ("UpperArm", 9, 25),
            ("LowerArm", 25, 40),
            ("Hand", 40, 48),
        ):
            joints[side + name] = ((a * s, 0, 78.8), (b * s, 0, 78.8))
        x = s * 4
        for name, a, b in (("UpperLeg", 50, 27), ("LowerLeg", 27, 4)):
            joints[side + name] = ((x, 0, a), (x, 0, b))
        joints[side + "Foot"] = ((x, 0, 4), (x, -5, 1))
        joints[side + "Toes"] = ((x, -5, 1), (x, -8, 1))
    return joints


def neckline(m):
    # Cut the neckline down to a V in front, retaining a raised back collar.
    a = np.arange(48) * pi / 24
    v = np.array([0, 0.5, 1.0])[:, None]
    dip = np.maximum(1 - abs(np.sin(a)), 0) * (np.cos(a) > 0)
    for mat, top, bottom, r1, r2, d1, d2 in [
        ("Ivory", 84.4, 83.45, 2.47, 2.81, 2.36, 2.78),
        ("Trim", 83.45, 83.17, 2.81, 3, 2.78, 2.89),
        ("Scarf", 83.17, 80.85, 3, 4.29, 2.89, 3.95),
        ("Trim", 80.85, 80.69, 4.29, 4.42, 3.95, 4.03),
        ("Ivory", 80.69, 79.95, 4.42, 4.85, 4.03, 4.41),
    ]:
        x = ((1 - v) * r1 + v * r2) * np.sin(a)
        z = (1 - v) * top + v * bottom - (2.9 + 0.17 * (84 - top)) * dip
        y = -((1 - v) * d1 + v * d2) * np.cos(a) - dip * (1.59 + 0.049 * (84 - top))
        m.grid(mat, x, y, z, reverse=True, wrap=True, bone="upperChest")
    for mat, y, k in [("Trim", -5.03, 1), ("Camellia", -5.13, 0.77)]:
        m.loft(
            mat,
            [
                (79 + (z - 79) * k, w * k, w * 0.32, 0, y + 0.44 * (z - 79))
                for z, w in [
                    (78.07, 0.02),
                    (78.46, 0.45),
                    (78.82, 0.57),
                    (79.19, 0.44),
                    (80.05, 0.02),
                ]
            ],
            bone="upperChest",
            n=12,
        )
    for s in (-1, 1):
        for path in [
            [
                (4.8, -3.99, 77, 0.025),
                (6.5, -3.37, 78.6, 0.06),
                (6, -3.18, 79.8, 0.038),
                (5.24, -3.44, 79.43, 0.02),
            ],
            [(6.37, -3.39, 78.44, 0.016), (5.36, -3.83, 78.24, 0.17), (4.99, -3.96, 78.64, 0.01)],
            [(6.37, -3.39, 78.44, 0.026), (6.9, -3.08, 79.35, 0.14), (7.22, -2.87, 79.47, 0.007)],
            [(6.12, -3.5, 78.08, 0.008), (7.16, -3.12, 78.3, 0.17), (7.82, -2.71, 77.87, 0.002)],
        ]:
            m.lock(
                "Trim",
                [(s * x, y, z, w) for x, y, z, w in path],
                bone="chest",
                depth=0.44,
                sides=5,
                steps=10,
            )


def costume(m):
    # The jaw casts a warm V-shaped shadow. Keep it with the neck across exports.
    a = np.arange(24) * pi / 12
    dip = np.cos(a) ** 2 * (np.cos(a) > 0)
    z = np.array([77, 81, 86, 86.36, 89])[:, None] - np.array([0, 0, 1.5, 1.5, 0])[:, None] * dip
    x = np.array([3, 2.4, 2.2, 2.23, 2.5])[:, None] * np.sin(a)
    y = 0.3 - np.array([3, 2.3, 2.1, 2.12, 2.8])[:, None] * np.cos(a)
    shade = np.array([0, 0, 0, 1, 1])[:, None, None]
    m.grid("Skin", x, y, z, bone="neck", wrap=True, tint=1 - shade * [0.135, 0.33, 0.3])
    if m.features:
        from hamr.scripts.portrait_features import clothes

        clothes(m, m.features["outfit"] == "high-collar")
        return
    m.loft(
        "Outfit",
        [
            (53, 8, 5, 0, 0),
            (62, 6, 4, 0, 0),
            (69, 7.6, 5, 0, -0.5),
            (73, 8.6, 5.9, 0, -1),
            (76, 9.2, 5.3, 0, -0.6),
            (79, 10, 4, 0, 0),
            (80, 8, 3.6, 0, 0),
            (81, 3, 2.7, 0, 0),
        ],
        bone="chest",
        n=36,
    )
    m.loft("Scarf", [(56, 7.9, 5, 0, 0), (64, 6.9, 4.9, 0, 0)], bone="spine")
    m.loft(
        "Outfit", [(37, 13, 9, 0, 0), (44, 11, 7, 0, 0), (57, 7.8, 5.1, 0, 0)], bone="hips", n=36
    )
    m.loft("Trim", [(37, 13.1, 9.1, 0, 0), (37.5, 13, 9, 0, 0)], bone="hips", n=36)
    neckline(m)
    for side, s in (("left", 1), ("right", -1)):
        x = 4 * s
        for bone, mat, rows in [
            ("UpperLeg", "Ink", [(26, 2.1), (36, 3.1), (49, 3.8)]),
            ("LowerLeg", "Ink", [(3, 1.6), (15, 2.3), (20, 2.55), (28, 2)]),
            ("LowerLeg", "Scarf", [(2, 2), (14, 2.6)]),
            ("LowerLeg", "Trim", [(13.5, 2.66), (14, 2.66)]),
        ]:
            m.loft(mat, [(z, r, r, x, 0) for z, r in rows], bone=side + bone, n=16)
        m.loft(
            "Scarf",
            [(0, 2, 5, x, -3), (1.6, 2.2, 5.2, x, -3), (4, 2, 2.4, x, 0)],
            bone=side + "Foot",
        )
        for bone, mat, coords in [
            ("UpperArm", "Skin", [(8, 1.91), (14, 2.3), (24, 1.65), (26, 1.6)]),
            ("UpperArm", "Outfit", [(6.26, 0.02), (7.24, 2.28), (9, 2.93), (12, 2.9), (13, 2.86)]),
            ("UpperArm", "Trim", [(12.8, 2.9), (13.3, 2.88)]),
            ("LowerArm", "Scarf", [(24.8, 1.8), (29, 2.1), (40, 1.2)]),
            ("LowerArm", "Trim", [(25.5, 1.99), (26.2, 2.02)]),
            ("Hand", "Skin", [(39, 1.1), (43, 1.6), (47.5, 0.1)]),
        ]:
            m.lock(
                mat,
                [(s * d, 0, 78.8, r) for d, r in coords],
                depth=1,
                steps=10 if mat == "Outfit" else 7,
                sides=16,
                bone=side + bone,
            )


# Width, front and back of the skull, sampled from chin to crown.
PROFILE = np.array(
    [
        (86, 0.08, -3.21, -3.15),
        (86.35, 0.91, -3.72, -2.2),
        (87, 1.91, -3.96, 0.2),
        (88, 2.99, -4.28, 2.5),
        (89.5, 3.94, -4.36, 4.05),
        (91, 4.32, -4.32, 4.7),
        (92.5, 4.47, -4.33, 5),
        (94, 4.58, -4.55, 5.12),
        (96, 4.31, -4.2, 4.82),
        (97.5, 3.53, -3.45, 4),
        (98.6, 2, -1.9, 2.5),
        (99, 0.1, 0.2, 0.4),
    ]
)


def profile(z):
    return tuple(np.interp(z, PROFILE[:, 0], v) for v in PROFILE.T[1:])


def face_y(x, z):
    w, front, back = profile(z)
    r = np.minimum(abs(x) / w, 1.0)
    y = front + 0.5 * (back - front) * (1 - np.sqrt(1 - r**2.45))
    nose = np.exp(-((x / 0.48) ** 2)) * (
        0.86 * np.exp(-(((z - 89.95) / 0.389) ** 2)) + 0.32 * np.exp(-(((z - 90.85) / 1.23) ** 2))
    )
    return y - nose - 0.29 * np.exp(-((x / 1.16) ** 2) - ((z - 88.38) / 0.43) ** 2)


def makeup(x, z, size):
    """Paint soft cheek and lid regions in the face's local coordinates."""
    r = abs(x)
    t = (r - 2.11) / (1.36 * size)

    def wash(dx, dz):
        return np.exp(-(dx**2) - dz**2)[..., None]

    cheek = wash((r - 2.56) / 1.32, (z - 90.47 - 0.22 * (r - 2.56)) / 0.57)
    shine = wash((r - 1.96) / 0.94, (z - 91.08) / 0.27)
    socket = wash(t / 1.03, (z - 92.61 + 0.28 * t**2) / 0.44)
    lower = wash((t - 0.24) / 0.79, (z - 91.39 - 0.31 * t**2) / 0.18)
    wing = wash((t - 0.82) / 0.46, (z - 92.17) / 0.46)
    bridge = wash(r / 0.24, (z - 90.14) / 0.298)
    return (
        1
        - cheek * [0.006, 0.19, 0.146]
        + shine * [0.13, 0.09, 0.11]
        - socket * [0.085, 0.43, 0.37]
        - lower * [0.045, 0.21, 0.18]
        - wing * [0.29, 0.56, 0.46]
        + bridge * [0.132, 0.11, 0.11]
    )


def face(m):
    z = np.linspace(86, 99, 64)[:, None]
    w, front, back = profile(z)
    a = np.r_[np.arange(-18, 18) * pi / 36, np.arange(14) * pi / 14 + pi / 2]
    x = w * np.sin(a)
    y = np.where(np.cos(a) > 0, face_y(x, z), 0.5 * (front + back - (back - front) * np.cos(a)))
    tint = makeup(x, z, m.eye_size)
    if m.features:
        from hamr.scripts.portrait_features import cosmetics

        tint = cosmetics(m, x, z)
    elif m.rose:
        from hamr.scripts.lid_art import rouge

        tint = rouge(x, z, m.eye_size, tint)
    tint = np.where((np.cos(a) > 0)[:, None], tint, 1.0)
    m.grid("Skin", x, y, z, wrap=True, tint=tint)
    if m.groom:
        m.groom.skin = m.points[-1].reshape(*x.shape, 3)
    for side, s in (("left", 1), ("right", -1)):
        m.lock(
            "Skin",
            [
                (s * 4, -0.75, 89, 0.13),
                (s * 4.46, -0.8, 90, 0.6),
                (s * 4.63, -0.66, 91.6, 0.65),
                (s * 4.63, -0.62, 92, 0.1),
            ],
            sides=14,
        )
        first, start = len(m.points), m.count
        eye(m, s, side)
        if m.features and m.features.get("eye_fit", {}).get(side, {}).get("travel"):
            from hamr.scripts.portrait_layers import expression_keys

            expression_keys(m, s, side, first, start)
    if m.rose:
        # A short tapered pearl stroke across the high point of the nose.
        u = np.linspace(-0.99, 0.99, 9)
        x = -0.036 + 0.072 * u
        z = 90.028 + np.linspace(-1, 1, 5)[:, None] * 0.123 * (1 - abs(u) ** 1.45)
        m.grid("Glint", x, face_y(x, z) - 0.035, z)
    mouth(m)


def eyelashes(m, side, s, t, lid, *, lower=False):
    """Grow small fans from the actual open and closed liner surfaces."""

    if m.fans or m.features:
        from hamr.scripts.lid_art import fans

        return fans(m, side, s, t, lid, lower=lower)
    opened, closed = lid
    centers = (
        (0.14, 0.32, 0.46, 0.55, 0.71, 0.83, 0.91)
        if lower
        else (-0.52, -0.29, -0.09, 0.11, 0.24, 0.44, 0.55, 0.72, 0.86, 0.94)
    )
    # Sweep both poses and all fans in one batch, retaining per-strand morph slices.
    i, j = np.indices((len(centers), 1 if lower else 3)).reshape(2, -1, 1)
    if not lower:
        j -= 1
    center = np.asarray(centers)[i]
    phase = 2.4 * i + 1.7 * j + 0.3 * s
    u = np.linspace(0, 1, 5)
    length = (0.95 + 0.1 * np.sin(phase)) * (1 - 0.19 * abs(j))
    if lower:
        length *= 0.17 - 0.15 * (center - 0.65) ** 2
    else:
        length *= 0.51 - 0.27 * (center - 0.72) ** 2
    fan = 0.51 + 0.63 * center + 0.10 * np.cos(phase)
    dx = s * length * (fan * (0.42 * u + 0.58 * u**2) + j * (0.21 * u**2 - 0.25 * u))
    forward = length * (1.31 * u - 0.69 * u**2)
    lift = length * (0.8 * u - (0.09 + 0.23 * center**2) * u**2)
    thickness = 0.028 if lower else np.where(j == 0, 0.082, 0.045)
    radius = thickness * (1 + 0.13 * np.sin(phase)) * (1 - 0.968 * u) ** 1.3
    closed_lift = -0.68 * lift if lower else 0.60 * lift - 0.71 * length * u
    a = (center + 0.036 * j).ravel()
    rows = np.stack((opened, closed))[:, len(opened) // 2]
    idx = np.searchsorted(t, a)
    f = ((a - t[idx - 1]) / (t[idx] - t[idx - 1]))[:, None]
    roots = rows[:, idx - 1] * (1 - f) + rows[:, idx] * f
    dz = np.stack((-lift if lower else lift, closed_lift))
    axes = roots[:, :, None] + np.stack(np.broadcast_arrays(dx, -forward, dz), axis=-1)
    poses = tube(axes, radius, (0, 0, 1), 0.86, 3)
    tint = (0.78 + 0.58 * u)[:, None, None]
    section = m.grid(
        "Brow" if lower else "Lashes",
        *np.moveaxis(poses[0], -1, 0),
        wrap=True,
        bone=side + "Eye",
        tint=tint,
    )
    stride = poses.shape[2] * poses.shape[3]
    m.morphs["blink" + side.title()].extend(
        (slice(start, start + stride), target)
        for start, target in zip(range(section.start, section.stop, stride), poses[1], strict=True)
    )


def basic_iris(m, s, t, upper, lower, patch):
    # Radial fibres, dark limbus, a luminous amber crescent and a cast lid shadow.
    u = np.linspace(-0.999, 0.999, 53)
    center = -0.055
    iris_gain = m.features["proportions"]["iris_scale"] if m.features else 1
    t_iris = 0.477 * iris_gain * u + center
    arc = np.sqrt(1 - u**2)
    top = np.minimum(92.086 + 0.608 * iris_gain * arc, np.interp(t_iris, t, upper))
    bottom = np.maximum(92.086 - 0.608 * iris_gain * arc, np.interp(t_iris, t, lower))
    if m.features:
        # Clip the iris to the tilted lid opening, including its lateral tips.
        bottom = np.minimum(bottom, top)
    z = bottom + np.linspace(0, 1, 21)[:, None] * (top - bottom)
    vertical = (z - 92.086) / (0.608 * iris_gain)
    rad = np.hypot(u, vertical)
    angle = np.arctan2(vertical, u)
    fibres = (
        0.18 * np.sin(31 * angle + rad * 2)
        + 0.095 * np.sin(18 * angle - 4 * rad)
        + 0.159 * np.sin(49 * angle)
    )
    glow = np.exp(-(((rad - 0.573) / 0.182) ** 2)) * np.clip(-vertical * 2.9, 0, 1)
    light = np.clip((92.35 - z) * 1.54, 0, 1)
    amber = light**1.6 * (0.82 + fibres) + glow * (0.34 + fibres)
    iris = np.stack(
        [0.063 + amber * 1.13, 0.025 + amber**2, 0.135 + 0.28 * amber + 0.49 * glow], axis=-1
    )
    rim = np.clip((rad[..., None] - 0.79) * 6.8, 0, 1)
    iris = iris * (1 - rim) + rim * [0.043, 0.018, 0.096]
    patch("Iris", t_iris, z, 0.066, iris)

    def dot(mat, cx, cz, w, h, d, n=9):
        q = np.linspace(-0.999, 0.999, n)
        if m.features:
            tx = center + (cx - center + q * w) * iris_gain
            zz = (
                92.086
                + (
                    cz
                    - 92.086
                    + np.linspace(-1, 1, 7 if w > 0.1 else 3)[:, None] * h * np.sqrt(1 - q * q)
                )
                * iris_gain
            )
            patch(
                "Pupil" if mat == "Lashes" else mat,
                tx,
                np.clip(zz, np.interp(tx, t, lower), np.interp(tx, t, upper)),
                d,
            )
            return
        patch(
            mat,
            cx + q * w,
            cz + np.linspace(-1, 1, 7 if w > 0.1 else 3)[:, None] * h * np.sqrt(1 - q * q),
            d,
        )

    dot("Wine", center, 92.11, 0.164, 0.249, 0.083, 17)
    dot("Lashes", center, 92.13, 0.146, 0.223, 0.098, 17)
    dot("Glint", center - s * 0.179, 92.202, 0.066, 0.072, 0.143, 13)
    dot("Glint", center - s * 0.092, 92.143, 0.026, 0.029, 0.14)
    dot("Glint", center + s * 0.246, 91.957, 0.031, 0.04, 0.14)
    for a, r in [(-0.25, 0.018), (-0.134, 0.024), (0.058, 0.014), (0.206, 0.025)]:
        dot("Honey", center + s * a, 91.79 + 1.93 * a * a, r, r * 1.4, 0.111, n=6)


def eye(m, s, side, *, stage=None):
    width = 1.36 * m.eye_size
    fit = None
    if m.features:
        from hamr.scripts.portrait_features import aperture

        fit, width, tilt = aperture(m, side)

    if fit and fit.get("template"):
        from hamr.eyes.retarget import apply

        apply(m, s, side, fit, width, tilt, face_y)
        return eyebrow(m, s, side)

    brush = fit and fit.get("brush")

    def patch(mat, t, z, offset, tint=1.0, lid=False):
        x = s * ((m.plan[0] if m.features else 2.11) + width * t)
        # A shallow corneal dome common to all iris, sclera and reflection layers.
        bulge = 0.088 * np.maximum(0, 1 - t * t - ((z - 92.05) / 0.57) ** 2)
        y = face_y(x, z) - offset - bulge
        section = m.grid(mat, x, y, z, bone=side + "Eye", reverse=s < 0, tint=tint)
        if mat.startswith(("pigment.", "light.")):
            m.groups[mat].extend(range(section.start, section.stop))
        closed = 91.77 + 0.17 * t**2
        if m.features:
            closed += tilt * t
            if fit:
                from hamr.scripts.portrait_features import lift

                closed += lift(fit, t)
        if lid:
            # Meet at a shared seam even where the inner liner is hair-thin.
            nz = closed + (-0.53 if mat == "Brow" else 0.53) * (z - z[0])
        else:
            nz = closed + (z - 92.38) * 0.02
        target = np.stack(
            np.broadcast_arrays(x, face_y(x, nz) - (0.136 if lid else -0.027), nz), axis=-1
        )
        m.morphs["blink" + side.title()].append((section, target))
        if lid:
            if m.groom:
                m.groom.lid_starts.setdefault((side, mat), section.start + len(t))
            return np.stack(np.broadcast_arrays(x, y, z), axis=-1), target

    t = np.linspace(-0.999, 0.999, 33)
    v = np.linspace(0, 1, 9)[:, None]
    h = np.maximum(0, 1 - t * t) ** 0.78
    upper = 92 + 0.086 * t + 0.424 * h
    lower = 92 + 0.086 * t - (0.312 + 0.074 * t) * h
    if m.features:
        from hamr.scripts.portrait_features import lids

        upper, lower = lids(m, t, side)
        if stage == "inbetween":
            from hamr.scripts.portrait_features import lift

            seam = 91.77 + 0.17 * t**2 + tilt * t + lift(fit, t)
            upper, lower = 0.5 * (upper + seam), 0.5 * (lower + seam)
        elif stage in ("soft", "alert"):
            delta = fit["travel"] * (1 if stage == "alert" else -1)
            # Keep a positive aperture even at minimum lid gains and maximum travel.
            delta = np.maximum(delta, -0.8 * (upper - lower) / np.maximum(1.11 * h, 1e-8))
            upper = upper + delta * (0.58 + 0.42 * h)
            lower = lower + delta * (0.58 - 0.69 * h)
    patch(
        "Ivory", t, lower + v * (upper - lower), 0.033, 1 - v[..., None] ** 3 * [0.51, 0.53, 0.38]
    )
    if fit:
        from hamr.scripts.portrait_iris import iris as fitted_iris

        fitted_iris(patch, t, upper, lower, s, m.features["proportions"]["iris_scale"], fit)
    else:
        basic_iris(m, s, t, upper, lower, patch)

    v = np.linspace(0, 1, 3)[:, None]
    lash_edge = upper - 0.051 * h
    liner_width = 0.009 + 0.138 * h + 0.17 * ((t + 1) / 2) ** 1.6
    if m.fans:
        liner_width = 0.007 + 0.123 * h + 0.236 * ((t + 1) / 2) ** 1.82
    if m.features:
        liner_width *= m.features["makeup"]["liner"]
        if fit:
            liner_width *= fit["liner"] * (0.72 + 0.32 * np.sin((t + 1) * 1.21))
    if brush:
        liner_width = (
            np.interp(t, np.linspace(-1, 1, len(brush)), brush)
            * fit["liner"]
            * m.features["makeup"]["liner"]
        )
        lash_edge = upper - 0.029 * h
    liner = patch(
        "Lashes",
        t,
        lash_edge + v * liner_width,
        0.147,
        lid=True,
    )
    lash_line = patch(
        "Brow", t, lower + v * (0.009 + 0.011 * h + 0.074 * np.maximum(t, 0) ** 2), 0.072, lid=True
    )
    if m.groom:
        m.groom.lids[side] = (s, t, liner, lash_line)
    if m.features or m.fans or not m.groom or m.groom.options["preset"] == "anime":
        if brush:
            from hamr.scripts.portrait_layers import brush_fans

            brush_fans(m, side, s, t, liner, fit)
        else:
            eyelashes(m, side, s, t, liner)
            eyelashes(m, side, s, t, lash_line, lower=True)

    v = np.array([[0.0], [1.0]])
    # Follow the lid with a tapered rose crease and broken champagne highlight.
    if brush:
        from hamr.scripts.portrait_layers import folded_line

        folded_line(patch, t, upper, lower)
    elif m.rose:
        from hamr.scripts.lid_art import crease

        crease(t, upper, lower, patch)
    else:
        fold = upper + 0.116 + 0.265 * h
        patch("Rouge", t, fold + v * 0.047 * h, 0.064, tint=[1.07, 1.32, 1.23])
        b = np.linspace(0, 1, 18)
        q = -0.79 + 1.06 * b
        patch("Pearl", q, np.interp(q, t, fold) - 0.092 + v * 0.051 * np.sin(b * pi), 0.071)
        b = np.linspace(0, 1, 17)
        q = -0.81 + b * 1.09
        patch("Pearl", q, np.interp(q, t, lower) - 0.09 + v * 0.05 * np.sin(b * pi), 0.059)

    # Share the liner's last edge in both poses, then sweep up to a fine point.
    b = np.linspace(0, 1, 11)
    patch(
        "Lashes",
        t[-1] + (0.18 if brush else 0.361) * b,
        lash_edge[-1]
        + (0.16 if brush else 0.285) * b
        + 0.065 * b**2
        + v * liner_width[-1] * (1 - 0.999 * b) ** (1.12 if brush else 1.5),
        0.147 + 0.23 * b,
        lid=True,
    )
    eyebrow(m, s, side)


def eyebrow(m, s, side):
    m.lock(
        "Brow",
        [
            (s * r, face_y(r, z) - 0.064, z, w)
            for r, z, w in [
                (0.65, 93.46, 0.015),
                (1.8, 93.62, 0.124),
                (2.95, 93.64, 0.078),
                (3.79, 93.39, 0.003),
            ]
        ],
        depth=0.48,
        tint=np.linspace(3.15 if m.rose else 2.38, 1.25 if m.rose else 0.94, 14)[:, None, None],
    )

    if m.groom:
        m.groom.brows[side] = m.points[-1].reshape(14, 8, 3)
        return

    # Short brow hairs rise at the inner corner and lie flatter toward the arch.
    u = np.linspace(0, 1, 5)[:, None]
    rng = np.random.default_rng(41 + s)
    a = np.linspace(0, 1, 30)[:, None, None]
    shift, scale, base, rise, shade = rng.uniform(
        [-0.04, 0.7, 0.025, 0.1, 0.74], [0.04, 1.28, 0.08, 0.18, 1.2], (len(a), 5)
    ).T[..., None, None]
    start = 0.71 + 2.62 * a + shift
    reach = (0.085 + 0.31 * a) * scale
    x = s * (start + reach * u)
    arch = 93.45 + 0.20 * np.sin(0.94 * (abs(x) - 0.65))
    z = arch - base + rise * (1 - 0.38 * a) * (1 - (1 - u) ** 2)
    z = z + 0.011 * (1 - 0.97 * u) * [-1, 1]
    m.grid(
        "Brow",
        x,
        face_y(x, z) - 0.119,
        z,
        reverse=s > 0,
        tint=((1.75 - 0.95 * a) * shade)[..., None],
    )


def mouth(m):
    t = np.linspace(-0.997, 0.997, 33)
    v = np.linspace(0, 1, 6)[:, None]
    x = t * 1.21
    line = 88.48 + 0.13 * t**4 + 0.017 * np.cos(6 * t)
    fullness = 1 - t * t
    for mat, z, offset in (
        ("Lip", line + v * fullness * (0.12 - 0.05 * np.cos(8 * t)), 0.038),
        ("Rose", line - v * fullness * 0.251, 0.04),
        ("Wine", line + (v - 0.5) * (0.039 + 0.03 * fullness), 0.066),
    ):
        tint = 1.0
        if mat == "Rose":
            gloss = np.exp(-(((t + 0.088) / 0.181) ** 2) - ((v - 0.55) / 0.216) ** 2)
            tint = (
                1 - (1 - t[:, None] ** 2) * [0, 0.32, 0.16] + gloss[..., None] * [0.34, 1.89, 1.98]
            )
        section = m.grid(
            mat, x, face_y(x, z) - offset, z, bone="jaw", reverse=mat == "Rose", tint=tint
        )
        for name, curve, gap in [("happy", 0.24, 0.055), ("sad", -0.36, 0), ("aa", 0, 0.34)]:
            opening = {"Rose": -1, "Lip": 1, "Wine": 2 * v - 1}[mat]
            nz = z + curve * t * t + gap * opening * fullness
            m.morphs[name].append(
                (section, np.stack(np.broadcast_arrays(x, face_y(x, nz) - offset, nz), axis=-1))
            )
    for s in (-1, 1):
        m.lock(
            "Lip",
            [
                (s * r, face_y(r, z) - 0.045, z, w)
                for r, z, w in [(0.15, 89.56, 0.008), (0.24, 89.59, 0.032), (0.35, 89.65, 0.005)]
            ],
            steps=6,
            sides=5,
        )


def hair(m, colors, *, waves=None, highlight=0.6):
    roots, mid, tips = colors
    theta = np.arange(40) * pi / 20
    # Lift the cap over the outer lashes without exposing the scalp at the part.
    front = np.maximum(np.cos(theta), 0)
    start = -0.75 + 1.41 * front**2 + 0.27 * np.exp(-(((front - 0.69) / 0.17) ** 2))
    if waves is not None:
        start += 0.14 * front**6
    phi = start + (1.56 - start) * np.linspace(0, 1, 12)[:, None]
    m.grid(
        "Hair",
        5.12 * np.cos(phi) * np.sin(theta),
        0.52 - 5.72 * np.cos(phi) * np.cos(theta),
        92.8 + 6.86 * np.sin(phi),
        wrap=True,
        tint=roots * [0.76, 0.68, 0.79],
        comb=np.stack(
            [
                16 * np.sin(theta) + 0.9 * np.sin(phi),
                15 * np.cos(theta) + 0.78 * np.cos(phi),
                3.0 + 1.5 * np.sin(phi),
            ],
            axis=-1,
        ),
    )

    if m.groom:
        m.groom.cap = m.points[-1].reshape(len(phi), len(theta), 3)
    rng = np.random.default_rng(321)

    layered = m.lock_layouts is not None
    if layered:
        from hamr.scripts.flow import section_grid

    def sweep(
        path,
        normal=(0, -1, 0),
        depth=0.38,
        n=19,
        sides=10,
        wisps=(1,),
        value=1.0,
        sheen=0.53,
        lock=None,
    ):
        guide = spline(path, n)
        axis = guide[:, :3]
        if layered and path[0][2] > 97 and path[1][1] < -1:
            # Roll from the crown to the face without a flip at a vertical parting.
            normal = normalize((axis - (0.0, 0.52, 92.8)) * (0.54, 1.0, 0.86))
            normal[:, 2] = np.maximum(0, normal[:, 2])
            normal[:, 1] = np.minimum(-0.23, normal[:, 1])
        if m.features:
            from hamr.scripts.portrait_hair import ribbon

            xyz = ribbon(axis, guide[:, 3], lock, sides)
        else:
            xyz = tube(axis, np.maximum(0.003, guide[:, 3]), normal, depth, sides)
        a = np.arange(sides) * 2 * pi / sides
        t = np.linspace(0, 1, n)[:, None]
        dye = (
            mid + (roots - mid) * np.maximum(1 - 2 * t, 0) + (tips - mid) * np.maximum(2 * t - 1, 0)
        )
        phase = rng.uniform(0, 2 * pi)
        if layered:
            xyz = section_grid(axis, xyz, phase)
        # The reflection arcs across neighbouring bangs at a common height.
        # Long falls and the ponytail catch light farther down their own length.
        ripple = 0.025 * np.sin(5 * a + phase) + 0.021 * np.cos(2 * a)
        if path[0][2] > 97 and path[1][1] < -1.5:
            along = (96.76 - xyz[..., 2] - 0.18 * abs(xyz[..., 0])) / 10
        else:
            along = t - 0.34 + 0.042 * np.sin(a + phase)
        offset = along + ripple
        contrast = m.features["cut"].get("stroke_contrast", 1) if m.features else 1
        if m.features:
            offset -= lock.crest + 0.016 * lock.ridge * np.sin(2 * a + 3 * t)
        reflection = np.exp(-((offset / 0.064) ** 2))
        grooves = 0.079 * np.cos(5 * a + phase) + 0.058 * np.sin(3 * a + t * 3)
        shade = 0.23 + 0.45 * np.maximum(0, np.cos(a)) ** 0.8 + contrast * grooves
        shade += 0.062 * np.sin(7 * t + phase) - 0.14 * np.exp(-12 * t)
        if m.features:
            # Soften the small self-shadow bands on overlapping painted locks.
            shade = 0.72 * shade + 0.29
            if lock.ridge:
                shade += lock.ridge * 0.073 * np.sin(a + 0.87 * t)
        # Keep a coloured version of the glint in Paint for portable viewers.
        glint = highlight * sheen * reflection
        tint = dye[:, None] * np.clip(value * shade[..., None], 0.1, 1)
        tint += (1 - tint) * glint[..., None]
        distance = 2 * (offset + 0.312)
        width = max(p[3] for p in path)
        coords = np.stack(
            np.broadcast_arrays(19 * width * np.sin(a), 8 * width * np.cos(a), distance),
            axis=-1,
        )
        section = m.grid("Hair", *np.moveaxis(xyz, -1, 0), wrap=True, tint=tint, comb=coords)
        if m.features and m.features["cut"].get("lock_fit", {}).get(lock.name, {}).get("path"):
            m.groups["Lock." + lock.name].extend(range(section.start, section.stop))

        if m.groom:
            m.groom.locks.append((xyz, width))
            # Keep the random sequence used to shade subsequent locks.
            rng.random(2 * len(wisps))
            return

        # Peel fine ribbons off alternate edges, keeping the roots inside the lock.
        for i, edge in enumerate(wisps):
            angle = edge * (1.34 + 0.31 * np.sin(phase + i))
            j = round(angle * sides / (2 * pi)) % sides
            radial = normalize(xyz[:, j] - axis)
            spread = rng.uniform(0.11, 0.32) * min(1.5, width + 0.4)
            wave = np.sin(pi * t) * (0.75 + 0.42 * np.sin(2 * pi * t + phase + i))
            inset = np.minimum(0.047, guide[:, 3:4] * 0.6)
            gap = spread * (wave + 0.49 * t**3) - inset * (1 - t)
            radius = rng.uniform(0.012, 0.024) * (1 - 0.95 * t**2)
            strand = xyz[:, j : j + 1] + radial[:, None] * (gap + radius * [-1, 1])[..., None]
            m.grid(
                "Hair",
                *np.moveaxis(strand, -1, 0),
                tint=dye[:, None] * 0.84,
                comb=coords[:, j : j + 1] + np.array([[0, 0, 0], [0.42, 0, 0]]),
            )

    if waves is None:
        _classic_fringe(sweep)
    else:
        from hamr.scripts.swept import portrait_path

        for lock in waves:
            long_path = len(lock.path) >= 7
            rows, sides = (20, 8) if long_path else (12, 6)
            if layered:
                broad = max(p[3] for p in lock.path) > 0.043
                rows, sides = (24, 10) if broad else (16, 7) if long_path else (12, 6)
                if not m.groom:
                    rows, sides = (19, 8) if broad else (15, 6) if long_path else (11, 5)
                if lock.name.startswith("Part •"):
                    rows, sides = (17, 8) if broad else (11, 5)
            sweep(
                portrait_path(lock),
                lock=lock,
                normal=(0, 0, 1) if lock.name.startswith("Part •") else (0, -1, 0),
                depth=lock.depth,
                value=lock.value,
                sheen=lock.sheen,
                n=rows,
                sides=sides,
                wisps=(),
            )
    if m.features:
        return
    for s in (-1, 1):
        # Broad side panels roll behind the ears, narrowing at the tie.
        for i in range(4):
            a = 0.27 * i
            # The second right roll would otherwise barely pierce the fitted cap.
            inset = 0.32 if m.woven and s > 0 and i == 1 else 0.0
            sweep(
                [
                    (-1.14, -1 + i * 0.73, 98.59 - 0.1 * i, 0.07),
                    (s * (3.21 - a), -1 + i * 1.26, 98.38 - 0.24 * i - inset, 0.78),
                    (s * (4.82 - 0.66 * a), 0.23 + 1.35 * i, 95.91 - 0.42 * i, 1.37),
                    (s * (5.06 - 1.35 * a), 1.28 + 1.29 * i, 92.23 - 0.43 * i, 1.2),
                    (s * (4.2 - i * 0.67), 2.95 + 0.84 * i, 89.03, 1.11),
                    (s * 0.49, 5.43, 86.66, 0.23),
                ],
                (s, 0.18 + i * 0.29, 0),
                n=20,
            )
        sweep(
            [
                (s * 4.6, -0.8, 94, 0.1),
                (s * 5.34, -0.54, 92, 0.72),
                (s * 5.96, 0.18, 89.7, 0.69),
                (s * 5.19, 2.22, 88.24, 0.48),
                (s * 3.23, 4.29, 89.7, 0.03),
            ],
            (s, -0.6, 0),
        )
        if waves is None:
            sweep(
                [
                    (s * 4.39, -1.84, 93.92, 0.02),
                    (s * 4.98, -2.54, 90.68, 0.37),
                    (s * 5.05, -2.97, 86.51, 0.31),
                    (s * 4.57 + 0.11, -3.65, 81, 0.35),
                    (s * 5.08, -5.15, 78.88 + 0.34 * s, 0.26),
                    (s * 6.21 + 0.18, -5.49, 77.46 + 0.27 * s, 0.14),
                    (s * 6.05, -5.87, 76.19 + 0.27 * s, 0),
                ],
                (s * 0.24, -1, 0),
                n=24,
                wisps=(1, -1),
            )
        sweep(
            [
                (s * 4.8, -0.27, 94, 0.04),
                (s * 5.55, -0.21, 91, 0.12),
                (s * 6.39, 0.77, 89, 0.1),
                (s * 5.82, 2.04, 87.59, 0.067),
                (s * 4.24, 3.67, 88.02, 0),
            ],
            (s, -0.5, 0),
            depth=0.65,
            sides=6,
        )
        sweep(
            [
                (s * 2.3, -1, 98.4, 0.03),
                (s * 4.14, -1.48, 96.99, 0.3),
                (s * 5.21, -1.41, 94.3, 0.66),
                (s * 5.54, -0.1, 92.6, 0.54),
                (s * 5.27, 1.77, 90.3, 0.38),
                (s * 4.49, 3.2, 89.85, 0.007),
            ],
            (s, -0.51, 0),
            n=21,
        )
        sweep(
            [
                (s * 3.9, 2.1, 96.45, 0.018),
                (s * 5.14, 2.64, 94.75, 0.28),
                (s * 5.7, 3.42, 92.1, 0.35),
                (s * 4.82, 4.83, 89.47, 0.28),
                (s * 2.44, 5.76, 88.01, 0.19),
                (s * 0.81, 6.11, 87.1, 0.01),
            ],
            (s, 0.66, 0),
            n=20,
            sides=8,
        )
        # Silhouette curls fall away from the temples and turn back toward the nape.
        sweep(
            [
                (s * 3.3, 2.1, 97.31, 0.02),
                (s * 4.95, 3.8, 95.4, 0.13),
                (s * 5.68, 5.71, 91.88, 0.113),
                (s * 4.56, 6.24, 89.31, 0.092),
                (s * 2.17, 5.75, 88.47, 0.008),
            ],
            (s, 0.76, 0),
            n=24,
            sides=6,
        )
        if waves is None:
            sweep(
                [
                    (s * 4.81, -1.67, 92, 0.02),
                    (s * 5.32, -2.32, 89.8, 0.126),
                    (s * 5.78, -2.67, 86.4, 0.125),
                    (s * 5.59, -3.03, 83.3, 0.081),
                    (s * 4.78, -4.83, 80.57, 0.003),
                ],
                (s * 0.3, -1, 0),
                n=23,
                sides=6,
            )
        for k in (0, 1):
            # Comb the crown into the knot. Stagger the grooves at the parting.
            sweep(
                [
                    (-0.83, -2.21, 98.54, 0.065),
                    (s * (0.81 + 1.71 * k), 0.31, 99.22 - 0.84 * k, 0.94),
                    (s * (1.27 + 1.81 * k), 3.29, 98.44 - 1.17 * k, 1.26),
                    (s * (0.98 + 1.69 * k), 5.41, 96.04 - 0.86 * k, 1.49),
                    (s * (0.72 + 1.79 * k), 6.23 - 0.65 * k, 92.27, 1.58),
                    (s * (0.68 + 0.78 * k), 5.82 - 0.3 * k, 89.37, 1.37),
                    (s * 0.23, 5.48, 86.56, 0.36),
                ],
                None,
                depth=0.35,
                n=24,
                sides=10,
            )
    # Let the layered ponytail bow away from the collar and lower back.
    back = (
        (6.48, 10.25, 13.8, 14.6, 17, 19, 17, 15) if layered else (6, 8, 11.5, 9.6, 13, 14, 11, 9)
    )
    for i in range(7):
        a = 2 * pi * i / 7
        s = np.cos(a)
        y = np.sin(a)
        sweep(
            [
                (0, 5.16, 88, 0.4),
                (s * 1.1, back[0] + y, 85, 1.1),
                (s * 2.6, back[1] + 2 * y, 77, 1.89),
                (s * 3.88 - 1.05, back[2] + 3.39 * y, 68, 1.87),
                (s * 4.52 - 1.4, back[3] + 4.49 * y, 60 + s * 2, 1.54),
                (s * 5.4 + 1.23, back[4] + 4 * y, 52 + s * 3, 1.02),
                (s * 5.4 + 2.44 * y, back[5] + 4 * y, 45 + i * 0.85, 0.61),
                (s * 3.66 + 1, back[6] + 3 * y, 43 + i * 0.75, 0.24),
                (s * 2.7 - 1.7 * y, back[7] + 2 * y, 45 + i * 0.83, 0.003),
            ],
            (s, y, 0),
            depth=0.7,
            n=34,
        )


def _classic_fringe(sweep):
    # Locks spring from a left-of-center part and fan across the forehead.
    sweep(
        [
            (-1.17, -0.61, 99.23, 0.22),
            (-0.91, -2.12, 99.47, 0.77),
            (-0.43, -3.47, 99.24, 1.06),
            (1.17, -4.87, 96.81, 1.38),
            (2.98, -4.5, 94.96, 1.17),
            (4.69, -3.38, 93.21, 0.81),
            (6.38, -1.82, 92.1, 0.29),
            (7.29, -0.89, 92.54, 0),
        ],
        normal=np.linspace((0, -1, 0.74), (0, -1, 0), 36),
        n=36,
        sides=18,
        wisps=(-1,),
    )
    sweep(
        [
            (-1.12, -1.3, 98.41, 0.03),
            (0.78, -2.71, 98.54, 1.05),
            (3.24, -3.02, 96.97, 1.33),
            (4.69, -2.6, 94.54, 1.21),
            (5.78, -1.65, 92.7, 0.58),
            (6.69, 0.11, 90.51, 0.13),
            (5.52, 0.86, 89.22, 0.004),
        ],
        (0.54, -1, 0),
        n=26,
    )
    sweep(
        [
            (-1.14, -2.34, 99.14, 0.01),
            (-0.88, -4.82, 96.92, 0.29),
            (-0.32, -5.19, 94.1, 0.195),
            (0.53, -4.94, 92.04, 0.111),
            (2.47, -4.44, 90.93, 0.054),
            (4.27, -3.73, 91.76, 0),
        ],
        depth=0.56,
        n=34,
    )
    sweep(
        [
            (-1.22, -0.64, 99.2, 0.17),
            (-1.65, -2.21, 99.42, 0.74),
            (-2.38, -3.4, 98.81, 1.03),
            (-3.56, -3.78, 95.68, 1.06),
            (-4.88, -2.83, 93.86, 0.9),
            (-5.25, -1.48, 92.77, 0.63),
            (-4.6, 1.1, 92.15, 0.37),
            (-3.25, 4.26, 89.4, 0.03),
        ],
        # Rotate the section from the top of the crown toward the temple.
        np.linspace((-0.1, -1, 0.72), (-0.75, -1, 0), 24),
        n=24,
        sides=12,
        wisps=(),
    )
    sweep(
        [
            (-1.12, -3.38, 98.58, 0.04),
            (-1.79, -4.71, 96.54, 0.53),
            (-3.58, -4.02, 94.27, 0.26),
            (-4.48, -2.52, 92.2, 0.16),
            (-4.1, -2.96, 90, 0.094),
            (-3.62, -3.07, 89.41, 0),
        ],
        (-0.6, -1, 0),
    )

    # Overlap the broad sweep with a thinner return and a loose outer curl.
    sweep(
        [
            (-1.17, -1.36, 99.19, 0.06),
            (-0.61, -4.12, 98.07, 0.47),
            (0.42, -5.37, 95.78, 0.62),
            (2.17, -5.03, 94.16, 0.52),
            (4.27, -3.95, 92.97, 0.39),
            (6.12, -2.62, 91.97, 0.13),
            (7.17, -1.48, 92.24, 0.003),
        ],
        n=23,
        sides=8,
        wisps=(),
        sheen=0.79,
    )
    sweep(
        [
            (-1.19, -1.19, 99.19, 0.03),
            (1.02, -3.48, 99.08, 0.42),
            (3.14, -4.26, 97.37, 0.42),
            (5.34, -3.27, 94.64, 0.24),
            (6.42, -2.03, 92.95, 0.092),
            (6.78, -1.69, 93.42, 0.003),
        ],
        n=19,
        sides=6,
        wisps=(),
        value=0.87,
    )
    sweep(
        [
            (-1.16, -2.36, 99.15, 0.02),
            (-1.86, -4.04, 98.56, 0.33),
            (-2.49, -4.63, 97.37, 0.38),
            (-3.62, -4.23, 95.21, 0.27),
            (-4.71, -3.34, 94.44, 0.003),
        ],
        n=16,
        sides=6,
        wisps=(),
        sheen=0.75,
    )


def ornaments(m, *, swept=False, mount=False):
    # Each petal opens out along its own radial axis, curling back at the rim.
    center = np.array([-4.91, -4.31, 95.25] if swept else [-4.68, -3.24, 95.25])
    horizontal = np.array([0.766, -0.643, 0])
    normal = normalize(np.array([-0.643, -0.766, 0.26]))
    vertical = np.cross(normal, horizontal)
    if mount:
        # Seat the flower on a recessed clasp that reaches the roll behind it.
        m.lock(
            "Trim",
            [
                (*(center - d * normal), r)
                for d, r in [(-0.09, 0.17), (0.06, 0.65), (0.67, 0.52), (1.73, 0.21)]
            ],
            normal=vertical,
            depth=0.66,
            steps=9,
            sides=8,
        )
    u = np.linspace(-1, 1, 9)
    v = np.linspace(0.025, 1, 8)[:, None]
    for layer, (count, r, h) in enumerate(((8, 2.33, 0.78), (6, 1.78, 1.17), (5, 1.14, 1.38))):
        for k in range(count):
            a = (k / count + 0.087 * layer) * 2 * pi
            along = np.cos(a) * horizontal + np.sin(a) * vertical
            across = np.cross(normal, along)
            d = r * v * (1 - 0.19 * u * u + 0.04 * np.sin(k * 4) + 0.034 * np.cos(5 * u + k))
            w = r * (u * 0.49 + 0.09 * v) * np.sin(v * 2.21)
            lift = h * (np.sin(1.83 * v) + 0.14 * u**2 + 0.125 * u + 0.06 * np.sin(k * 3) * v)
            xyz = center + d[..., None] * along + w[..., None] * across + lift[..., None] * normal
            m.grid(
                "Camellia",
                *np.moveaxis(xyz, -1, 0),
                reverse=True,
                tint=(0.23 + 0.75 * v + 0.19 * u + v**10 * 0.21)[..., None],
            )
    for k in range(10):
        a = k * 2.4
        pos = center + 0.127 * np.sqrt(k) * (np.cos(a) * horizontal + np.sin(a) * vertical)
        m.lock(
            "Trim",
            [
                (*pos, 0.03),
                (*(pos + normal * 1.38), 0.048),
                (*(pos + normal * (1.53 + 0.06 * np.cos(a))), 0.129),
                (*(pos + normal * 1.67), 0.005),
            ],
            normal=vertical,
            depth=1,
            steps=7,
            sides=6,
        )
    for i, a in enumerate((1.4, 1.96, 2.56, 3.26, 3.87, 4.24)):
        d = np.cos(a) * horizontal + np.sin(a) * vertical
        bend = np.cross(normal, d)
        pos = center + d * (3.22 + 0.34 * (i % 2))
        m.lock(
            "Trim",
            [
                (*center, 0.03),
                (*(center + 2.18 * d - 0.22 * bend), 0.44),
                (*(pos - 0.42 * d), 0.17),
                (*(pos + 0.07 * normal), 0),
            ],
            normal=normal,
            depth=0.35,
            steps=10,
        )
    for s in (-1, 1):
        x = 4.37 * s
        for i in range(2):
            m.lock(
                "Trim",
                [
                    (x, -1.24, 90, 0.124),
                    (x, -1.33, 89.15, 0.087),
                    (x + 0.22 * i * s, -1.4, 88.7, 0.14),
                    (x + 0.23 * i * s, -1.42, 86.1 - i * 0.8, 0.091),
                    (x + 0.23 * i * s, -1.42, 85.82 - i * 0.8, 0.02),
                ],
                depth=0.9,
                steps=12,
                sides=6,
            )
        m.lock(
            "Outfit",
            [
                (0, 5.54, 87, 0.24),
                (s * 1.97, 7.34, 86.21, 0.72),
                (s * 3.74, 9.19, 84.49, 0.89),
                (s * 3.47, 9.26, 84.18, 0.34),
            ],
            depth=0.41,
        )
        m.lock(
            "Outfit",
            [
                (0, 5.54, 87, 0.68),
                (s * 1.63, 7.13, 83, 0.73),
                (s * 2.57, 8, 78, 0.68),
                (s * 3.66, 9, 75, 0.72),
            ],
            normal=(s, 0.25, 0),
            depth=0.19,
        )
    m.loft("Outfit", [(85.7, 1.6, 1.6, 0, 5.93), (87.4, 1.92, 1.7, 0, 5.8)], n=18)


def strands(tree, base, shader, *, highlight=None):
    """Thin comb lines follow each guide, including curls at the tips."""
    nodes = tree.nodes
    coord = nodes.new("ShaderNodeAttribute")
    coord.attribute_name = "Comb"
    noise = nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 1.08
    noise.inputs["Detail"].default_value = 1.75
    tree.links.new(coord.outputs["Vector"], noise.inputs["Vector"])
    flow = nodes.new("ShaderNodeAttribute")
    flow.attribute_name = "HairFlow"
    transform = nodes.new("ShaderNodeVectorTransform")
    transform.vector_type = "VECTOR"
    transform.convert_from = "OBJECT"
    transform.convert_to = "WORLD"
    tree.links.new(flow.outputs["Vector"], transform.inputs["Vector"])
    tree.links.new(transform.outputs["Vector"], shader.inputs["Tangent"])
    shader.inputs["Anisotropic"].default_value = 0.78
    shader.inputs["Anisotropic Rotation"].default_value = 0.25
    bump = nodes.new("ShaderNodeBump")
    bump.inputs["Distance"].default_value = 0.00009
    bump.inputs["Strength"].default_value = 0.32
    tree.links.new(noise.outputs["Fac"], bump.inputs["Height"])
    tree.links.new(bump.outputs["Normal"], shader.inputs["Normal"])
    contrast = nodes.new("ShaderNodeValToRGB")
    ramp = contrast.color_ramp
    ramp.elements[0].position = 0.293
    ramp.elements[0].color = (0.39, 0.27, 0.36, 1)
    ramp.elements[1].position = 0.624
    ramp.elements[1].color = (1.24, 1.19, 1.17, 1)
    ramp.elements.new(0.46).color = (0.96, 0.94, 0.98, 1)
    tree.links.new(noise.outputs["Fac"], contrast.inputs[0])
    tint = nodes.new("ShaderNodeMixRGB")
    tint.blend_type = "MULTIPLY"
    tint.inputs[0].default_value = 0.45
    tree.links.new(base, tint.inputs[1])
    tree.links.new(contrast.outputs[0], tint.inputs[2])
    if highlight is not None:
        from hamr.scripts.swept import silk_band

        return silk_band(tree, tint.outputs[0], coord.outputs["Vector"], highlight)
    return tint.outputs[0]


def materials(spec, mesh, studio, hair_base):
    highlight = None
    if "hair" in spec:
        highlight = spec["hair"].get("highlight_strength", 0.6)
    dress = spec["clothing"][0] if spec["clothing"] else {}
    palette = {
        "Rouge": "#A64D53",
        "Pearl": "#FFF0CE",
        "Camellia": "#BE1932",
        "Glint": "#FFFBF4",
        "Honey": "#FFE388",
        "Wine": "#872C39",
        "Lip": "#DA786F",
        "Rose": "#FFAA98",
        "Skin": spec["body"]["skin"]["base_hex"],
        "Hair": hair_base,
        "Iris": spec["face"]["eyes"]["iris_hex"],
        "Lashes": "#341422",
        "Ivory": "#FFF7F3",
        "Brow": "#654856" if spec["face"]["eyes"].get("makeup") == "rose" else "#714454",
        "Ink": "#32283F",
        "Scarf": dress.get("accent_hex", "#371F32"),
        "Trim": dress.get("trim_hex", "#E4B05E"),
        "Outfit": dress.get("primary_hex", "#841E39"),
    }
    if spec.get("portrait", {}).get("profile") == "general-v1":
        del palette["Camellia"]
        palette["Pupil"] = "#28152F"
        palette["Lashes"] = spec["portrait"]["makeup"]["liner_hex"]
        from hamr.scripts.portrait_layers import swatch

        for side, fit in sorted(spec["portrait"].get("eye_fit", {}).items()):
            for panel in fit.get("panels", []):
                palette[swatch(side, panel)] = panel["color"]
    for name, color in palette.items():
        mat = bpy.data.materials.new(name)
        mesh.materials.append(mat)
        rgb = color if name == "Hair" else linear_rgb(color)
        mat.diffuse_color = (*rgb, 1)
        if bpy.app.version < (5, 0, 0):
            mat.use_nodes = True
        nodes = mat.node_tree.nodes
        shader = nodes.get("Principled BSDF")
        if studio:
            paint = nodes.new("ShaderNodeVertexColor")
            paint.layer_name = "Paint"
            mix = nodes.new("ShaderNodeMixRGB")
            mix.blend_type = "MULTIPLY"
            mix.inputs[0].default_value = 1
            mix.inputs[1].default_value = mat.diffuse_color
            mat.node_tree.links.new(paint.outputs[0], mix.inputs[2])
            base = (
                strands(mat.node_tree, mix.outputs[0], shader, highlight=highlight)
                if name == "Hair"
                else mix.outputs[0]
            )
            shade = nodes.new("ShaderNodeLayerWeight")
            edge = nodes.new("ShaderNodeValToRGB")
            ramp = edge.color_ramp
            ramp.elements[0].position = 0.64 if name == "Hair" else 0.81
            ramp.elements[1].position = 0.92
            ramp.elements[0].color = (1, 1, 1, 1)
            ramp.elements[1].color = (0.24, 0.113, 0.18, 1)
            mat.node_tree.links.new(shade.outputs["Facing"], edge.inputs[0])
            ink = nodes.new("ShaderNodeMixRGB")
            ink.blend_type = "MULTIPLY"
            ink.inputs[0].default_value = 1
            mat.node_tree.links.new(edge.outputs[0], ink.inputs[2])
            mat.node_tree.links.new(base, ink.inputs[1])
            mat.node_tree.links.new(ink.outputs[0], shader.inputs["Base Color"])
            mat.node_tree.links.new(ink.outputs[0], shader.inputs["Emission Color"])
            shader.inputs["Emission Strength"].default_value = 0.325
        else:
            shader.inputs["Base Color"].default_value = mat.diffuse_color
        shader.inputs["Roughness"].default_value = 0.83
        shader.inputs["Specular IOR Level"].default_value = 0.08
        if name == "Hair":
            shader.inputs["Roughness"].default_value = 0.43
            shader.inputs["Specular IOR Level"].default_value = 0.32
        if name in ("Trim", "Camellia"):
            shader.inputs["Roughness"].default_value = 0.48
            shader.inputs["Specular IOR Level"].default_value = 0.24
        if name == "Trim":
            shader.inputs["Metallic"].default_value = 0.41
        if name in ("Glint", "Honey") or name.startswith("light."):
            if not studio:
                shader.inputs["Emission Color"].default_value = mat.diffuse_color
            shader.inputs["Emission Strength"].default_value = 1
    return list(palette)


def build_portrait(spec: dict, *, studio: bool) -> dict[str, float]:
    from dataclasses import asdict

    from hamr.core.portrait_spec import Portrait

    if "portrait" not in spec:
        spec = dict(spec, portrait=asdict(Portrait()))
    start = perf_counter()
    unit = spec["body"]["height_cm"] / 10000
    rig = _rig(unit, skeleton())
    mesh = bpy.data.meshes.new("Portrait")
    obj = bpy.data.objects.new(spec["name"], mesh)
    bpy.context.collection.objects.link(obj)
    material_start = perf_counter()
    hair_colors = np.array([linear_rgb(spec["hair"]["color"][k]) for k in ("roots", "mid", "tips")])
    # Factor out the peak of each channel so black roots can have bright tips
    # and the exported vertex colors stay in the glTF [0, 1] range.
    hair_base = hair_colors.max(axis=0)
    names = materials(spec, mesh, studio, hair_base)
    material_seconds = perf_counter() - material_start
    groom = None
    options = spec["hair"].get("groom")
    if studio and options and options["preset"] != "realtime":
        from hamr.scripts.groom import PortraitGroom

        groom = PortraitGroom(options, unit)
    m = Surface(groom)
    m.rose = spec["face"]["eyes"].get("makeup") == "rose"
    m.fans = spec["face"]["eyes"].get("lashes") == "fans"
    m.eye_size = np.clip(spec["face"]["eyes"]["size"], 0.83, 1.18)
    opts = spec.get("portrait", {})
    general = opts.get("profile") == "general-v1"
    if general:
        from hamr.scripts.portrait_features import configure as configure_features
        from hamr.scripts.portrait_features import sculpt

        configure_features(m, spec)
    costume(m)
    start_face = len(m.points)
    face(m)
    if general:
        sculpt(m, start_face, spec["face"]["jaw"])
    waves = None
    m.woven = spec["hair"].get("fringe") == "woven"
    if general:
        from hamr.scripts.portrait_hair import design, jewelry

        waves = design(spec["hair"], opts["cut"])
        m.lock_layouts = []
    elif m.woven or spec["hair"].get("fringe") == "layered":
        from hamr.scripts.flow import layered_locks, woven_locks

        waves = (woven_locks if m.woven else layered_locks)(spec["hair"]["volume"])
        m.lock_layouts = []
    elif spec["hair"].get("fringe") == "swept":
        from hamr.scripts.swept import swept_locks

        waves = swept_locks(spec["hair"]["volume"])
    hair(
        m,
        hair_colors / np.maximum(hair_base, 1e-8),
        waves=waves,
        highlight=spec["hair"].get("highlight_strength", 0.6),
    )
    if general:
        jewelry(m, opts["cut"]["accessory"])
    else:
        ornaments(m, swept=waves is not None, mount=m.woven)
    if not studio:
        m.guides.clear()
    m.place(mesh, obj, unit, names)
    if general and any(e.get("template") for e in opts.get("eye_fit", {}).values()):
        from hamr.eyes.retarget import drivers

        drivers(obj)
    if general and any(e.get("travel") for e in opts.get("eye_fit", {}).values()):
        from hamr.scripts.portrait_layers import expression_drivers

        expression_drivers(obj)
    if studio and m.lock_layouts:
        from hamr.scripts.flow import parameterize

        parameterize(mesh, m.lock_layouts)
    obj.parent = rig
    obj.modifiers.new("Pose", "ARMATURE").object = rig
    bpy.context.view_layer.objects.active = obj
    model_end = perf_counter()
    if studio:
        bpy.context.view_layer.update()
        for side, sign in (("left", 1), ("right", -1)):
            arm = rig.pose.bones[side + "UpperArm"]
            pivot = Matrix.Translation(arm.head.copy())
            arm.matrix = (
                pivot @ Matrix.Rotation(sign * 1.30, 4, "Y") @ pivot.inverted() @ arm.matrix
            )
        _studio(unit * 100)
        _frame(unit)
        scene = bpy.context.scene
        configure(scene, options["device"] if options else "auto")
        scene.cycles.use_adaptive_sampling = False
        scene.cycles.use_denoising = True
        scene.render.use_persistent_data = True
        scene.cycles.samples = 48
        scene.camera.location.z = unit * 88.32
        scene.render.resolution_x = scene.render.resolution_y = 1280
        for screen in bpy.data.screens:
            for area in screen.areas:
                if area.type == "VIEW_3D":
                    area.spaces.active.region_3d.view_perspective = "CAMERA"
        scene.camera.data.ortho_scale = unit * 25.6
        scene.view_settings.view_transform = "Standard"
        scene.view_settings.look = "None"
        for lamp in bpy.data.lights:
            lamp.energy *= 0.249
        tree = scene.world.node_tree
        sky = tree.nodes["Background"]
        sky.inputs[0].default_value = (1, 0.944, 0.878, 1)
        path = tree.nodes.new("ShaderNodeLightPath")
        light = tree.nodes.new("ShaderNodeMapRange")
        light.inputs["To Min"].default_value = 0.33
        light.inputs["To Max"].default_value = 0.98
        tree.links.new(path.outputs["Is Camera Ray"], light.inputs[0])
        tree.links.new(light.outputs[0], sky.inputs[1])
        if waves is not None:
            from hamr.scripts.swept import store_locks

            store_locks(waves, rig, unit)
            if general:
                import json

                bpy.data.curves["Swept locks"]["twists_deg"] = [w.twist for w in waves]
                bpy.data.curves["Swept locks"]["tapers"] = [w.taper for w in waves]
                bpy.data.texts.new("Hamr resolved spec.json").write(
                    json.dumps(spec, ensure_ascii=False, indent=2)
                )
        if groom:
            groom.build(obj, hair_colors, scene)
        if m.lock_layouts and spec["hair"].get("finish") in ("directional", "satin"):
            from hamr.scripts.flow_shader import finish

            finish(
                scene,
                mesh.materials["Hair"],
                spec["hair"],
                opts.get("cut", {}).get("stroke_contrast", 1),
                opts.get("cut", {}).get("ribbon_light", 0),
            )
    return {
        "model_s": model_end - start - material_seconds,
        "materials_s": material_seconds,
        "studio_s": perf_counter() - model_end,
    }
