"""Original enamel, vermeil and freshwater pearl casket for the Hamr studio.

Coordinates are in the studio's normalized units. The rear hinge's negative X
rotation raises the front. All geometry is local and editable, including the
inlaid decoration. Nothing here changes the camera, lighting or animation.
"""

from __future__ import annotations

from math import cos, isfinite, pi, sin, tan, tau
from typing import Any

import bpy  # type: ignore[import-not-found]
from mathutils import Vector  # type: ignore[import-not-found]

Point = tuple[float, float, float]
Face = tuple[int, ...]
Section = list[tuple[float, float, str]]


def _palette(atelier: bool) -> dict[str, Any]:
    """Linear reflectances. Lacquer and nacre are layered specular approximations."""
    paints = {}
    for name, tint, metal, rough, coat in (
        ("Lacquer", (0.003, 0.083, 0.092), 0.27, 0.26, 0.48),
        ("Lagoon", (0.005, 0.24, 0.244), 0.32, 0.24, 0.42),
        ("Abyss", (0.0035, 0.022, 0.042), 0.24, 0.31, 0.24),
        ("Gold", (0.91, 0.521, 0.164), 0.91, 0.235, 0.14),
        ("Wire", (1, 0.692, 0.28), 0.81, 0.26, 0.13),
        ("Bronze", (0.317, 0.118, 0.022), 0.88, 0.32, 0),
        ("Pearl", (0.92, 0.831, 0.672), 0.13, 0.227, 0.55),
        ("Shell", (0.58, 0.8, 0.76), 0.25, 0.3, 0.30),
        ("Turquoise", (0.008, 0.462, 0.439), 0.21, 0.18, 0.55),
        ("Velvet", (0.004, 0.086, 0.106), 0, 0.69, 0),
        ("Silk", (0.006, 0.042, 0.071), 0, 0.57, 0),
    ):
        mat = bpy.data.materials.new("Casket / " + name)
        paints[name] = mat
        mat.diffuse_color = (*tint, 1)
        if not mat.node_tree:
            mat.use_nodes = True
        tree = mat.node_tree
        ins = tree.nodes.get("Principled BSDF").inputs
        ins["Base Color"].default_value = (*tint, 1)
        ins["Metallic"].default_value = metal
        ins["Roughness"].default_value = rough
        ins["Coat Weight"].default_value = coat
        ins["Coat Roughness"].default_value = 0.14
        silk = name in ("Velvet", "Silk")
        nacre = name in ("Shell", "Pearl", "Turquoise")
        if silk:
            ins["Sheen Weight"].default_value = 0.43
            ins["Sheen Tint"].default_value = (0.15, 0.35, 0.475, 1)
            ins["Sheen Roughness"].default_value = 0.39
        if atelier and (silk or nacre or name in ("Lacquer", "Lagoon")):
            grain = tree.nodes.new("ShaderNodeTexNoise")
            grain.location = (-650, 240)
            grain.inputs["Scale"].default_value = 330 if silk else (29 if nacre else 56)
            grain.inputs["Detail"].default_value = 3.0
            grain.inputs["Distortion"].default_value = 1.55 if nacre else 0.17
            coords = tree.nodes.new("ShaderNodeTexCoord")
            coords.location = (-850, 240)
            tree.links.new(coords.outputs["Object"], grain.inputs["Vector"])
            mix = tree.nodes.new("ShaderNodeValToRGB")
            mix.location = (-420, 240)
            a, b = mix.color_ramp.elements
            a.position, b.position = 0.23, 0.78
            a.color = (*(v * (0.68 if silk else 0.8) for v in tint), 1)
            b.color = (*(v * (1.35 if silk else 1.12) for v in tint), 1)
            if name == "Pearl":
                a.color, b.color = (0.68, 0.748, 0.787, 1), (1.0, 0.824, 0.674, 1)
            if name == "Shell":
                a.color, b.color = (0.37, 0.627, 0.72, 1), (0.96, 0.879, 0.72, 1)
            tree.links.new(grain.outputs["Fac"], mix.inputs[0])
            tree.links.new(mix.outputs[0], ins["Base Color"])
            if silk:
                bump = tree.nodes.new("ShaderNodeBump")
                bump.location = (-370, -90)
                bump.inputs["Strength"].default_value = 0.29
                bump.inputs["Distance"].default_value = 0.0013
                tree.links.new(grain.outputs["Fac"], bump.inputs["Height"])
                tree.links.new(bump.outputs[0], ins["Normal"])
        if nacre:
            ins["Thin Film Thickness"].default_value = 330
            ins["Thin Film IOR"].default_value = 1.34
    return paints


