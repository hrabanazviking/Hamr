"""A plum velvet sweep and photographic lights for the jewellery atelier."""

from __future__ import annotations

from math import atan2, cos, exp, hypot, pi, sin, tau
from typing import Any

import bpy  # type: ignore[import-not-found]
from mathutils import Vector  # type: ignore[import-not-found]

Point = tuple[float, float, float]
# Local X is screen right, Y runs away from the principal camera.
_AZIMUTH = atan2(3, 5)


def _ease(value: float) -> float:
    t = min(1.0, max(0.0, value))
    return t * t * (3 - 2 * t)


def _drape(x: float, y: float) -> float:
    """Keep the footprint level. Shape long folds and smaller creases around it."""
    envelope = _ease((hypot(x, y) - 1.045) / 0.625)
    if not envelope:
        return 0.0
    bias = y - 0.53 * x + 0.35 * sin(1.6 * x - 0.15 * y)
    gather = x + 0.58 * y + 0.24 * sin(1.9 * y - 0.3 * x)
    hem = y + 1.51 + 0.55 * x - 0.10 * sin(3.1 * x + 0.32 * y)
    ridges = (
        0.19 * exp(-(((bias + 2.18) / 0.25) ** 2)) * _ease(x + 0.5)
        + 0.083 * exp(-(((bias + 1.73) / 0.125) ** 2)) * _ease(x + 0.5)
        + 0.22 * exp(-(((bias - 1.95) / 0.38) ** 2))
        + 0.13 * exp(-(((bias - 2.46) / 0.17) ** 2))
        + 0.18 * exp(-(((gather - 1.61) / 0.26) ** 2)) * _ease(1 - y)
        + 0.21 * exp(-(((gather + 1.81) / 0.24) ** 2)) * _ease(y + 1.6)
        + 0.067 * exp(-(((gather + 1.45) / 0.126) ** 2)) * _ease(y + 1.3)
        + 0.24 * exp(-((hem / 0.28) ** 2)) * _ease(-x + 0.51)
        + 0.09 * exp(-(((hem + 0.39) / 0.16) ** 2)) * _ease(-x + 0.61)
        + 0.016 * sin(9.7 * bias + 2 * cos(gather))
    )
    return envelope * ridges


def _velvet() -> Any:
    mat = bpy.data.materials.new("Mulberry • cut velvet")
    if not mat.node_tree:
        mat.use_nodes = True
    tree = mat.node_tree
    link = tree.links.new
    surface = tree.nodes["Principled BSDF"]
    mat.diffuse_color = (0.048, 0.007, 0.019, 1)
    surface.inputs["Base Color"].default_value = mat.diffuse_color
    surface.inputs["Roughness"].default_value = 0.64
    surface.inputs["Specular IOR Level"].default_value = 0.18
    surface.inputs["Sheen Weight"].default_value = 0.29
    surface.inputs["Sheen Tint"].default_value = (0.33, 0.066, 0.12, 1)
    surface.inputs["Sheen Roughness"].default_value = 0.42

    def node(kind: str, x: int, y: int) -> Any:
        item = tree.nodes.new("ShaderNode" + kind)
        item.location = (x, y)
        return item

    # Stretched noise in object space keeps the nap attached to the fabric.
    coord = node("TexCoord", -1090, 190)
    scale = node("VectorMath", -880, 190)
    scale.operation = "MULTIPLY"
    scale.inputs[1].default_value = (1, 2.4, 1)
    noise = node("TexNoise", -670, 190)
    noise.inputs["Scale"].default_value = 86
    noise.inputs["Detail"].default_value = 1.2
    bump = node("Bump", -430, 190)
    bump.inputs["Strength"].default_value = 0.22
    bump.inputs["Distance"].default_value = 0.0024
    link(coord.outputs["Object"], scale.inputs[0])
    link(scale.outputs[0], noise.inputs["Vector"])
    link(noise.outputs["Fac"], bump.inputs["Height"])
    link(bump.outputs[0], surface.inputs["Normal"])

    nap = node("ValToRGB", -420, 530)
    low, high = nap.color_ramp.elements
    low.position, high.position = 0.21, 0.79
    low.color, high.color = (0.024, 0.003, 0.008, 1), (0.067, 0.012, 0.031, 1)
    link(noise.outputs["Fac"], nap.inputs[0])
    link(nap.outputs[0], surface.inputs["Base Color"])

    # Fade to the painted cyclorama only beyond the subject and its contact shadows.
    backdrop = node("VertexColor", -300, 860)
    backdrop.layer_name = "Backdrop"
    glow = node("Emission", 95, 830)
    blend = node("MixShader", 350, 740)
    link(backdrop.outputs["Color"], glow.inputs["Color"])
    link(backdrop.outputs["Alpha"], blend.inputs[0])
    link(surface.outputs[0], blend.inputs[1])
    link(glow.outputs[0], blend.inputs[2])
    output = tree.nodes["Material Output"]
    output.location = (640, 730)
    link(blend.outputs[0], output.inputs[0])
    mat.cycles.emission_sampling = "NONE"
    return mat


