"""Run in Blender after loading a Hamr .blend to render five consistent review views."""

import json
import math
import sys
from pathlib import Path
from time import perf_counter

import bpy
from mathutils import Vector


def wireframe(scene):
    material = bpy.data.materials.new("Topology")
    if bpy.app.version < (5, 0, 0):
        material.use_nodes = True
    tree = material.node_tree
    wire = tree.nodes.new("ShaderNodeWireframe")
    wire.use_pixel_size = True
    wire.inputs["Size"].default_value = 0.57
    mix = tree.nodes.new("ShaderNodeMixRGB")
    mix.inputs[1].default_value = (0.73, 0.76, 0.81, 1)
    mix.inputs[2].default_value = (0.025, 0.01, 0.05, 1)
    flat = tree.nodes.new("ShaderNodeEmission")
    tree.links.new(wire.outputs[0], mix.inputs[0])
    tree.links.new(mix.outputs[0], flat.inputs[0])
    tree.links.new(flat.outputs[0], tree.nodes.get("Material Output").inputs["Surface"])
    scene.view_layers[0].material_override = material


def main():
    args = sys.argv[sys.argv.index("--") + 1 :]
    folder = Path(args[0]).resolve()
    folder.mkdir(parents=True, exist_ok=True)
    scene = bpy.context.scene
    cam = scene.camera
    aspect = scene.render.resolution_x / scene.render.resolution_y
    scene.render.resolution_x = scene.render.resolution_y = int(args[1]) if len(args) > 1 else 576
    scene.cycles.samples = int(args[2]) if len(args) > 2 else 16
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
    from hamr.scripts.cycles_device import configure

    print(
        "Cycles device",
        configure(scene, args[3] if len(args) > 3 and args[3] != "legacy" else "metal"),
    )
    scene.cycles.use_adaptive_sampling = False
    scene.render.image_settings.file_format = "PNG"
    scale = cam.data.ortho_scale / max(aspect, 1)
    center = cam.location.z
    if "legacy" in args:
        center, scale = 1.32, 0.86
    timings = {}
    views = [("front", 0), ("profile", -90), ("three-quarter", -38), ("detail", 0)]
    if "expressions" in args:
        mesh = next(o.data for o in scene.objects if o.type == "MESH" and o.data.shape_keys)
        keys = mesh.shape_keys.key_blocks
        views.extend(
            [
                ("eyes", 0),
                ("blink", 0),
                ("aa", -22),
                ("happy", 0),
                ("sad", 0),
                ("back", -154),
                ("body", -20),
            ]
        )
    for name, angle in views + [("wire", -24)]:
        if "expressions" in args:
            for key in list(keys)[1:]:
                key.value = float(
                    key.name == name or (name == "blink" and key.name.startswith("blink"))
                )
        close = name in ("detail", "wire", "blink", "aa", "happy", "sad", "eyes")
        target = Vector((0, 0, center + (0.10 * scale if close else 0)))
        if name in ("back", "body"):
            unit = scale / 25.6
            target = Vector((0, 0, unit * (71 if name == "back" else 50)))
        angle = math.radians(angle)
        cam.location = target + Vector((4 * math.sin(angle), -4 * math.cos(angle), 0))
        cam.rotation_euler = (target - cam.location).to_track_quat("-Z", "Y").to_euler()
        cam.data.ortho_scale = scale * (0.61 if close else 1)
        if name == "eyes":
            cam.data.ortho_scale = scale * 0.348
        if name in ("back", "body"):
            cam.data.ortho_scale = unit * (63 if name == "back" else 108)
        if name == "wire":
            wireframe(scene)
        scene.render.filepath = str(folder / (name + ".png"))
        start = perf_counter()
        if "FINISHED" not in bpy.ops.render.render(write_still=False):
            raise RuntimeError(f"Render failed for {name}")
        rendered = perf_counter()
        bpy.data.images["Render Result"].save_render(scene.render.filepath, scene=scene)
        timings[name] = {"render_s": rendered - start, "png_s": perf_counter() - rendered}
    (folder / "timings.json").write_text(json.dumps(timings, indent=2))


if __name__ == "__main__":
    main()
