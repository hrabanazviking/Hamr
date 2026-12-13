"""Blender-only worker. Trusted self-contained scenes, active camera, no automation."""

import json
import math
import sys
import time
from pathlib import Path

import bpy
from mathutils import Matrix

root = Path(sys.argv[-1])
target = root / "blender"
job = json.loads((root / "job.json").read_text())["recipe"]
src = job["source"]
scene = bpy.context.scene
if bpy.data.libraries or any(
    image.source != "GENERATED" and image.filepath and not image.packed_file
    for image in bpy.data.images
):
    raise ValueError("Use a self-contained scene with packed images")
if (
    scene.render.use_multiview
    or (scene.sequence_editor and len(scene.sequence_editor.strips_all))
    or getattr(scene, "compositing_node_group", None)
):
    raise ValueError("Multiview, sequences and compositor graphs are not supported")
camera = scene.camera
if camera is None or camera.constraints or camera.parent or camera.animation_data:
    raise ValueError("Expected an unparented static camera")
if any(job["yaw"]) and camera.data.type != "ORTHO":
    raise ValueError("Nonzero yaw requires an orthographic camera")
if scene.render.use_border:
    raise ValueError("Cropped scenes are unsupported")
prefs = bpy.context.preferences.addons["cycles"].preferences
prefs.compute_device_type = "METAL"
prefs.refresh_devices()
for device in prefs.devices:
    device.use = device.type == "METAL"
names = [d.name for d in prefs.devices if d.use]
if not names:
    raise RuntimeError("Cycles has no Metal device")
scene.render.engine = "CYCLES"
scene.cycles.device = "GPU"
scene.cycles.samples = src["samples"]
scene.cycles.use_adaptive_sampling = False
scene.cycles.use_denoising = src["denoise"]
scene.cycles.denoising_use_gpu = False
scene.render.image_settings.file_format = "PNG"
scene.render.image_settings.color_mode = "RGB"
scene.render.image_settings.color_depth = "8"
scene.render.resolution_percentage = 100
scene.render.resolution_x = job["width"]
scene.render.resolution_y = job["height"]
scene.render.fps = job["fps"]
scene.render.fps_base = 1
scene.render.film_transparent = False
scene.render.use_compositing = False
scene.render.use_sequencer = False
scene.render.use_file_extension = True
if scene.render.pixel_aspect_x != scene.render.pixel_aspect_y:
    raise ValueError("Non-square pixels")
initial = camera.matrix_world.copy()
pivot = Matrix.Translation(job["pivot"])
up = initial.to_3x3().col[1].normalized()
rows = []
for index, angle in enumerate(job["yaw"]):
    start = time.monotonic()
    frame = src["first_frame"] + index
    scene.frame_set(frame)
    if scene.camera != camera:
        raise ValueError("Camera switching is unsupported")
    turn = Matrix.Rotation(-math.radians(angle), 4, up)
    camera.matrix_world = pivot @ turn @ pivot.inverted() @ initial
    scene.render.filepath = str(target / f"{index:03d}.png")
    if bpy.ops.render.render(write_still=True) != {"FINISHED"}:
        raise RuntimeError("Blender failed")
    rows.append(
        dict(
            index=index,
            frame=frame,
            yaw=angle,
            status="completed",
            seconds=time.monotonic() - start,
        )
    )
proof = dict(
    engine="cycles",
    backend="METAL",
    device=", ".join(names),
    frames=rows,
    samples=scene.cycles.samples,
    denoise=scene.cycles.use_denoising,
    blender=bpy.app.version_string,
    camera=camera.name,
    view=scene.view_settings.view_transform,
)
with (target / "proof.json").open("x") as file:
    json.dump(proof, file, indent=2)