def _sweep(group: Any, detail: bool) -> None:
    count, rings = (480, 128) if detail else (240, 64)
    points = []
    colors: list[float] = []
    # The far lip curves up outside the camera orbit. The central polygon is planar.
    section = [(1 + 3.2 * j / rings, 0.0) for j in range(rings + 1)]
    section += [(r, 0.0) for r in (4.7, 5.5, 6.5, 8.0)]
    section += [(8 + 2 * sin(a * pi / 32), 2 - 2 * cos(a * pi / 32)) for a in range(1, 17)]
    section += [(10, z) for z in (3, 5, 8, 14)]
    for radius, z in section:
        for j in range(count):
            x, y = radius * cos(tau * j / count), radius * sin(tau * j / count)
            height = _drape(x, y) * _ease((4.2 - radius) / 1.2)
            points.append((x, y, z + height))
            pool = exp(-(((x + 0.75) / 3.5) ** 2) - ((radius + z - 4.5) / 3.7) ** 2)
            fade = _ease((radius - 2.25) / 2.0)
            colors.extend((0.012 + 0.052 * pool, 0.005 + 0.012 * pool, 0.014 + 0.012 * pool, fade))
    faces = [tuple(range(count))]
    for k in range(0, len(points) - count, count):
        for j in range(count):
            first, second = k + j, k + (j + 1) % count
            faces.append((first, first + count, second + count, second))
    mesh = bpy.data.meshes.new("Hand-gathered sweep")
    mesh.from_pydata(points, [], faces)
    mesh.polygons.foreach_set("use_smooth", [True] * len(faces))
    mesh.color_attributes.new("Backdrop", "FLOAT_COLOR", "POINT").data.foreach_set("color", colors)
    mesh.materials.append(_velvet())
    cloth = bpy.data.objects.new("Mulberry sweep", mesh)
    group.objects.link(cloth)
    cloth.rotation_euler.z = _AZIMUTH
    cloth["part"] = "set"


def _box(
    group: Any,
    name: str,
    position: Point,
    color: Point,
    power: float,
    width: float,
    height: float,
    *,
    diffuse: bool = True,
) -> None:
    lamp = bpy.data.lights.new(name, type="AREA")
    lamp.shape = "RECTANGLE"
    lamp.size, lamp.size_y = width, height
    lamp.energy, lamp.color = power, color
    obj = bpy.data.objects.new(name, lamp)
    group.objects.link(obj)
    x, y, z = position
    c, s = cos(_AZIMUTH), sin(_AZIMUTH)
    obj.location = (c * x - s * y, s * x + c * y, z)
    obj.rotation_euler = (Vector((0, 0, 0.9)) - obj.location).to_track_quat("-Z", "Y").to_euler()
    obj.visible_diffuse = diffuse
    obj["part"] = "set"


def build(finish: str) -> None:
    """Add only the set, lights and world to the current Blender scene."""
    if finish not in ("draft", "atelier"):
        raise ValueError("Expected draft or atelier studio finish")
    scene = bpy.context.scene
    group = bpy.data.collections.new("Atelier • set")
    scene.collection.children.link(group)
    world = bpy.data.worlds.new("Ink blue bounce")
    world.color = (0.078, 0.088, 0.115)
    scene.world = world
    _sweep(group, finish == "atelier")
    _box(group, "Key • silk", (-3.5, -2.9, 4.7), (1, 0.86, 0.70), 440, 2.8, 3.6)
    _box(group, "Fill • sky", (3.4, -2.1, 2.5), (0.60, 0.81, 1), 115, 2.3, 3.2)
    _box(group, "Edge • foil", (1.9, 2.1, 4.3), (1, 0.75, 0.48), 380, 1.0, 3.2)
    _box(group, "Back • ribbon", (-1.6, 2.2, 3.1), (0.65, 0.84, 1), 160, 0.54, 2.4)
    # These two low strips shape lacquer reflections without spotlighting the cloth.
    _box(group, "Low left", (-1.49, -0.44, 0.21), (1, 0.92, 0.82), 5, 0.66, 1.3, diffuse=False)
    _box(group, "Low right", (1.35, -0.66, 0.25), (0.65, 0.92, 1), 3.3, 0.26, 1.3, diffuse=False)
