"""Render Astrally's shared lake packet as an editable CPU Cycles shot.

The shot uses real reflected terrain. A painted sky dome and camera-distance
aerial perspective approximate dawn scattering without a volume march.
"""

from __future__ import annotations

import json
import sys
from math import cos, degrees, isfinite, radians, sin, tau
from pathlib import Path
from random import Random
from typing import Any, cast

import bpy  # type: ignore[import-not-found]
from mathutils import Vector  # type: ignore[import-not-found]

Point = tuple[float, float, float]
Face = tuple[int, ...]
Row = list[list[float]]


def _scale(color: Any, scalar: float) -> Point:
    return (scalar * color[0], scalar * color[1], scalar * color[2])


class _Graph:
    """Small conveniences for ordinary, editable Cycles material nodes."""

    def __init__(self, name: str):
        self.material = bpy.data.materials.new(name)
        if not self.material.node_tree:
            self.material.use_nodes = True
        self.material.cycles.emission_sampling = "NONE"
        self.tree = self.material.node_tree
        self.tree.nodes.clear()
        self.layers: dict[int, int] = {}
        self.geo = self.node("NewGeometry")
        self.p = self.geo.outputs["Position"]

    def set(self, socket: Any, value: Any) -> None:
        if hasattr(value, "node"):
            self.tree.links.new(value, socket)
        elif socket.type == "RGBA" and not isinstance(value, (float, int)):
            socket.default_value = (*value[:3], 1)
        else:
            socket.default_value = value

    def node(self, kind: str, *args: Any, **kwargs: Any) -> Any:
        node = self.tree.nodes.new("ShaderNode" + kind)
        inputs: dict[str | int, Any] = dict(enumerate(args))
        inputs.update(kwargs)
        for i, v in inputs.items():
            if v is not None:
                self.set(node.inputs[i], v)
        layer = max(
            (int(v.node.location.x) + 285 for v in inputs.values() if hasattr(v, "node")),
            default=-1600,
        )
        node.location = (layer, -self.layers.get(layer, 0) * 490)
        self.layers[layer] = self.layers.get(layer, 0) + 1
        return node

    def output(self, shader: Any) -> Any:
        self.node("OutputMaterial", shader)
        return self.material

    def vec(self, op: str, a: Any, b: Any = None) -> Any:
        v = self.node("VectorMath", a, b)
        v.operation = op
        return v.outputs["Value" if op in ("DISTANCE", "DOT_PRODUCT", "LENGTH") else "Vector"]

    def math(self, op: str, a: Any, b: Any = None) -> Any:
        m = self.node("Math", a, b)
        m.operation = op
        return m.outputs[0]

    def mix(self, amount: Any, a: Any, b: Any, op: str = "MIX") -> Any:
        m = self.node("MixRGB", amount, a, b)
        m.blend_type = op
        return m.outputs[0]

    def ramp(self, value: Any, *entries: tuple[float, Point]) -> Any:
        node = self.node("ValToRGB", value)
        tab = node.color_ramp.elements
        for i, (pos, color) in enumerate(entries):
            stamp = tab[i] if i < 2 else tab.new(pos)
            stamp.position = pos
            stamp.color = (*color, 1)
        return node.outputs[0]

    def noise(self, p: Any, scale: float, detail: float, distort: float = 0) -> Any:
        return self.node("TexNoise", p, Scale=scale, Detail=detail, Distortion=distort).outputs[0]

    def channel(self, v: Any, name: str) -> Any:
        return self.node("SeparateXYZ", v).outputs[name]


