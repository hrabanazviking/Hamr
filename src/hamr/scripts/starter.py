"""A clothed, articulated, stylized starter for a stock Blender installation.

Model coordinates are hundredths of the character's height. The face points
towards Blender -Y (glTF +Z). Each piece is bound to a named joint.
"""

from __future__ import annotations

from collections import defaultdict
from math import cos, pi, sin
from typing import Any

import bpy
import numpy as np
from mathutils import Euler, Vector

from hamr.export.variants import linear_rgb
from hamr.rigs.verify import VRM_BONE_HIERARCHY

Point = tuple[float, float, float]


def _rig(unit: float, joints: dict[str, tuple[Point, Point]] | None = None) -> Any:
    skeleton = bpy.data.armatures.new("Humanoid")
    rig = bpy.data.objects.new("Humanoid", skeleton)
    bpy.context.collection.objects.link(rig)
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode="EDIT")

    def bone(name: str, start: Point, end: Point) -> None:
        if joints is not None:
            start, end = joints[name]
        joint = skeleton.edit_bones.new(name)
        joint.head, joint.tail = Vector(start) * unit, Vector(end) * unit
        parent = VRM_BONE_HIERARCHY[name]
        if parent:
            joint.parent = skeleton.edit_bones[parent]

    for name, z, top in (
        ("hips", 45, 49),
        ("spine", 49, 55),
        ("chest", 55, 60),
        ("upperChest", 60, 64),
        ("neck", 64, 69),
        ("head", 69, 92),
    ):
        bone(name, (0, 0, z), (0, 0, top))
    bone("jaw", (0, -4, 75), (0, -10, 72))
    for side, sign in (("left", 1), ("right", -1)):
        for part, start, end in (
            ("Shoulder", 2, 10),
            ("UpperArm", 10, 25),
            ("LowerArm", 25, 39),
            ("Hand", 39, 46),
        ):
            bone(side + part, (sign * start, 0, 62), (sign * end, 0, 62))
        x = sign * 5
        bone(side + "Eye", (x, -11, 80), (x, -14, 80))
        bone(side + "UpperLeg", (x, 0, 45), (x, -0.5, 25))
        bone(side + "LowerLeg", (x, -0.5, 25), (x, 0, 5))
        bone(side + "Foot", (x, 0, 5), (x, -5, 2))
        bone(side + "Toes", (x, -5, 2), (x, -8, 2))
    bpy.ops.object.mode_set(mode="OBJECT")
    return rig


