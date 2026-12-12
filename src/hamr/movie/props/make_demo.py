"""Build the two finished, unanimated props used by the local sound cue demo."""

from __future__ import annotations

import os
import sys
from math import cos, pi, sin, tau
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory
from typing import Any

import bpy  # type: ignore[import-not-found]
from mathutils import Vector  # type: ignore[import-not-found]

Color = tuple[float, float, float]
Point = tuple[float, float, float]


def _paint(name: str, color: Color, metal: float = 0, glow: float = 0, *, rim: bool = False) -> Any:
    mat = bpy.data.materials.new(name)
    if not mat.node_tree:
        mat.use_nodes = True
    shader = mat.node_tree.nodes.get("Principled BSDF")
    shader.inputs["Base Color"].default_value = (*color, 1)
    shader.inputs["Metallic"].default_value = metal
    shader.inputs["Roughness"].default_value = 0.32
    shader.inputs["Emission Color"].default_value = (*color, 1)
    shader.inputs["Emission Strength"].default_value = glow
    # A stable, view-dependent edge highlight avoids sampling a second light.
    if rim:
        tree = mat.node_tree
        edge = tree.nodes.new("ShaderNodeLayerWeight")
        ramp = tree.nodes.new("ShaderNodeValToRGB")
        low, high = ramp.color_ramp.elements
        low.position, low.color = 0.45, (*color, 1)
        high.color = (0.82, 0.9, 1.0, 1)
        tree.links.new(edge.outputs["Facing"], ramp.inputs[0])
        tree.links.new(ramp.outputs[0], shader.inputs["Emission Color"])
    else:
        shader.inputs["Specular IOR Level"].default_value = 0
    mat.cycles.emission_sampling = "NONE"
    mat.diffuse_color = (*color, 1)
    return mat


def _mesh(
    name: str, group: Any, points: list[Point], faces: list[tuple[int, ...]], *paints: Any
) -> Any:
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(points, [], faces)
    for paint in paints:
        mesh.materials.append(paint)
    obj = bpy.data.objects.new(name, mesh)
    group.objects.link(obj)
    return obj


def _shell(count: int, n: int) -> list[tuple[int, ...]]:
    """Connect successive rings of n vertices, closing both ends."""
    faces: list[tuple[int, ...]] = [
        (k + i, k + (i + 1) % n, k + n + (i + 1) % n, k + n + i)
        for k in range(0, count - n, n)
        for i in range(n)
    ]
    faces.extend([tuple(reversed(range(n))), tuple(range(count - n, count))])
    return faces


def _turn(name: str, group: Any, x: float, profile: list[tuple[float, float]], paint: Any) -> Any:
    """Turn a radial section around local +Z, bottom to top."""
    n = 80
    points = [(r * cos(tau * i / n), r * sin(tau * i / n), z) for r, z in profile for i in range(n)]
    faces = _shell(len(points), n)
    body = _mesh(name, group, points, faces, paint)
    body.location.x = x
    for face in body.data.polygons:
        face.use_smooth = face.loop_total == 4
    return body