def _mesh(
    label: str, vertices: list[Point], faces: list[Face], mat: Any, smooth: bool = False
) -> Any:
    data = bpy.data.meshes.new(label)
    data.from_pydata(vertices, [], faces)
    data.materials.append(mat)
    if smooth:
        data.polygons.foreach_set("use_smooth", [True] * len(faces))
    obj = bpy.data.objects.new(label, data)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def _sky(u: Row) -> None:
    """The sun disc, circumsolar aureole, mottled cirrus and sky are reflected."""
    g = _Graph("Dawn • cirrus and solar aureole")
    ray = g.vec("NORMALIZE", g.p)
    z = g.channel(ray, "Z")
    high = _scale(u[9], 0.94)
    glow = g.ramp(
        z,
        (0, (1.25, 0.59, 0.25)),
        (0.065, (1.03, 0.46, 0.208)),
        (0.153, (0.74, 0.418, 0.29)),
        (0.283, high),
        (0.84, _scale(high, 0.61)),
    )
    streak = g.vec("MULTIPLY", ray, (3.5, 3.5, 25.0))
    noise = g.noise(streak, 1.44, 5.5, 0.31)
    cover = g.ramp(noise, (0.47, (0, 0, 0)), (0.60, (0.31, 0.31, 0.31)), (0.74, (0.77, 0.77, 0.77)))
    clouds = g.mix(cover, glow, (0.92, 0.584, 0.376))
    distance = g.vec("DISTANCE", ray, tuple(u[2][:3]))
    aureole = g.ramp(
        distance,
        (0, (3.2, 2.03, 0.93)),
        (0.019, (2.36, 1.16, 0.47)),
        (0.051, (0.95, 0.386, 0.085)),
        (0.143, (0.354, 0.127, 0.036)),
        (0.37, (0.071, 0.013, 0.003)),
        (0.73, (0, 0, 0)),
    )
    halo = g.mix(1.0, clouds, aureole, "ADD")
    # Thin shafts through broken high cloud. The pattern is angular, so it
    # shares the same direction in primary rays and reflected rays.
    radial = g.vec("NORMALIZE", g.vec("SUBTRACT", ray, tuple(u[2][:3])))
    wisps = g.noise(radial, 7.5, 2.7, 0.27)
    falloff = g.ramp(
        distance, (0.005, (0.15, 0.072, 0.027)), (0.067, (0.28, 0.131, 0.046)), (0.29, (0, 0, 0))
    )
    halo = g.mix(wisps, halo, falloff, "ADD")
    core = g.math("LESS_THAN", distance, 0.009)
    sky = g.mix(core, halo, _scale(u[3], 23.0), "ADD")
    mat = g.output(g.node("Emission", sky).outputs[0])
    bpy.ops.mesh.primitive_uv_sphere_add(segments=48, ring_count=32, radius=2000)
    dome = bpy.context.object
    dome.name = "Sky • reflected environment"
    dome.data.materials.append(mat)
    dome.visible_shadow = False
    dome.visible_diffuse = False


def _haze(g: _Graph, shader: Any, u: Row) -> Any:
    """Beer–Lambert distance falloff, with more fog close to the waterline."""
    depth = g.node("CameraData").outputs["View Distance"]
    z = g.channel(g.p, "Z")
    bank = g.noise(g.vec("MULTIPLY", g.p, (0.074, 0.042, 0.98)), 1.0, 2.5, 0.16)
    altitude = g.math("MAXIMUM", 0, g.math("ADD", z, g.math("MULTIPLY", bank, 1.8)))
    layer = g.math("EXPONENT", g.math("MULTIPLY", altitude, -0.34))
    density = g.math("ADD", 0.63, g.math("MULTIPLY", layer, 1.74))
    tau_d = g.math("MULTIPLY", g.math("MULTIPLY", density, depth), -u[6][3])
    clear = g.math("EXPONENT", tau_d)
    ray = g.vec("NORMALIZE", g.p)
    toward = g.vec("DISTANCE", ray, tuple(u[2][:3]))
    sunrise = g.ramp(
        toward,
        (0, (0.97, 0.455, 0.17)),
        (0.11, (0.49, 0.194, 0.066)),
        (0.4, (0.056, 0.02, 0.008)),
        (0.75, (0, 0, 0)),
    )
    range_fade = g.math("MULTIPLY", depth, 0.0101)
    hue = g.mix(range_fade, (0.003, 0.067, 0.112), _scale(u[6], 0.72))
    low = g.math("MULTIPLY", layer, 0.49)
    hue = g.mix(low, hue, (0.377, 0.478, 0.537))
    mist = g.mix(range_fade, hue, sunrise, "ADD")
    emission = g.node("Emission", mist).outputs[0]
    return g.output(g.node("MixShader", clear, emission, shader).outputs[0])