def build_starter(spec: dict, *, studio: bool) -> None:
    unit = spec["body"]["height_cm"] / 10000
    rig = _rig(unit)
    hair, eyes = spec["hair"], spec["face"]["eyes"]
    outfit: dict = next(iter(spec["clothing"]), {})
    palette = {
        "Skin": spec["body"]["skin"]["base_hex"],
        "Hair": hair["color"]["roots"],
        "Iris": eyes["iris_hex"],
        "Outfit": outfit.get("primary_hex", "#253151"),
        "Scarf": outfit.get("accent_hex", "#E95745"),
        "Trim": outfit.get("trim_hex", "#F8BD60"),
        "Ink": "#211D33",
        "Ivory": "#FFF6E7",
        "Blush": "#EF8F7E",
    }
    mesh = bpy.data.meshes.new("Character")
    obj = bpy.data.objects.new(spec["name"], mesh)
    bpy.context.collection.objects.link(obj)
    for name, color in palette.items():
        material = bpy.data.materials.new(name)
        material.diffuse_color = (*linear_rgb(color), 1)
        if bpy.app.version < (5, 0, 0):
            material.use_nodes = True
        shader = material.node_tree.nodes.get("Principled BSDF")
        shader.inputs["Base Color"].default_value = material.diffuse_color
        shader.inputs["Roughness"].default_value = 0.65
        mesh.materials.append(material)

    vertices: list[Point] = []
    faces: list[tuple[int, ...]] = []
    slots: list[int] = []
    groups: defaultdict[str, list[int]] = defaultdict(list)
    lids: dict[str, range] = {}
    circle = [(cos(i * pi / 10), sin(i * pi / 10)) for i in range(20)]

    def shape(bone: str, color: str, center: Point, rings: list[Point], angle: float = 0) -> None:
        """Join elliptical cross-sections, ordered from bottom to top."""
        start = len(vertices)
        offset = len(faces)
        n = len(circle)
        for z, width, depth in rings:
            row = len(vertices)
            for i, (u, v) in enumerate(circle):
                x = u * width
                vertices.append(
                    (
                        (center[0] + x * cos(angle) + z * sin(angle)) * unit,
                        (center[1] + v * depth) * unit,
                        (center[2] + z * cos(angle) - x * sin(angle)) * unit,
                    )
                )
                if row != start:
                    a, b = row + i, row + (i + 1) % n
                    faces.append((a - n, b - n, b, a))
        faces.extend((tuple(reversed(range(start, start + n))), tuple(range(row, row + n))))
        groups[bone].extend(range(start, len(vertices)))
        slots.extend([list(palette).index(color)] * (len(faces) - offset))

    def oval(bone: str, color: str, center: Point, size: Point, angle: float = 0) -> None:
        w, d, h = size
        shape(
            bone,
            color,
            center,
            [(h * sin(t), w * cos(t), d * cos(t)) for t in (i * pi / 16 for i in range(-7, 8))],
            angle,
        )

    # Tunic, flared hem, cowl, and clasp
    shape("hips", "Outfit", (0, 0, 0), [(35, 14, 9), (36, 14.3, 9.2), (49, 8, 6)])
    shape("hips", "Trim", (0, 0, 0), [(36.5, 14.2, 9.2), (37.4, 13.8, 9)])
    shape("chest", "Outfit", (0, 0, 0), [(46, 9.7, 7), (52, 8, 6), (62, 11, 7), (65, 5, 4)])
    oval("neck", "Skin", (0, 0, 67), (4, 4, 6))
    oval("upperChest", "Scarf", (0, 0, 65), (10, 8, 3.4))
    for sign in (-1, 1):
        oval("upperChest", "Scarf", (sign * 2.4, -7, 60), (1.9, 1, 5), -sign * 0.35)
    oval("upperChest", "Trim", (0, -8, 63), (2, 1, 2))
    oval("upperChest", "Iris", (0, -8.6, 63), (1.25, 0.65, 1.25))
    oval("head", "Skin", (0, 0, 82), (15.5, 13.8, 14.7))
    oval("head", "Hair", (0, 2, 86), (16.8, 14.4, 14.1))
    length = {
        "short": 6,
        "medium": 11,
        "shoulder": 14,
        "shoulder-plus": 17,
        "long": 21,
        "very-long": 27,
    }[hair["length"]]
    if hair["style"] in ("bun", "ponytail", "messy-bun"):
        oval("head", "Hair", (0, 14, 91), (9, 9, 9))
        if hair["style"] == "ponytail":
            oval("head", "Hair", (0, 17, 89 - length), (7, 6, length + 1))
        length = 6
    else:
        oval("head", "Hair", (0, 8, 86 - length), (15, 7, length + 3))
    for side, sign in (("left", 1), ("right", -1)):
        x = sign * 5
        oval(side + "UpperLeg", "Ink", (x, 0, 34), (4, 4.1, 13))
        shape(side + "LowerLeg", "Ink", (x, 0, 0), [(4, 3, 3), (19, 3.8, 4), (26, 3, 3)])
        shape(side + "LowerLeg", "Outfit", (x, 0, 0), [(4, 3.6, 4), (15, 4.1, 4.4)])
        shape(side + "LowerLeg", "Trim", (x, 0, 0), [(14, 4.2, 4.5), (15, 4.2, 4.5)])
        oval(side + "Foot", "Outfit", (x, -2, 3.5), (4.1, 7.1, 3.6))
        oval(side + "UpperArm", "Outfit", (sign * 17, 0, 62), (10.5, 4, 4.5))
        shape(
            side + "LowerArm",
            "Outfit",
            (0, 0, 62),
            [(24, 3.3, 3.3), (35, 4.8, 4.8), (37, 4.1, 4.1)],
            sign * pi / 2,
        )
        oval(side + "LowerArm", "Trim", (sign * 37, 0, 62), (1.2, 4, 4))
        oval(side + "Hand", "Skin", (sign * 41, 0, 62), (5, 3, 2.4))
        oval(side + "Hand", "Skin", (sign * 40, -2.4, 62), (2.2, 1.6, 1.6))
        # Locks, bangs and face
        wave = 0.17 if hair["style"] in ("wavy", "wild-curly", "curly") else 0.04
        oval(
            "head",
            "Hair",
            (sign * 14, -4, 86 - length / 2),
            (2.4 + hair["volume"], 5, length / 2 + 8),
            -sign * wave,
        )
        oval("head", "Hair", (sign * 9, -9.6, 90), (4.7, 3.6, 9), -sign * 0.65)
        oval("head", "Hair", (sign * 4, -11.6, 92), (4.5, 3.5, 8), -sign * 0.85)
        oval("head", "Skin", (sign * 14.7, -1, 79), (2, 2, 3))
        oval("head", "Blush", (sign * 8, -10.8, 76.7), (2.1, 0.55, 0.75))
        eye = side + "Eye"
        height = min(4.2, eyes["size"] * 3.1)
        lid_start = len(vertices)
        oval(eye, "Ink", (x, -12.7, 80.5), (3.45, 1, height + 0.4))
        lids[eye] = range(lid_start, len(vertices))
        oval(eye, "Ivory", (x, -12.9, 80), (3.25, 1, height))
        oval(eye, "Iris", (x, -13.6, 80.2), (2.5, 0.8, height * 0.94))
        oval(eye, "Ink", (x, -14.1, 80.6), (1.6, 0.54, height * 0.77))
        oval(eye, "Ivory", (x - 0.8, -14.65, 81.8), (0.76, 0.25, 0.83))
        oval("jaw", "Ink", (sign * 0.74, -11.8, 74.4), (1, 0.35, 0.24), -sign * 0.34)
    oval("head", "Hair", (-1.5, -12.3, 91), (3, 2.8, 7.6), 0.35)
    for z in (86, 88):
        oval("head", "Trim", (11, -12.6, z), (2.5, 0.55, 0.55), -0.4)

    mesh.from_pydata(vertices, [], faces)
    mesh.polygons.foreach_set("material_index", slots)
    mesh.polygons.foreach_set("use_smooth", [True] * len(faces))
    mesh.update()
    for name, indices in groups.items():
        obj.vertex_groups.new(name=name).add(indices, 1, "REPLACE")
    obj.parent = rig
    obj.modifiers.new("Pose", "ARMATURE").object = rig
    bpy.context.view_layer.objects.active = obj
    basis = obj.shape_key_add(name="Basis")
    coords = np.empty((len(basis.data), 3), dtype=np.float32)
    basis.data.foreach_get("co", coords.ravel())

    def expression(name: str, posed: np.ndarray) -> None:
        key = obj.shape_key_add(name=name, from_mix=False)
        key.value = 0
        key.data.foreach_set("co", posed.ravel())

    for side in ("Left", "Right"):
        eye = side.lower() + "Eye"
        lid = np.asarray(lids[eye])
        iris = np.setdiff1d(groups[eye], lid)
        posed = coords.copy()
        # Use doubles for the arithmetic, matching Python's per-point calculation.
        distance = np.abs(coords[lid, 0].astype(float)) / unit - 5
        height = coords[lid, 2].astype(float)
        posed[lid, 2] = (80.6 - 0.1 * distance**2) * unit + (height - 80 * unit) * 0.1
        posed[lid, 1] = coords[lid, 1].astype(float) - unit
        posed[iris, 2] = 80 * unit + (coords[iris, 2].astype(float) - 80 * unit) * 0.05
        posed[iris, 1] = coords[iris, 1].astype(float) + 5 * unit
        expression("blink" + side, posed)

    jaw = groups["jaw"]
    x, y, z = coords[jaw].astype(float).T
    for name, width, curve in (("happy", 1.7, 0.5), ("sad", 1.25, -0.85), ("aa", 0.8, 0)):
        posed = coords.copy()
        posed[jaw, 2] = z + np.abs(x) * curve
        posed[jaw, 0] = x * width
        if name == "aa":
            posed[jaw, 2] = 74 * unit + (z - 74.4 * unit) * 2.7
            posed[jaw, 1] = y - 0.5 * unit
        expression(name, posed)
    if studio:
        _frame(unit)
        _studio(unit * 100)