def _star(group: Any, gold: Any) -> None:
    # One connected solid with rounded corners and a stepped enamel inset.
    vertices = [
        Vector((cos(a * pi / 5 + pi / 2), sin(a * pi / 5 + pi / 2)))
        * (1.12 if a % 2 == 0 else 0.58)
        for a in range(10)
    ]
    outline = []
    for i, point in enumerate(vertices):
        a = point.lerp(vertices[i - 1], 0.19)
        b = point.lerp(vertices[(i + 1) % 10], 0.19)
        for j in range(7):
            u = j / 6
            outline.append((1 - u) ** 2 * a + 2 * u * (1 - u) * point + u * u * b)
    layers = [
        (0.84, 0.20),
        (0.97, 0.15),
        (1, 0.08),
        (1, -0.08),
        (0.96, -0.16),
        (0.86, -0.207),
        (0.81, -0.21),
        (0.76, -0.184),
        (0.66, -0.219),
        (0.37, -0.289),
    ]
    points = [(r * p.x, y, r * p.y) for r, y in layers for p in outline]
    n = len(outline)
    faces = _shell(len(points), n)
    star = _mesh(
        "Amber",
        group,
        points,
        faces,
        gold,
        _paint("Honey", (1.0, 0.295, 0.017), 0.15, 0.64, rim=True),
        _paint("Sunlit edge", (1, 0.72, 0.2), 0.18, 0.8, rim=True),
        _paint("Burnished", (0.48, 0.084, 0.009), 0.25, 0.30),
    )
    for p in star.data.polygons:
        p.material_index = (0, 0, 3, 0, 0, 2, 3, 1, 1, 1)[p.index // n]
        p.use_smooth = True
    star.location = (-1.75, 0, 1.39)
    star.rotation_euler.z = 0.17


def _bell(group: Any, gold: Any) -> None:
    x = 1.75
    enamel = _paint("Peacock enamel", (0.009, 0.58, 0.54), 0.27, 0.43, rim=True)
    _turn(
        "Bell",
        group,
        x,
        [
            (0.85, 0.84),
            (0.9, 0.87),
            (0.92, 0.92),
            (0.90, 0.97),
            (0.81, 1.04),
            (0.748, 1.15),
            (0.68, 1.32),
            (0.62, 1.69),
            (0.59, 1.83),
            (0.53, 1.94),
            (0.43, 2.03),
            (0.3, 2.097),
            (0.15, 2.13),
        ],
        enamel,
    )
    _turn(
        "Bell lip",
        group,
        x,
        [(0.9, 0.83), (0.96, 0.845), (0.98, 0.88), (0.98, 0.92), (0.95, 0.954), (0.91, 0.96)],
        gold,
    )
    _turn(
        "Fine band", group, x, [(0.77, 1.124), (0.778, 1.135), (0.757, 1.177), (0.73, 1.18)], gold
    )
    _turn("Crown", group, x, [(0.22, 2.1), (0.23, 2.13), (0.2, 2.17), (0.13, 2.2)], gold)
    _turn(
        "Clapper",
        group,
        x,
        [(0.215 * sin(i * pi / 20), 0.746 - 0.215 * cos(i * pi / 20)) for i in range(1, 20)],
        gold,
    )
    bpy.ops.mesh.primitive_torus_add(
        major_radius=0.20, minor_radius=0.068, location=(x, 0, 2.30), rotation=(pi / 2, 0, -0.20)
    )
    ring = bpy.context.object
    ring.name = "Handle"
    ring.data.materials.append(gold)
    for col in tuple(ring.users_collection):
        col.objects.unlink(ring)
    group.objects.link(ring)
    for p in ring.data.polygons:
        p.use_smooth = True


def _studio(group: Any, gold: Any) -> None:
    slate = _paint("Slate", (0.024, 0.037, 0.095), 0.18, 0.30)
    ink = _paint("Ink", (0.008, 0.012, 0.04), 0.02, 0.30)
    for x in (-1.75, 1.75):
        _turn(
            "Stage",
            group,
            x,
            [
                (1.23, 0),
                (1.26, 0.04),
                (1.26, 0.09),
                (1.21, 0.14),
                (1.16, 0.16),
                (1.16, 0.37),
                (1.24, 0.40),
                (1.27, 0.44),
                (1.27, 0.48),
                (1.23, 0.525),
            ],
            slate,
        )
        _turn("Edge", group, x, [(1.26, 0.416), (1.28, 0.428), (1.28, 0.451), (1.26, 0.464)], gold)
        _turn(
            "Inlay", group, x, [(1.16, 0.201), (1.172, 0.207), (1.172, 0.225), (1.16, 0.231)], gold
        )
    _mesh("Floor", group, [(-8, -8, 0), (8, -8, 0), (8, 3, 0), (-8, 3, 0)], [(0, 1, 2, 3)], ink)
    wall = _paint("Dusk", (0.01, 0.017, 0.06))
    tree = wall.node_tree
    xyz = tree.nodes.new("ShaderNodeSeparateXYZ")
    coords = tree.nodes.new("ShaderNodeTexCoord")
    gradient = tree.nodes.new("ShaderNodeValToRGB")
    low, high = gradient.color_ramp.elements
    low.position, low.color = 0.08, (0.043, 0.085, 0.18, 1)
    high.position, high.color = 0.7, (0.004, 0.006, 0.029, 1)
    shader = tree.nodes.new("ShaderNodeEmission")
    tree.links.new(coords.outputs["Generated"], xyz.inputs[0])
    tree.links.new(xyz.outputs["Z"], gradient.inputs[0])
    tree.links.new(gradient.outputs[0], shader.inputs[0])
    tree.links.new(shader.outputs[0], tree.nodes.get("Material Output").inputs[0])
    _mesh("Cyclorama", group, [(-8, 3, 0), (8, 3, 0), (8, 3, 6), (-8, 3, 6)], [(0, 1, 2, 3)], wall)
    rng = Random(21)
    stars = _paint("Starlight", (0.31, 0.44, 0.68), 0, 1.38)
    points = []
    faces = []
    for i in range(96):
        x, z = rng.uniform(-4, 4), rng.uniform(0.25, 4)
        r = rng.uniform(0.008, 0.019) if i % 8 else 0.059
        for j in range(8):
            a = j * pi / 4
            length = r if j % 2 == 0 else 0.32 * r
            points.append((x + length * cos(a), 2.88, z + 1.45 * length * sin(a)))
        faces.append(tuple(range(i * 8, i * 8 + 8)))
    _mesh("Constellation", group, points, faces, stars)


def main() -> None:
    """Generate a fresh, editable Blender file without changing old takes."""
    (name,) = sys.argv[sys.argv.index("--") + 1 :]
    out = Path(name).absolute()
    if out.suffix != ".blend" or out.exists() or out.is_symlink():
        raise ValueError("Expected an unused .blend filename")
    out.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 4
    scene.cycles.max_bounces = 0
    scene.cycles.use_denoising = False
    scene.cycles.use_adaptive_sampling = False
    scene.cycles.use_animated_seed = False
    scene.cycles.seed = 37
    scene.render.threads_mode = "FIXED"
    scene.render.threads = 4
    scene.render.resolution_x, scene.render.resolution_y = 640, 360
    scene.render.resolution_percentage = 100
    scene.render.use_persistent_data = True
    scene.world = bpy.data.worlds.new("Night")
    scene.world.cycles.sampling_method = "NONE"

    gold = _paint("Champagne", (1, 0.48, 0.058), 0.38, 0.41, rim=True)
    _studio(scene.collection, gold)
    _star(scene.collection, gold)
    group = bpy.data.collections.new("Teal")
    scene.collection.children.link(group)
    _bell(group, gold)

    bpy.ops.object.light_add(type="POINT", location=(-1, -3.5, 6))
    light = bpy.context.object.data
    light.color, light.energy = (1, 0.92, 0.81), 1150
    light.shadow_soft_size = 0.10

    bpy.ops.object.camera_add(location=(0, -14, 3.92))
    scene.camera = bpy.context.object
    scene.camera.data.type = "ORTHO"
    scene.camera.data.ortho_scale = 8
    scene.camera.rotation_euler = (
        (Vector((0, 0, 2.03)) - scene.camera.location).to_track_quat("-Z", "Y").to_euler()
    )
    with TemporaryDirectory(dir=out.parent) as work:
        temp = Path(work) / "scene.blend"
        bpy.ops.wm.save_as_mainfile(filepath=str(temp), compress=False)
        os.link(temp, out)


if __name__ == "__main__":
    main()