def _water(u: Row) -> Any:
    """Two advected capillary scales perturb the dielectric surface normal."""
    g = _Graph("Lake • travelling crosswind and capillary ripples")
    clock = g.node("Value")
    clock.label = "Absolute time (s)"
    seconds = clock.outputs[0]
    wind, amplitude = u[7][:2]
    dt = g.math("MULTIPLY", seconds, -(0.09 + 0.26 * wind))
    shift = g.node("CombineXYZ", g.math("MULTIPLY", dt, 0.46), dt, 0).outputs[0]
    drift = g.vec("ADD", g.p, shift)
    broad = g.noise(g.vec("MULTIPLY", drift, (0.79, 2.45, 1)), 1.4, 2.4, 0.38)
    fine_shift = g.node("CombineXYZ", g.math("MULTIPLY", dt, 0.14), g.math("MULTIPLY", dt, 0.33), 0)
    small = g.vec("SUBTRACT", g.p, fine_shift.outputs[0])
    fine = g.noise(g.vec("MULTIPLY", small, (2.35, 8.8, 1)), 1.35, 1.7, 0.25)
    swell = g.node("Bump", Strength=0.81, Distance=0.077 * amplitude, Height=broad)
    capillary = g.node(
        "Bump", Strength=0.8, Distance=0.006 * amplitude, Height=fine, Normal=swell.outputs[0]
    )
    water = g.node(
        "BsdfPrincipled",
        u[4][:3],
        Roughness=u[4][3],
        IOR=1.333,
        Normal=capillary.outputs[0],
        **{"Specular IOR Level": 0.62},
    )
    water.inputs["Emission Color"].default_value = (*u[4][:3], 1)
    water.inputs["Emission Strength"].default_value = 0.18
    mat = g.output(water.outputs[0])
    _mesh(
        "Lake • water level 0 m",
        [(-840, -48, 0), (840, -48, 0), (840, 1000, 0), (-840, 1000, 0)],
        [(0, 1, 2, 3)],
        mat,
    )
    return seconds


def _rocks(u: Row) -> None:
    """Riven blocks with stratified stone, thin seams and a wet waterline."""
    g = _Graph("Shore • wet mineral strata")
    layers = g.vec("MULTIPLY", g.p, (2.3, 2.9, 9.7))
    band = g.noise(layers, 1.7, 4.8, 0.93)
    granules = g.noise(g.p, 35, 2.5, 0.27)
    diffuse = g.ramp(
        band,
        (0.31, _scale(u[5], 0.29)),
        (0.53, _scale(u[5], 0.79)),
        (0.622, _scale(u[5], 1.38)),
        (0.66, _scale(u[5], 2.91)),
        (0.71, _scale(u[5], 0.84)),
    )
    grain = g.node("Bump", Strength=0.45, Distance=0.008, Height=granules)
    normal = g.node("Bump", Strength=0.57, Distance=0.029, Height=band, Normal=grain.outputs[0])
    z = g.channel(g.p, "Z")
    edge = g.math("ADD", z, g.math("MULTIPLY", granules, 0.027))
    wet = g.ramp(edge, (0.037, (1.0, 1.0, 1.0)), (0.135, (0.26, 0.26, 0.26)))
    glaze = g.math("MULTIPLY", wet, u[5][3])
    rock = g.node(
        "BsdfPrincipled",
        diffuse,
        Normal=normal.outputs[0],
        Roughness=0.58,
        **{"Coat Weight": glaze, "Coat Roughness": 0.14, "Coat Normal": normal.outputs[0]},
    )
    mat = g.output(rock.outputs[0])
    for i in range(int(u[8][0])):
        center, size = u[55 + 2 * i : 57 + 2 * i]
        rng = Random(size[3])
        n = 9
        pts = []
        faces: list[Face] = []
        tilt = rng.uniform(-0.28, 0.28)
        widths = [rng.uniform(0.8, 1.2) for _ in range(n)]
        for k, (radius, h) in enumerate(((0.76, -0.95), (1.0, -0.36), (0.94, 0.52), (0.63, 0.94))):
            for j in range(n):
                a = (j + rng.uniform(-0.13, 0.13)) * tau / n
                rho = radius * widths[j] * rng.uniform(0.88, 1.07)
                x, y = rho * cos(a), rho * sin(a)
                pts.append((x + 0.12 * h, y, h + tilt * x + rng.uniform(-0.12, 0.12)))
                if k:
                    p = (k - 1) * n + j
                    q = (k - 1) * n + (j + 1) % n
                    faces.extend([(p, q, p + n), (p + n, q, q + n)])
        faces.extend([tuple(reversed(range(n))), tuple(range(3 * n, 4 * n))])
        # Keep the packet's local half-extents under asymmetric weathering.
        lo = [min(p[j] for p in pts) for j in range(3)]
        hi = [max(p[j] for p in pts) for j in range(3)]
        vertices = [
            cast(
                Point, tuple((2 * (p[j] - lo[j]) / (hi[j] - lo[j]) - 1) * size[j] for j in range(3))
            )
            for p in pts
        ]
        obj = _mesh(f"Shore • {i + 1:02}", vertices, faces, mat)
        obj.location = center[:3]
        obj.rotation_euler.z = center[3]
        bevel = obj.modifiers.new("Worn edges", "BEVEL")
        bevel.width = min(size[:3]) * 0.08
        bevel.segments = 2
        bevel.limit_method = "ANGLE"
        bevel.angle_limit = 0.37


