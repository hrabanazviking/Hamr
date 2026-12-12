"""Apply precomputed whole-prop translations to an open scene in memory."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import bpy  # type: ignore[import-not-found]
from mathutils import Vector  # type: ignore[import-not-found]


def _targets(scene: Any, targets: list[dict[str, str]]) -> dict[str, list[tuple[Any, Any]]]:
    """Group root objects once. Children inherit one and only one transformation."""
    registered: set[Any] = set()
    groups = {}
    for target in targets:
        name, kind = target["name"], target["kind"]
        if kind == "object":
            root = scene.objects.get(name)
            members = {root, *root.children_recursive} if root else set()
        else:
            collection = bpy.data.collections.get(name)
            members = set(collection.all_objects) if collection else set()
        if not members or any(o.name not in scene.objects for o in members):
            raise ValueError(f"Missing {kind} in active scene: {name}")
        if registered.intersection(members):
            raise ValueError(f"Overlapping targets: {name}")
        registered.update(members)
        if any(o.type in ("LIGHT", "CAMERA") for o in members):
            raise ValueError(f"Target includes a light or camera: {name}")
        for obj in members:
            if (
                obj.parent
                and obj.parent not in members
                or any(c not in members for c in obj.children)
            ):
                raise ValueError(f"Target splits a parent hierarchy: {name}")
            if obj.library or obj.constraints or obj.animation_data:
                raise ValueError(
                    f"Use a local static target without animation or constraints: {name}"
                )
        roots = sorted((obj for obj in members if obj.parent is None), key=lambda obj: obj.name)
        groups[target["id"]] = [(obj, obj.location.copy()) for obj in roots]
    return groups


def main() -> None:
    """Render a half-open slice to absolute frame files. Never save the input blend."""
    plan, folder = map(Path, sys.argv[sys.argv.index("--") + 1 :])
    packet = json.loads(plan.read_text())
    scene = bpy.context.scene
    if not scene.camera:
        raise ValueError("Expected an active camera in the supplied scene")
    groups = _targets(scene, packet["targets"])
    scale = scene.unit_settings.scale_length
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = packet["samples"]
    scene.cycles.use_animated_seed = False
    scene.cycles.use_adaptive_sampling = False
    scene.render.use_motion_blur = False
    scene.render.use_compositing = False
    scene.render.use_sequencer = False
    scene.render.use_border = False
    scene.render.use_persistent_data = True
    scene.render.threads_mode = "FIXED"
    scene.render.threads = 4
    scene.render.resolution_percentage = 100
    scene.render.resolution_x = packet["width"]
    scene.render.resolution_y = packet["height"]
    scene.render.fps = packet["fps"]
    scene.render.fps_base = 1
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.render.image_settings.color_depth = "8"
    scene.render.dither_intensity = 0
    for pose in packet["poses"]:
        frame = pose["frame"]
        scene.frame_set(frame + 1)
        for entity, roots in groups.items():
            translation = Vector(pose["offsets"][entity]) / scale
            for obj, base in roots:
                obj.location = base + translation
        scene.render.filepath = str(folder / f"frame-{frame:06d}.png")
        bpy.ops.render.render(write_still=True)


if __name__ == "__main__":
    main()
