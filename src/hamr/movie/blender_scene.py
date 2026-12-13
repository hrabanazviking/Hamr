"""Executed inside Blender with the Hamr builtin .blend open. Files remain unmodified."""

from __future__ import annotations

import sys
from math import cos, pi, sin
from pathlib import Path
from random import Random
from typing import Any

import bpy
from mathutils import Vector


def luminous(name: str, color: tuple[float, float, float]) -> Any:
    material = bpy.data.materials.new(name)
    if not material.node_tree:
        material.use_nodes = True
    tree = material.node_tree
    emission = tree.nodes.new("ShaderNodeEmission")
    emission.inputs["Color"].default_value = (*color, 1)
    tree.links.new(emission.outputs[0], tree.nodes["Material Output"].inputs["Surface"])
    # Exclude the scenery from light sampling so it does not compete with the studio rig.
    material.cycles.emission_sampling = "NONE"
    return material


def festival(scale: float) -> None:
    """Layer the paper lanterns and sparks in world space for parallax."""
    sky = luminous("Dusk", (0, 0, 0))
    tree = sky.node_tree
    coord = tree.nodes.new("ShaderNodeTexCoord")
    xyz = tree.nodes.new("ShaderNodeSeparateXYZ")
    gradient = tree.nodes.new("ShaderNodeValToRGB")
    low, high = gradient.color_ramp.elements
    low.position, low.color = 0.33, (0.08, 0.28, 0.33, 1)
    high.position, high.color = 0.64, (0.012, 0.024, 0.087, 1)
    tree.links.new(coord.outputs["Generated"], xyz.inputs[0])
    tree.links.new(xyz.outputs["Z"], gradient.inputs[0])
    tree.links.new(gradient.outputs[0], tree.nodes["Emission"].inputs[0])

    def prop(name: str, points: list, faces: list, material: Any) -> Any:
        mesh = bpy.data.meshes.new(name)
        mesh.from_pydata(points, [], faces)
        obj = bpy.data.objects.new(name, mesh)
        bpy.context.collection.objects.link(obj)
        obj.scale = (scale,) * 3
        obj.visible_shadow = obj.visible_diffuse = obj.visible_glossy = False
        mesh.materials.append(material)
        return obj

    prop("Sky", [(-10, 4, -3), (10, 4, -3), (10, 4, 5), (-10, 4, 5)], [(0, 1, 2, 3)], sky)
    gold = luminous("Gold", (4.5, 2.4, 0.7))
    rng = Random(15)
    points: list[tuple[float, float, float]] = []
    faces: list[tuple[int, ...]] = []
    for _ in range(145):
        x, y, z = rng.uniform(-3, 3), rng.uniform(0.4, 3), rng.uniform(-0.2, 1.9)
        r = rng.uniform(0.0018, 0.0085)
        faces.append(tuple(range(len(points), len(points) + 4)))
        points.extend([(x - r, y, z), (x, y, z - 1.6 * r), (x + r, y, z), (x, y, z + 1.6 * r)])
    prop("Fireflies", points, faces, gold)

    coral = luminous("Silk", (2.7, 0.33, 0.08))
    tree = coral.node_tree
    facing = tree.nodes.new("ShaderNodeLayerWeight")
    silk = tree.nodes.new("ShaderNodeValToRGB")
    center, edge = silk.color_ramp.elements
    center.color = (4.4, 0.64, 0.09, 1)
    edge.color = (0.64, 0.045, 0.02, 1)
    tree.links.new(facing.outputs["Facing"], silk.inputs[0])
    tree.links.new(silk.outputs[0], tree.nodes["Emission"].inputs[0])
    ink = luminous("Rims", (0.09, 0.033, 0.06))
    for x, y, z, r in (
        (-1.5, 1.6, 0.51, 0.105),
        (-0.72, 0.7, 0.98, 0.092),
        (-0.68, 1.1, 0.44, 0.053),
        (0.48, 1.5, 1.05, 0.06),
        (0.86, 0.8, 0.33, 0.077),
        (1.18, 1.1, 1.03, 0.125),
        (1.72, 1.3, 0.70, 0.075),
    ):
        # A lathed tassel, lower band, lantern body and cap.
        rings = [
            (-2.3, 0.10),
            (-1.42, 0.05),
            (-1.41, 0.55),
            (-1.2, 0.55),
            (-1.06, 0.75),
            (-0.62, 1),
            (0.62, 1),
            (1.06, 0.75),
            (1.2, 0.55),
            (1.41, 0.55),
        ]
        points = [
            (x + r * w * cos(i * pi / 8), y + r * w * sin(i * pi / 8), z + r * h)
            for h, w in rings
            for i in range(16)
        ]
        faces = [
            (j + i, j + (i + 1) % 16, j + (i + 1) % 16 + 16, j + i + 16)
            for j in range(0, len(points) - 16, 16)
            for i in range(16)
        ]
        lantern = prop("Lantern", points, faces, coral)
        lantern.data.materials.append(gold)
        lantern.data.materials.append(ink)
        for poly in lantern.data.polygons:
            poly.material_index = (1, 2, 2, 1, 0, 0, 0, 1, 2)[poly.index // 16]


def pose(rig: Any, keys: Any, action: str, t: float) -> None:
    pulse = sin(pi * t) ** 2
    wave = pulse if action == "wave" else 0
    nod = pulse if action == "nod" else 0
    bones = rig.pose.bones
    for name in ("head", "leftUpperArm", "leftLowerArm", "rightUpperArm"):
        bones[name].rotation_mode = "XYZ"
    bones["rightUpperArm"].rotation_euler = (-1.31, 0, 0.07)
    bones["leftUpperArm"].rotation_euler = (-1.31 + 1.12 * wave, 0, -0.07 - 0.15 * wave)
    bones["leftLowerArm"].rotation_euler = (wave * (1.54 + 0.48 * sin(6 * pi * t)), 0, 0)
    bones["head"].rotation_euler = (0.26 * nod, 0.14 * wave - 0.09 * nod, 0.11 * wave)
    keys["happy"].value = 0.18 + pulse * 0.82
    # The starter tucks the iris behind the lid. An in-between value leaves a
    # dark disk visible, so hold the closed drawing at the bottom of the nod.
    blink = float(action == "nod" and abs(t - 0.50) < 0.06)
    keys["blinkLeft"].value = keys["blinkRight"].value = blink


def frame_camera(camera: Any, scale: float, move: str, t: float, aspect: float) -> None:
    # Choose a vertical field in units of character height, respecting narrow frames.
    u = t * t * (3 - 2 * t)
    if move == "arc":
        angle, field, target = -0.29 + 0.40 * u, 0.83, (0.07, 0, 0.66)
    elif move == "pullback":
        angle, field, target = 0.06, 0.17 + 0.99 * u, (0, 0, 0.80 - 0.31 * u)
    else:
        angle, field, target = 0.17, 0.60 - 0.16 * u, (-0.02, 0, 0.81)
    camera.data.type = "PERSP"
    camera.data.sensor_fit = "VERTICAL"
    camera.data.sensor_height = 24
    camera.data.lens = 55
    distance = 0.11 + max(field, 0.7 * field / aspect) * 55 / 24
    camera.data.dof.use_dof = True
    camera.data.dof.aperture_fstop = 3.6
    camera.data.dof.focus_distance = (distance - 0.12) * scale
    aim = Vector(target) * scale
    camera.location = aim + Vector((sin(angle), -cos(angle), 0.065)) * distance * scale
    camera.rotation_euler = (aim - camera.location).to_track_quat("-Z", "Y").to_euler()


def main() -> None:
    folder, move, action, *numbers = sys.argv[sys.argv.index("--") + 1 :]
    frames, fps, width, height = map(int, numbers[:4])
    exposure, reveal = float(numbers[4]), int(numbers[5])
    scene = bpy.context.scene
    scene.view_settings.exposure = exposure
    rig = bpy.data.objects["Humanoid"]
    keys = bpy.data.meshes["Character"].shape_keys.key_blocks
    scale = rig.data.bones["head"].head_local.z / 0.69
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 9
    scene.cycles.seed = 42
    scene.cycles.use_animated_seed = False
    scene.cycles.max_bounces = 1
    scene.cycles.use_denoising = True
    scene.cycles.denoising_use_gpu = False
    scene.render.use_persistent_data = True
    scene.render.threads_mode = "FIXED"
    scene.render.threads = 4
    scene.render.resolution_percentage = 100
    scene.render.resolution_x, scene.render.resolution_y = width, height
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.render.fps = fps
    scene.render.fps_base = 1
    scene.world.node_tree.nodes["Background"].inputs[1].default_value = 0.34
    bpy.data.lights["Rim"].color = (1, 0.46, 0.20)
    bpy.data.lights["Rim"].energy = 800
    bpy.data.lights["Fill"].color = (0.40, 0.65, 1)
    festival(scale)
    for index in range(frames):
        t = index / max(frames - 1, 1)
        scene.frame_set(index + 1)
        pose(rig, keys, action, t)
        # A monotonic reparameterization puts the midpoint on the authored reveal.
        camera_t = t
        if reveal:
            midpoint = reveal / (frames - 1)
            camera_t = t * (1 - midpoint) / (midpoint + t * (1 - 2 * midpoint))
        frame_camera(scene.camera, scale, move, camera_t, width / height)
        scene.render.filepath = str(Path(folder) / f"frame-{index + 1:06d}.png")
        bpy.ops.render.render(write_still=True)


if __name__ == "__main__":
    main()