def _mountains(u: Row) -> None:
    """Preserve all authored ridge stations. Relief lies on the camera side."""
    rng = Random(int(u[7][2]))
    g = _Graph("Cirque • cloud shadows and aerial perspective")
    seam = g.noise(g.vec("MULTIPLY", g.p, (0.35, 0.19, 0.082)), 1, 4, 0.43)
    colors = g.ramp(
        seam,
        (0.28, (0.013, 0.034, 0.047)),
        (0.57, (0.049, 0.08, 0.097)),
        (0.78, (0.17, 0.171, 0.142)),
    )
    surface = g.node("BsdfDiffuse", colors, Roughness=0.73)
    terrain = _haze(g, surface.outputs[0], u)
    g = _Graph("Fir • needle and haze")
    foliage = g.node("BsdfDiffuse", (0.019, 0.062, 0.061), Roughness=0.9)
    fir = _haze(g, foliage.outputs[0], u)
    trees: list[Point] = []
    canopy: list[Face] = []

    def spruce(x: float, y: float, z: float, h: float, hero: bool) -> None:
        lean = rng.uniform(-0.04, 0.04) * h
        if hero:
            root = len(trees)
            for i in range(5):
                a = tau * i / 5
                trees.append((x + 0.015 * h * cos(a), y + 0.015 * h * sin(a), z - h * 0.03))
                canopy.append((root + i, root + (i + 1) % 5, root + 5))
            trees.append((x + lean, y, z + h))
        girth = rng.uniform(0.132, 0.201)
        if hero:
            # Layered boughs turn around each trunk, with an irregular apron
            # of short branchlets hanging below each leading edge.
            for j in range(196):
                t = (j + rng.random()) / 196
                a = j * 2.39996 + rng.uniform(-0.31, 0.31)
                dx, dy = cos(a), sin(a)
                w = h * girth * (1 - t) ** 0.77 * rng.uniform(0.61, 1.16)
                base = h * (0.084 + 0.903 * t)
                root = len(trees)
                trees.append((x + lean * t, y, z + base + 0.46 * w))
                for k in range(11):
                    along = (1 - abs(1 - k / 5)) ** 0.81
                    side = (k / 5 - 1) * 0.244 * w
                    drop = rng.uniform(-0.02, 0.12) if k % 2 else rng.uniform(0.132, 0.32)
                    span = w * (0.16 + 0.69 * along + rng.uniform(-0.12, 0.12))
                    level = base + w * (0.27 - 0.18 * along - drop + 0.07 * cos(k * 0.7))
                    trees.append(
                        (x + lean * t + dx * span - dy * side, y + dy * span + dx * side, z + level)
                    )
                    if k:
                        canopy.append((root, root + k, root + k + 1))
                for k in (2, 3, 4, 5, 6, 7, 8, 9):
                    tip = len(trees)
                    tx, ty, tz = trees[root + k]
                    length = rng.uniform(0.09, 0.32) * w
                    trees.append(
                        (tx + dx * length, ty + dy * length, tz - length * rng.uniform(-0.27, 0.78))
                    )
                    canopy.append((root + k, root + k + 1, tip))
            # Small interlocking mossy islands at the root line.
            root = len(trees)
            trees.append((x, y, z + h * 0.102))
            for j in range(23):
                a = j * tau / 23
                radius = rng.uniform(0.31, 0.47) * h
                trees.append(
                    (
                        x + radius * cos(a),
                        y + 0.48 * radius * sin(a),
                        z + rng.uniform(-0.15, -0.026),
                    )
                )
                canopy.append((root, root + 1 + j, root + 1 + (j + 1) % 23))
            return
        levels = 4
        n = 6
        spin = rng.uniform(0, tau)
        for k in range(levels):
            t = k / levels
            root = len(trees)
            crown = h * (0.064 + 0.82 * t)
            width = h * girth * (1 - 0.825 * t)
            for j in range(n):
                a = spin + tau * j / n + k * 2.21
                spread = width * rng.uniform(0.61, 1.24)
                dz = rng.uniform(-0.045, 0.031) * h
                trees.append((x + spread * cos(a) + lean * t, y + spread * sin(a), z + crown + dz))
                canopy.append((root + j, root + (j + 1) % n, root + n))
            trees.append((x + lean * t, y, z + min(h, crown + h * 0.29)))

    for tree in u[87 : 87 + int(u[8][2])]:
        spruce(tree[0], tree[1], tree[2], tree[3], True)
    heights = [a for row in u[14:55] for a in row]
    for layer, (depth, left, right, _) in enumerate(u[10:14]):
        chart = heights[41 * layer : 41 * (layer + 1)]
        pts: list[Point] = []
        faces: list[Face] = []
        n = 481
        for i in range(n):
            x = left + (right - left) * i / (n - 1)
            k = min(39, i // 12)
            part = i / 12 - k
            top = chart[k] * (1 - part) + chart[k + 1] * part
            top += sin(tau * 0.5 * part) * rng.uniform(-0.005, 0.005) * min(depth, 100 * top)
            for j in range(6):
                t = j / 5
                y = depth * (1 - (0.083 + rng.uniform(-0.028, 0.028)) * (1 - t))
                z = (1 - t) * (-0.92) + t * top
                pts.append((x, y, z))
                if i and j:
                    last = len(pts) - 1
                    faces.extend([(last - 7, last - 1, last), (last - 7, last, last - 6)])
        _mesh(f"Ridge • {layer + 1}", pts, faces, terrain)
        if depth <= 0:
            continue
        density = min(680, int((right - left) / depth * 238))
        for j in range(density):
            value = (j + rng.random()) / density
            k = int(value * (n - 1))
            top = pts[6 * k + 5][2] + (pts[6 * k + 11][2] - pts[6 * k + 5][2]) * (
                value * (n - 1) - k
            )
            if top > 0.05:
                h = depth * rng.uniform(0.003, 0.016)
                spruce(left + (right - left) * value, depth - 0.002, top - 0.21 * h, h, False)
    if canopy:
        _mesh("Tree line • silver fir", trees, canopy, fir)


def _marsh(u: Row) -> list[Any]:
    """Anchored blade quadratics, phase-shifted by position in the wind."""
    if not u[8][1]:
        return []
    g = _Graph("Reeds • backlit bronze")
    tint = g.ramp(
        g.channel(g.p, "Z"),
        (0, (0.025, 0.035, 0.012)),
        (0.5, (0.204, 0.197, 0.058)),
        (0.87, (0.49, 0.326, 0.11)),
    )
    opaque = g.node("BsdfDiffuse", tint).outputs[0]
    thin = g.node("BsdfTranslucent", tint).outputs[0]
    mat = g.output(g.node("MixShader", 0.39, opaque, thin).outputs[0])
    rng = Random(int(u[7][2]) + 81)
    points: list[Point] = []
    faces: list[Face] = []
    weights = []
    for x, y, z, h in u[79 : 79 + int(u[8][1])]:
        for _ in range(86):
            a = rng.uniform(0, tau)
            spread = cos(a) * rng.uniform(0.02, 0.43)
            height = rng.uniform(0.36, 1.0) * h
            width = h * rng.uniform(0.002, 0.011)
            phase = x * 1.95 + y * 0.84 + rng.uniform(-0.57, 0.57)
            foot_x = x + rng.uniform(-0.085, 0.085)
            foot_y = y + rng.uniform(-0.08, 0.08)
            for j in range(8):
                t = j / 7
                dx = height * t * (spread * (0.7 + t) + 0.1 * t * u[7][0])
                dy = height * t * sin(a) * 0.36
                w = width * (1 - 0.986 * t**1.6)
                root = len(points)
                for side in (-1, 1):
                    points.append(
                        (
                            foot_x + dx + side * w,
                            foot_y + dy,
                            z + height * t * (1 - 0.41 * abs(spread) * t),
                        )
                    )
                    weights.append((height * t * t * 0.14 * u[7][0], phase))
                if j:
                    faces.append((root - 2, root - 1, root + 1, root))
    clumps = _mesh("Reeds • rooted at shore", points, faces, mat, True)
    clumps.shape_key_add(name="Basis")
    keys = []
    for name, fn in (("Gust", sin), ("Lag", cos)):
        shape = clumps.shape_key_add(name=name)
        shape.slider_min = -1
        for i, (amount, phase) in enumerate(weights):
            d = amount * fn(phase)
            shape.data[i].co += Vector((d, 0.17 * d, -0.1 * d))
        keys.append(shape)
    return keys


def _bloom(scene: Any, gain: float, sigma: float) -> None:
    if not gain:
        return
    t = bpy.data.node_groups.new("Solar bloom", "CompositorNodeTree")
    scene.compositing_node_group = t
    t.interface.new_socket(name="Image", in_out="OUTPUT", socket_type="NodeSocketColor")
    layers = t.nodes.new("CompositorNodeRLayers")
    glow = t.nodes.new("CompositorNodeGlare")
    glow.location = (255, 0)
    glow.inputs["Type"].default_value = "Bloom"
    glow.inputs["Size"].default_value = min(1.0, sigma * 12 / scene.render.resolution_y)
    glow.inputs["Threshold"].default_value = 1.14
    glow.inputs["Strength"].default_value = gain
    result = t.nodes.new("NodeGroupOutput")
    result.location = (525, 0)
    t.links.new(layers.outputs["Image"], glow.inputs[0])
    t.links.new(glow.outputs["Image"], result.inputs[0])


def _setup(packet: dict[str, Any], u: Row) -> Any:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    s = bpy.context.scene
    s.render.engine = "CYCLES"
    s.cycles.device = "CPU"
    s.render.compositor_device = "CPU"
    s.cycles.samples = int(u[8][3])
    s.cycles.use_animated_seed = False
    s.cycles.use_adaptive_sampling = False
    s.cycles.seed = int(u[7][2])
    s.cycles.max_bounces = 3
    s.cycles.diffuse_bounces = 1
    s.cycles.glossy_bounces = 2
    s.cycles.use_denoising = True
    s.cycles.denoising_use_gpu = False
    s.cycles.denoising_quality = "FAST" if s.cycles.samples < 8 else "BALANCED"
    s.render.threads_mode = "FIXED"
    s.render.threads = 4
    s.render.use_persistent_data = True
    s.render.resolution_x, s.render.resolution_y = packet["width"], packet["height"]
    s.render.resolution_percentage = 100
    s.render.fps = packet["fps"]
    s.render.fps_base = 1
    s.frame_start = packet["start"] + 1
    s.frame_end = s.frame_start + packet["count"] - 1
    s.view_settings.view_transform = "Standard"
    s.view_settings.exposure = u[3][3]
    s.render.image_settings.file_format = "PNG"
    s.render.image_settings.color_mode = "RGB"
    s.render.dither_intensity = 0
    s.world = bpy.data.worlds.new("Cool skylight")
    s.world.color = _scale(u[9], 1.10)
    bpy.ops.object.light_add(type="SUN")
    sun = bpy.context.object
    sun.name = "Rising sun"
    sun.data.energy = u[2][3]
    sun.data.color = u[3][:3]
    sun.data.angle = 0.022
    sun.visible_glossy = False
    sun.rotation_euler = Vector(u[2][:3]).to_track_quat("Z", "Y").to_euler()
    sheen = sun.copy()
    sheen.data = sun.data.copy()
    s.collection.objects.link(sheen)
    sheen.name = "Solar disk • restrained specular"
    # Most specular radiance already comes from the reflected sky disc.
    sheen.data.energy *= 0.004
    sheen.visible_glossy = True
    sheen.visible_diffuse = False
    sheen.visible_transmission = False
    sheen.visible_volume_scatter = False
    bpy.ops.object.camera_add()
    s.camera = bpy.context.object
    s.camera.data.sensor_fit = "HORIZONTAL"
    s.camera.data.sensor_width = 36.0
    s.camera.data.clip_end = 3000
    _bloom(s, u[7][3], packet["sigma"])
    return s


def _read(src: Path) -> dict[str, Any]:
    if src.stat().st_size > 16 << 20:
        raise ValueError("Oversized shot packet")
    job: dict[str, Any] = json.loads(src.read_text(encoding="utf8"))
    for name, lo, hi in (
        ("width", 64, 3840),
        ("height", 64, 3840),
        ("fps", 1, 60),
        ("start", 0, 86399),
        ("count", 1, 600),
    ):
        if type(job[name]) is not int or not lo <= job[name] <= hi:
            raise ValueError(f"Invalid {name}")
    rows = job["uniforms"]
    if (
        job["start"] + job["count"] > 86400
        or len(rows) != job["count"]
        or not 0.5 <= job["sigma"] <= 24
        or job["width"] * job["height"] > 2073600
    ):
        raise ValueError("Invalid shot bounds")
    for values in rows:
        if len(values) != 512 or not all(type(v) in (int, float) and isfinite(v) for v in values):
            raise ValueError("Expected 512 finite numbers")
        if values[8:] != rows[0][8:]:
            raise ValueError("Lake geometry and light are static within a shot")
        for v, limit in zip(values[32:36], (12, 8, 40, 64), strict=True):
            if not 0 <= v <= limit or int(v) != v:
                raise ValueError("Invalid asset or sample count")
        if values[35] < 1 or values[5] <= values[1] or not 15 < values[3] < 110:
            raise ValueError("Invalid camera or sampling")
    return job


def main() -> None:
    src, out = map(Path, sys.argv[sys.argv.index("--") + 1 :])
    job = _read(src)
    out.mkdir(parents=True, exist_ok=False)
    rows = job["uniforms"]
    u = [rows[0][i : i + 4] for i in range(0, 512, 4)]
    s = _setup(job, u)
    _sky(u)
    _mountains(u)
    _rocks(u)
    seconds = _water(u)
    keys = _marsh(u)
    cam = s.camera
    for index, row in enumerate(rows, job["start"]):
        f = index + 1
        cam.location = row[:3]
        cam.rotation_euler = (Vector(row[4:7]) - cam.location).to_track_quat("-Z", "Y").to_euler()
        cam.data.angle_x = radians(row[3])
        cam.keyframe_insert(data_path="location", frame=f)
        cam.keyframe_insert(data_path="rotation_euler", frame=f)
        cam.data.keyframe_insert(data_path="lens", frame=f)
        seconds.default_value = row[7]
        seconds.keyframe_insert(data_path="default_value", frame=f)
        for key, val in zip(keys, (cos(2.47 * row[7]), sin(2.47 * row[7])), strict=False):
            key.value = val
            key.keyframe_insert(data_path="value", frame=f)
    s.frame_set(s.frame_start)
    s.render.filepath = "//preview-"
    bpy.ops.wm.save_as_mainfile(filepath=str((out / "scene.blend").resolve()), compress=True)
    frames = []
    for index, row in enumerate(rows, job["start"]):
        s.frame_set(index + 1)
        forward = cam.matrix_world.to_quaternion() @ Vector((0, 0, -1))
        frames.append(
            dict(
                frame=index,
                eye=list(cam.matrix_world.translation),
                forward=list(forward.normalized()),
                hfov=degrees(cam.data.angle_x),
                time=row[7],
            )
        )
        s.render.filepath = str((out / f"frame-{index:06d}.png").resolve())
        bpy.ops.render.render(write_still=True)
    with (out / "proof.json").open("x", encoding="utf8") as stream:
        json.dump(dict(device="Cycles CPU", frames=frames), stream, allow_nan=False, indent=2)


if __name__ == "__main__":
    main()
