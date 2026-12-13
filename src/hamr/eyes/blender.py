"""Internal Blender data worker. No external scripts, drivers or image assets."""

import json
import sys
from pathlib import Path

import bpy
import numpy as np


def create(root):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    spec = json.loads((root / "intent.json").read_text())
    scene = json.loads((root / "scene.json").read_text())
    data = np.load(root / "keys.npz", allow_pickle=False)
    points = data["points"] * [1, -1, 1]
    mesh = bpy.data.meshes.new("Eye relief")
    mesh.from_pydata(points[0].tolist(), [], data["faces"].tolist())
    actor = bpy.data.objects.new("Astrally eyes", mesh)
    sc = bpy.context.scene
    sc.collection.objects.link(actor)
    for name, value in spec["palette"].items():
        mat = bpy.data.materials.new(name)
        mat.use_nodes = True
        nt = mat.node_tree
        nt.nodes.clear()
        light = nt.nodes.new("ShaderNodeEmission")
        rgb = np.frombuffer(bytes.fromhex(value), dtype=np.uint8) / 255
        rgba = [*(np.where(rgb > 0.04045, ((rgb + 0.055) / 1.055) ** 2.4, rgb / 12.92)), 1]
        mat.diffuse_color = rgba
        light.inputs["Color"].default_value = rgba
        nt.links.new(light.outputs[0], nt.nodes.new("ShaderNodeOutputMaterial").inputs["Surface"])
        mesh.materials.append(mat)
    mesh.polygons.foreach_set("material_index", data["materials"].astype(np.int32))
    for group, start, stop in scene["groups"]:
        vg = actor.vertex_groups.get(group) or actor.vertex_groups.new(name=group)
        vg.add(list(range(start, stop)), 1.0, "REPLACE")
    actor.shape_key_add(name="Open")
    for value, locations in zip(data["samples"][1:], points[1:], strict=True):
        key = actor.shape_key_add(name=f"Blink {value:.4f}", from_mix=False)
        key.data.foreach_set("co", locations.astype(np.float32).ravel())
        for frame, weight in enumerate(spec["blink"], 1):
            key.value = float(value == weight)
            key.keyframe_insert(data_path="value", frame=frame)
    actor["eye_templates"] = json.dumps(spec["ids"])
    cam = bpy.data.cameras.new("Front")
    cam.type = "ORTHO"
    cam.ortho_scale = scene["height"] * scene["size"][0] / scene["size"][1]
    sc.camera = bpy.data.objects.new(cam.name, cam)
    sc.collection.objects.link(sc.camera)
    sc.camera.location = (0, 0, 6)
    sc.render.resolution_x, sc.render.resolution_y = scene["size"]
    sc.render.resolution_percentage = 100
    sc.view_settings.view_transform = "Standard"
    sc.render.fps = 12
    sc.frame_start = 1
    sc.frame_end = len(spec["blink"])
    sc.frame_set(1)
    bpy.ops.wm.save_as_mainfile(filepath=str(root / "eyes.blend"))


if __name__ == "__main__":
    create(Path(sys.argv[sys.argv.index("--") + 1]))