def _polar(r: float, a: float, z: float) -> Point:
    return (r * cos(a), r * sin(a), z)


class _Mesh:
    """Build a small number of editable meshes with many repeated ornaments."""

    def __init__(self, paints: dict[str, Any]) -> None:
        self.paints = paints
        self.points: list[Point] = []
        self.faces: list[Face] = []
        self.names: dict[str, int] = {}
        self.colors: list[int] = []

    def _face(self, face: Face, paint: str) -> None:
        self.faces.append(face)
        self.colors.append(self.names.setdefault(paint, len(self.names)))

    def _strip(self, start: int, end: int, n: int, paint: str) -> None:
        for i in range(n):
            j = (i + 1) % n
            self._face((start + i, start + j, end + j, end + i), paint)

    def lathe(
        self,
        section: Section,
        n: int = 144,
        *,
        radius: float = 1,
        center: Point = (0, 0, 0),
        axis: str = "Z",
    ) -> None:
        """Ordered section. Each paint applies from that station to the next."""
        start = len(self.points)
        x, y, z = center
        ring = [(cos(tau * i / n), sin(tau * i / n)) for i in range(n)]
        for k, (r, h, _paint) in enumerate(section):
            r *= radius
            for c, s in ring:
                if axis == "Y":  # front, local Z maps to world -Y
                    self.points.append((x + r * c, y - h, z + r * s))
                elif axis == "X":
                    self.points.append((x + h, y + r * c, z + r * s))
                else:
                    self.points.append((x + r * c, y + r * s, z + h))
            if k:
                self._strip(start + (k - 1) * n, start + k * n, n, section[k - 1][2])
        self._face(tuple(range(start + n - 1, start - 1, -1)), section[0][2])
        self._face(tuple(range(len(self.points) - n, len(self.points))), section[-1][2])

    def stone(self, center: Point, radii: Point, paint: str, n: int = 16) -> None:
        """Ellipsoidal cabochon or milgrain bead, with capped poles."""
        x, y, z = center
        rx, ry, rz = radii
        count = max(5, n // 2)
        start = len(self.points)
        for k in range(1, count):
            v = pi * k / count
            for i in range(n):
                a = tau * i / n
                self.points.append(
                    (x + rx * sin(v) * cos(a), y + ry * sin(v) * sin(a), z - rz * cos(v))
                )
            if k > 1:
                self._strip(start + (k - 2) * n, start + (k - 1) * n, n, paint)
        poles = len(self.points)
        self.points.extend([(x, y, z - rz), (x, y, z + rz)])
        for i in range(n):
            j = (i + 1) % n
            self._face((start + j, start + i, poles), paint)
            self._face((poles - n + i, poles - n + j, poles + 1), paint)

    def bead(self, center: Point, r: float, paint: str = "Wire", n: int = 8) -> None:
        self.stone(center, (r, r, r), paint, n)

    def wire(
        self,
        path: list[Point],
        r: float,
        paint: str = "Wire",
        *,
        closed: bool = False,
        plane: str = "Z",
        n: int = 6,
    ) -> None:
        """Sweep wire on a flat inlay or on the cylinder's outer wall."""
        vectors = [Vector(p) for p in path]
        start = len(self.points)
        circle = [(r * cos(tau * j / n), r * sin(tau * j / n)) for j in range(n)]
        for i, p in enumerate(vectors):
            prev = vectors[i - 1] if i or closed else p
            nxt = vectors[(i + 1) % len(path)] if closed or i + 1 < len(path) else p
            tangent = (nxt - prev).normalized()
            normal = Vector((0, -1, 0) if plane == "Y" else (0, 0, 1))
            if plane == "R":
                normal = Vector((p.x, p.y, 0)).normalized()
            u = tangent.cross(normal).normalized()
            v = tangent.cross(u)
            for c, s in circle:
                q = p + c * u + s * v
                self.points.append((q.x, q.y, q.z))
            if i:
                self._strip(start + (i - 1) * n, start + i * n, n, paint)
        if closed:
            self._strip(len(self.points) - n, start, n, paint)
        else:
            self._face(tuple(range(start + n - 1, start - 1, -1)), paint)
            self._face(tuple(range(len(self.points) - n, len(self.points))), paint)

    def ring(self, radius: float, z: float, r: float, paint: str = "Wire") -> None:
        self.wire(
            [_polar(radius, tau * i / 144, z) for i in range(144)], r, paint, closed=True, n=8
        )

    def milgrain(self, radius: float, z: float, r: float, count: int) -> None:
        for i in range(count):
            self.bead(_polar(radius, tau * i / count, z), r)

    def link(self, name: str, part: str, parent: Any = None, origin: Point = (0, 0, 0)) -> Any:
        if part == "lid":
            # A shallow relief cut across the back tangent lets the lid
            # rotate six degrees past vertical without biting into the rim.
            slope = tan(pi / 30)
            self.points = [
                (x, min(y, 1 - (z - 0.8) * slope - 0.0003), z) for x, y, z in self.points
            ]
        data = bpy.data.meshes.new(name)
        data.from_pydata(self.points, [], self.faces)
        for key in self.names:
            data.materials.append(self.paints[key])
        data.polygons.foreach_set("material_index", self.colors)
        data.polygons.foreach_set("use_smooth", [len(f) <= 4 for f in self.faces])
        data.update()
        obj = bpy.data.objects.new(name, data)
        bpy.context.scene.collection.objects.link(obj)
        obj["part"] = part
        obj.location = Vector(origin)
        if parent is not None:
            obj.parent = parent
            obj.location -= parent.location
        return obj


def _body(paints: dict[str, Any], r: float) -> None:
    shell = _Mesh(paints)
    shell.lathe(
        [
            (0.944, 0, "Bronze"),
            (0.973, 0.004, "Gold"),
            (0.992, 0.013, "Gold"),
            (1, 0.026, "Gold"),
            (1, 0.041, "Bronze"),
            (0.997, 0.05, "Abyss"),
            (0.997, 0.073, "Gold"),
            (0.998, 0.082, "Bronze"),
            (0.998, 0.091, "Lacquer"),
            (0.992, 0.103, "Lacquer"),
            (0.992, 0.133, "Gold"),
            (0.999, 0.14, "Gold"),
            (0.999, 0.152, "Bronze"),
            (0.996, 0.163, "Lacquer"),
            (0.996, 0.61, "Gold"),
            (0.998, 0.622, "Gold"),
            (0.998, 0.635, "Bronze"),
            (0.998, 0.644, "Abyss"),
            (0.998, 0.706, "Gold"),
            (0.998, 0.718, "Lacquer"),
            (0.998, 0.735, "Bronze"),
            (0.991, 0.742, "Gold"),
            (1, 0.753, "Gold"),
            (1, 0.777, "Gold"),
            (0.992, 0.792, "Gold"),
            (0.981, 0.8, "Gold"),
            (0.892, 0.8, "Bronze"),
            (0.885, 0.797, "Gold"),
            (0.87, 0.797, "Gold"),
            (0.86, 0.785, "Gold"),
            (0.86, 0.268, "Abyss"),
            (0.848, 0.254, "Abyss"),
        ],
        radius=r,
    )
    shell.link("Casket.Body", "body")
    rail = _Mesh(paints)
    for a, z, w in (
        (0.998, 0.065, 0.008),
        (0.992, 0.107, 0.0045),
        (0.997, 0.192, 0.004),
        (0.997, 0.58, 0.004),
        (0.998, 0.655, 0.004),
        (0.998, 0.698, 0.004),
        (0.99, 0.746, 0.004),
        (0.963, 0.799, 0.005),
        (0.905, 0.799, 0.004),
    ):
        rail.ring(a * r, z, w)
    rail.milgrain(0.993 * r, 0.121, 0.009, 288)
    rail.milgrain(0.998 * r, 0.676, 0.0115, 240)
    rail.link("Foot and milgrain", "body")


def _lid(paints: dict[str, Any], r: float, pivot: Any) -> None:
    cap = _Mesh(paints)
    cap.lathe(
        [
            (0.827, 0.838, "Abyss"),
            (0.853, 0.834, "Gold"),
            (0.871, 0.819, "Gold"),
            (0.88, 0.802, "Gold"),
            (0.903, 0.800, "Gold"),
            (0.979, 0.800, "Gold"),
            (0.994, 0.807, "Gold"),
            (1, 0.818, "Gold"),
            (1, 0.833, "Bronze"),
            (0.988, 0.844, "Abyss"),
            (0.988, 0.874, "Gold"),
            (0.997, 0.88, "Lacquer"),
            (0.997, 0.954, "Gold"),
            (0.997, 0.962, "Gold"),
            (0.992, 0.974, "Abyss"),
            (0.992, 0.992, "Gold"),
            (1, 1.002, "Gold"),
            (0.999, 1.015, "Gold"),
            (0.989, 1.029, "Gold"),
            (0.972, 1.036, "Gold"),
            (0.946, 1.04, "Abyss"),
            (0.906, 1.04, "Gold"),
            (0.892, 1.036, "Gold"),
            (0.889, 1.03, "Lacquer"),
            (0.812, 1.03, "Lacquer"),
            (0.801, 1.036, "Abyss"),
            (0.784, 1.036, "Lacquer"),
        ],
        radius=r,
    )
    cap.link("Casket.Lid", "lid", pivot)
    trim = _Mesh(paints)
    for a, z, w in (
        (0.997, 0.893, 0.003),
        (0.997, 0.943, 0.003),
        (0.993, 0.981, 0.005),
        (0.948, 1.04, 0.006),
        (0.907, 1.039, 0.005),
        (0.793, 1.036, 0.005),
        (0.872, 0.813, 0.005),
        (0.85, 0.828, 0.006),
    ):
        trim.ring(a * r, z, w)
    trim.milgrain(0.989 * r, 0.857, 0.009, 304)
    trim.milgrain(0.926 * r, 1.038, 0.0105, 252)
    trim.milgrain(0.829 * r, 0.835, 0.011, 216)
    trim.link("Crown milgrain", "lid", pivot)


def _clasp(paints: dict[str, Any], radius: float, body: float) -> None:
    origin = (0.0, -body - 0.015, 0.635)
    boss = _Mesh(paints)
    boss.lathe(
        [
            (0.87, -0.04, "Bronze"),
            (0.977, -0.032, "Gold"),
            (1, -0.02, "Gold"),
            (1, 0.018, "Gold"),
            (0.991, 0.023, "Gold"),
            (0.936, 0.025, "Gold"),
            (0.866, 0.025, "Bronze"),
            (0.842, 0.018, "Abyss"),
        ],
        n=96,
        radius=radius,
        axis="Y",
    )
    boss.link("Casket.Boss", "clasp", origin=origin)
    face = _Mesh(paints)
    face.lathe(
        [
            (0.42, 0.016, "Gold"),
            (0.425, 0.029, "Gold"),
            (0.395, 0.037, "Gold"),
            (0.36, 0.039, "Bronze"),
        ],
        n=64,
        radius=radius,
        axis="Y",
    )
    face.stone((0, -0.037, 0), (0.348 * radius, 0.19 * radius, 0.348 * radius), "Turquoise", 28)
    for i in range(40):
        a = tau * i / 40
        face.bead((0.903 * radius * cos(a), -0.025, 0.903 * radius * sin(a)), 0.046 * radius)
        if i % 2 == 0:
            path = [(u * radius * cos(a), -0.019, u * radius * sin(a)) for u in (0.37, 0.748)]
            face.wire(path, 0.023 * radius, "Gold", plane="Y")
        if i % 5 == 0:
            face.bead(
                (0.672 * radius * cos(a), -0.024, 0.672 * radius * sin(a)),
                0.091 * radius,
                "Pearl",
                12,
            )
    face.link("Cabochon and rays", "clasp", origin=origin)


def _hinge(paints: dict[str, Any], pivot: Any) -> None:
    for i in range(3):
        barrel = _Mesh(paints)
        barrel.lathe(
            [
                (0.047, -0.08, "Gold"),
                (0.052, -0.074, "Bronze"),
                (0.052, -0.066, "Gold"),
                (0.05, -0.059, "Gold"),
                (0.05, 0.059, "Bronze"),
                (0.052, 0.066, "Gold"),
                (0.052, 0.074, "Gold"),
                (0.047, 0.08, "Gold"),
            ],
            n=44,
            center=((i - 1) * 0.162, 1, 0.8),
            axis="X",
        )
        # Polished attachment leaves lap the shell, so the moving knuckle
        # has a continuous join to the lid even in a grazing rear view.
        moving = i == 1
        x = (i - 1) * 0.162
        h = 0.865 if moving else 0.729
        y = 0.987 if moving else 0.973
        barrel.stone((x, y, h), (0.075, 0.031, 0.095), "Gold", 24)
        barrel.stone((x, y + 0.028, h), (0.018, 0.006, 0.018), "Bronze", 16)
        barrel.stone((x, y + 0.029, h), (0.013, 0.008, 0.013), "Wire", 16)
        barrel.link(f"Barrel {i + 1}", "hinge", pivot if i == 1 else None)


def _velvet(paints: dict[str, Any], r: float) -> None:
    pad = _Mesh(paints)
    pad.lathe(
        [
            (0.785, 0.3, "Velvet"),
            (0.806, 0.527, "Velvet"),
            (0.77, 0.579, "Silk"),
            (0.693, 0.592, "Silk"),
            (0.605, 0.604, "Silk"),
            (0.421, 0.607, "Silk"),
            (0.16, 0.611, "Silk"),
        ],
        radius=r,
    )
    # Radial folds relax towards the seam. Continuous smooth rings avoid a
    # stack of separate capsules intruding into the display well.
    n = 48 * 10
    rings = [
        (0.868, 0.569, 0),
        (0.868, 0.747, 0.003),
        (0.854, 0.776, 0.005),
        (0.83, 0.782, 0.012),
        (0.793, 0.774, 0.016),
        (0.755, 0.752, 0.019),
        (0.727, 0.704, 0.023),
        (0.717, 0.66, 0.02),
        (0.708, 0.623, 0.015),
        (0.697, 0.598, 0.005),
        (0.690, 0.58, 0),
    ]
    start = len(pad.points)
    for k, (rho, z, amp) in enumerate(rings):
        for i in range(n):
            a = tau * i / n
            fold = (0.5 + 0.5 * cos(48 * a + 0.10 * k)) ** 2
            pad.points.append(_polar((rho + amp * fold) * r, a, z - 0.64 * amp * fold))
        if k:
            pad._strip(start + (k - 1) * n, start + k * n, n, "Velvet")
    pad.ring(0.699 * r, 0.603, 0.009, "Velvet")
    pad.ring(0.674 * r, 0.596, 0.003, "Wire")
    pad.link("Pleated silk and velvet", "body")


def _necklace(paints: dict[str, Any], r: float) -> None:
    strand = _Mesh(paints)
    n = 24
    rho = 0.505 * r
    step = tau / n
    size = rho * sin(step / 2) - 0.007
    strand.ring(rho, 0.604 + size, 0.009, "Gold")
    for i in range(n):
        angle = step * i - pi / 2
        strand.bead(_polar(rho, angle + step / 2, 0.604 + size), 0.012, "Gold", 12)
        if i:
            strand.bead(_polar(rho, angle, 0.604 + size), size, "Pearl", 28)
        else:
            strand.bead(_polar(rho, angle, 0.605 + size), size * 0.82, "Gold", 24)
    # A small drop held in a scalloped setting at the front of the strand.
    center = (0, -0.341 * r, 0.602)
    strand.lathe(
        [
            (0.115, 0, "Gold"),
            (0.127, 0.025, "Gold"),
            (0.127, 0.045, "Bronze"),
            (0.112, 0.053, "Gold"),
            (0.09, 0.057, "Gold"),
            (0.086, 0.064, "Bronze"),
        ],
        n=72,
        radius=r,
        center=center,
    )
    for i in range(24):
        x, y, z = _polar(0.109 * r, tau * i / 24, 0.664)
        strand.bead((x, y + center[1], z), 0.012, "Wire", 10)
    strand.stone((0, center[1], 0.657), (0.085 * r, 0.085 * r, 0.05), "Turquoise", 32)
    strand.link("Saltwater pearls and drop", "jewel")


def _leaf(
    mesh: _Mesh,
    angle: float,
    start: float,
    tip: float,
    width: float,
    z: float,
    outward: int,
    paint: str,
    rim: float,
    relief: float,
) -> None:
    """Set a cambered marquise in its own swept gold channel."""
    c, s = cos(angle), sin(angle)

    def point(u: float, v: float, h: float = 0) -> Point:
        rho = start + (tip - start) * u
        return (c * rho - s * v, s * rho + c * v, z + outward * h)

    contour = []
    for i in range(24):
        t = 1 - abs(i / 12 - 1)
        v = width * (0.67 + 0.64 * t) * sin(pi * t) ** 0.91
        contour.append(point(t, -v if i < 12 else v))
    if outward < 0:
        contour.reverse()
    index = len(mesh.points)
    mesh.points.extend(contour)
    apex = len(mesh.points)
    mesh.points.append(point(0.56, 0, relief))
    for i in range(len(contour)):
        mesh._face((index + i, index + (i + 1) % len(contour), apex), paint)
    mesh.wire(contour, rim, "Wire", closed=True)


def _rosette(paints: dict[str, Any], r: float, pivot: Any, inside: bool) -> None:
    """Echo the clasp's jewel and rays at two scales on either face of the lid."""
    mesh = _Mesh(paints)
    sign = -1 if inside else 1
    z = 0.836 if inside else 1.038
    scale = 0.89 if inside else 1
    unit = scale * r
    for i in range(8):
        a = i * tau / 8
        b = a + pi / 8
        _leaf(mesh, a, 0.098 * unit, 0.685 * unit, 0.107 * unit, z, sign, "Lagoon", 0.007, 0.009)
        _leaf(
            mesh,
            a,
            0.121 * unit,
            0.515 * unit,
            0.064 * unit,
            z + 0.011 * sign,
            sign,
            "Turquoise" if inside else "Shell",
            0.005,
            0.008,
        )
        _leaf(
            mesh,
            b,
            0.313 * unit,
            0.533 * unit,
            0.038 * unit,
            z,
            sign,
            "Lacquer" if inside else "Turquoise",
            0.005,
            0.008,
        )
        _leaf(mesh, b, 0.544 * unit, 0.739 * unit, 0.041 * unit, z, sign, "Shell", 0.0045, 0.005)
        mesh.bead(_polar(0.718 * unit, a, z + 0.002 * sign), 0.021 * unit, "Pearl", 16)
        mesh.bead(_polar(0.446 * unit, b, z + 0.009 * sign), 0.018 * unit, "Wire", 12)
        mesh.wire(
            [
                _polar(u * unit, b, z + v * sign)
                for u, v in ((0.159, 0), (0.314, 0.004), (0.429, 0.009))
            ],
            0.004,
            "Gold",
        )
        for direction in (-1, 1):
            vine = []
            for j in range(22):
                u = j / 21
                rho = 0.505 + 0.234 * u
                sweep = (0.246 - 0.039 * sin(pi * u) + 0.021 * u) * direction
                vine.append(_polar(rho * unit, a + sweep, z))
            mesh.wire(vine, 0.0045, "Gold")
            mesh.bead(vine[-1], 0.011 * unit)
    # The stepped eight-foil border sits apart from the relief of the leaves.
    for base, amplitude, wire in ((0.756, 0.035, 0.0045), (0.83, 0.055, 0.005)):
        if not inside and base > 0.8:
            continue
        path = []
        for j in range(256):
            a = j * tau / 256
            rho = base + amplitude * (0.5 + 0.5 * cos(16 * a))
            path.append(_polar(rho * unit, a, z))
        mesh.wire(path, wire, closed=True)
    if inside:
        mesh.ring(0.792 * r, 0.836, 0.007)
        mesh.ring(0.765 * r, 0.836, 0.004)
    else:
        for i in range(48):
            a = i * tau / 48
            mesh.wire([_polar(0.813 * r, a, 1.032), _polar(0.867 * r, a, 1.032)], 0.004, "Gold")
            if i % 3 == 0:
                mesh.bead(_polar(0.847 * r, a, 1.035), 0.014, "Pearl", 12)
    mesh.ring(0.125 * unit, z + 0.011 * sign, 0.009, "Gold")
    mesh.ring(0.106 * unit, z + 0.014 * sign, 0.004, "Wire")
    for i in range(24):
        mesh.bead(_polar(0.114 * unit, i * tau / 24, z + 0.014 * sign), 0.009 * unit)
    mesh.stone(
        (0, 0, z + 0.003 * sign),
        (0.105 * unit, 0.105 * unit, 0.026 if inside else 0.06),
        "Pearl" if inside else "Turquoise",
        36,
    )
    mesh.link("Inner eightfoil" if inside else "Nacre marquetry", "lid", pivot)


def _frieze(paints: dict[str, Any], r: float) -> None:
    """Repeat a fan of kingfisher feathers across the curved lacquer wall."""
    mesh = _Mesh(paints)
    count = 16
    for i in range(count):
        a = (i + 0.5) * tau / count

        def wall(u: float, z: float, height: float = 0.002, angle: float = a) -> Point:
            return _polar(0.996 * r + height, angle + u, z)

        at_clasp = (i + 1) % count == 3 * count // 4
        for side in (-1, 1):
            near_boss = (at_clasp and side == 1) or (i == 3 * count // 4 and side == -1)
            rise = 0.281 if near_boss else 0.366
            # A continuous scallop frames the tapered central feather.
            for offset, gauge in ((0.021, 0.005), (0.047, 0.004)):
                edge = []
                for j in range(19):
                    t = j / 18
                    u = pi / count - (pi / count - offset) * cos(pi * t / 2) + 0.036 * sin(pi * t)
                    z = 0.222 + (rise - offset) * sin(pi * t / 2)
                    edge.append(wall(u * side, z))
                mesh.wire(edge, gauge, "Wire" if gauge == 0.005 else "Gold", plane="R")
                mesh.bead(edge[0], 0.007)
        # A translucent-coloured inlay surrounded by raised wire.
        path = []
        root = len(mesh.points)
        for j in range(20):
            t = 1 - abs(j / 10 - 1)
            width = 0.053 * sin(pi * t) * (0.62 + 0.7 * t)
            path.append(wall(-width if j < 10 else width, 0.255 + 0.292 * t))
        mesh.points.extend(path)
        mesh.points.append(wall(0, 0.427, 0.008))
        for j in range(20):
            mesh._face((root + (j + 1) % 20, root + j, root + 20), "Lagoon")
        mesh.wire(path, 0.005, "Wire", closed=True, plane="R")
        mesh.wire([wall(0, 0.27), wall(0, 0.421, 0.009)], 0.004, "Gold", plane="R")
        mesh.bead(wall(0, 0.442, 0.007), 0.024, "Turquoise", 14)
        # Leave the centreline low beneath the front bezel.
        angle = pi / count
        y = 0.424 if at_clasp else 0.503
        drops = []
        for k in range(24):
            t = 1 - abs(k / 12 - 1)
            u = 0.047 * sin(pi * t) * (0.59 + 0.71 * t)
            drops.append(wall(angle + (-u if k < 12 else u), 0.224 + (y - 0.224) * t))
        mesh.wire(drops, 0.005, "Gold", closed=True, plane="R")
        mesh.bead(wall(angle, y - 0.091), 0.019, "Pearl", 14)
        mesh.wire([wall(angle, 0.224), wall(angle, y - 0.107)], 0.004, "Wire", plane="R")
    mesh.link("Kingfisher arcade", "body")


def build(params: dict[str, Any]) -> Any:
    """Build only the editable model. Return its unanimated rear hinge."""
    finish = params["finish"]
    if finish not in ("draft", "atelier"):
        raise ValueError("Use draft or atelier")
    r, lid, boss = (float(params[name]) for name in ("body_radius", "lid_radius", "clasp_radius"))
    if not all(isfinite(x) and x > 0 for x in (r, lid, boss)):
        raise ValueError("Dimensions must be positive finite numbers")
    paints = _palette(finish == "atelier")
    pivot = bpy.data.objects.new("Casket.Pivot", None)
    pivot.location = (0, 1, 0.80)
    pivot.empty_display_size = 0.12
    pivot["part"] = "hinge"
    bpy.context.scene.collection.objects.link(pivot)
    _body(paints, r)
    _lid(paints, lid, pivot)
    _clasp(paints, boss, r)
    _hinge(paints, pivot)
    _velvet(paints, r)
    _necklace(paints, r)
    _frieze(paints, r)
    _rosette(paints, lid, pivot, False)
    _rosette(paints, lid, pivot, True)
    return pivot