def _frame(unit: float) -> None:
    """Open in a centered, front-facing material-color view."""
    for screen in bpy.data.screens:
        for area in screen.areas:
            if area.type == "VIEW_3D":
                space = area.spaces.active
                space.overlay.show_overlays = False
                space.shading.type = "SOLID"
                space.shading.color_type = "MATERIAL"
                view = space.region_3d
                view.view_perspective = "ORTHO"
                view.view_rotation = Euler((pi / 2, 0, 0)).to_quaternion()
                view.view_location = (0, 0, 50 * unit)
                view.view_distance = 110 * unit


def _studio(height: float) -> None:
    """A soft three-light setup for F12 renders, kept out of asset exports."""
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.samples = 16
    scene.render.resolution_x = scene.render.resolution_y = 1024
    scene.render.resolution_percentage = 100
    if bpy.app.version < (5, 0, 0):
        scene.world.use_nodes = True
    sky = scene.world.node_tree.nodes["Background"]
    sky.inputs[0].default_value = (0.55, 0.61, 0.78, 1)
    sky.inputs[1].default_value = 0.65
    if bpy.app.version >= (4, 0, 0):
        scene.view_settings.view_transform = "AgX"
        scene.view_settings.look = "AgX - Medium High Contrast"
    camera = bpy.data.cameras.new("Portrait")
    camera.type = "ORTHO"
    camera.ortho_scale = height * 1.12
    scene.camera = bpy.data.objects.new(camera.name, camera)
    scene.collection.objects.link(scene.camera)
    scene.camera.location = (0, -6, height / 2)
    scene.camera.rotation_euler = (pi / 2, 0, 0)
    for name, position, power, color in (
        ("Key", (-2, -3, 4), 300, (1, 0.87, 0.76)),
        ("Fill", (2, -2, 2), 100, (0.8, 0.9, 1)),
        ("Rim", (1, 2, 3), 400, (1, 0.8, 0.6)),
    ):
        light = bpy.data.lights.new(name, "AREA")
        light.energy, light.color, light.size, light.shape = power, color, 3, "DISK"
        obj = bpy.data.objects.new(name, light)
        scene.collection.objects.link(obj)
        obj.location = position
        direction = Vector((0, 0, height * 0.6)) - obj.location
        obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
