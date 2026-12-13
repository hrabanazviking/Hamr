"""Blender-side Nocturne builder, saved-scene reopen audit and locked captures."""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path
from typing import Any

import bmesh  # type: ignore[import-not-found]
import bpy  # type: ignore[import-not-found]
from mathutils import Vector  # type: ignore[import-not-found]

SCENE = bpy.context.scene
ANCHORS = ("Casket.Body", "Casket.Lid", "Casket.Boss")


def look(
    camera: Any, eye: list[float], aim: list[float], *, lens: float = 50, scale: float = 0
) -> dict[str, Any]:
    camera.location = eye
    camera.rotation_euler = (Vector(aim) - camera.location).to_track_quat("-Z", "Y").to_euler()
    camera.data.type = "ORTHO" if scale else "PERSP"
    camera.data.sensor_width = 36
    camera.data.lens = lens
    if scale:
        camera.data.ortho_scale = scale
    bpy.context.view_layer.update()
    axis = camera.matrix_world.to_quaternion() @ Vector((0, 0, -1))
    expected = (Vector(aim) - Vector(eye)).normalized()
    if (axis - expected).length > 1e-5 or (
        camera.matrix_world.translation - Vector(eye)
    ).length > 1e-5:
        raise ValueError("Camera drift")
    return {
        "eye": list(camera.matrix_world.translation),
        "axis": list(axis),
        "matrix": [list(row) for row in camera.matrix_world],
        "scale": camera.data.ortho_scale if scale else 0,
        "lens": camera.data.lens,
    }


def settings(size: int, spp: int) -> None:
    s = SCENE
    s.render.engine = "CYCLES"
    s.cycles.device = "CPU"
    s.cycles.samples = spp
    s.cycles.use_adaptive_sampling = False
    s.cycles.use_animated_seed = False
    s.cycles.use_denoising = True
    s.cycles.seed = 17
    s.cycles.max_bounces = 6
    s.cycles.glossy_bounces = 3
    s.cycles.diffuse_bounces = 2
    s.cycles.sample_clamp_indirect = 4
    s.render.threads_mode = "FIXED"
    s.render.threads = 4
    s.render.use_persistent_data = True
    s.render.resolution_x = s.render.resolution_y = size
    s.render.resolution_percentage = 100
    s.render.image_settings.file_format = "PNG"
    s.render.image_settings.color_mode = "RGB"
    s.render.dither_intensity = 0
    s.view_settings.view_transform = "AgX"
    s.view_settings.look = "AgX - Medium High Contrast"
    s.view_settings.exposure = 0.0


def picture(path: Path) -> None:
    if path.exists():
        raise FileExistsError(path)
    SCENE.render.filepath = str(path.resolve())
    bpy.ops.render.render(write_still=True)


def build(folder: Path, brief: dict[str, Any], params: dict[str, Any]) -> None:
    from hamr.production import casket, studio

    bpy.ops.wm.read_factory_settings(use_empty=True)
    global SCENE
    SCENE = bpy.context.scene
    s = SCENE
    s.unit_settings.system = "METRIC"
    s.unit_settings.scale_length = 0.1
    pivot = casket.build(params)
    studio.build(params["finish"])
    bpy.ops.object.camera_add()
    s.camera = bpy.context.object
    look(s.camera, *brief["hero"][:2], lens=brief["hero"][2])
    s.frame_start, s.frame_end = 1, 60
    s.render.fps = 24
    pivot.rotation_mode = "XYZ"
    for f in range(1, 61):
        u = max(0.0, min(1.0, (f - 7) / 47))
        ease = u**3 * (10 + u * (-15 + 6 * u))
        pivot.rotation_euler.x = math.radians(-96 * ease)
        pivot.keyframe_insert(data_path="rotation_euler", index=0, frame=f)
    s.frame_set(1)
    settings(brief["render"]["still"], brief["render"]["still_spp"])
    s.render.filepath = "//preview-"
    dest = folder / "scene.blend"
    if dest.exists():
        raise FileExistsError(dest)
    bpy.ops.wm.save_as_mainfile(filepath=str(dest), compress=True)
    bpy.ops.wm.open_mainfile(filepath=str(dest), load_ui=False, use_scripts=False)
    SCENE = bpy.context.scene


def geometry() -> dict[str, Any]:
    """Evaluate the three source solids and rigid lid motion after reopening the blend."""
    s = SCENE
    s.frame_set(1)
    solids = {}
    lid = []
    for name in ANCHORS:
        obj = s.objects[name].evaluated_get(bpy.context.evaluated_depsgraph_get())
        bm = bmesh.new()
        bm.from_mesh(obj.data)
        coords = [obj.matrix_world @ v.co for v in bm.verts]
        if name == "Casket.Lid":
            inv = obj.matrix_world.inverted()
            lid = [inv @ p for p in coords]
        solids[name] = dict(
            width=max(p.x for p in coords) - min(p.x for p in coords),
            low=min(p.z for p in coords),
            high=max(p.z for p in coords),
            vertices=len(coords),
            faces=len(bm.faces),
            bad_edges=sum(not e.is_manifold for e in bm.edges),
            degenerate=sum(f.calc_area() < 1e-12 for f in bm.faces),
            flipped=sum(e.is_manifold and not e.is_contiguous for e in bm.edges),
        )
        bm.free()
    times = []
    pivot = s.objects["Casket.Pivot"]
    cap = s.objects["Casket.Lid"]
    start = pivot.matrix_world.inverted() @ cap.matrix_world
    for f in range(1, 61):
        s.frame_set(f)
        relative = pivot.matrix_world.inverted() @ cap.matrix_world
        times.append(
            dict(
                frame=f,
                angle=-math.degrees(pivot.rotation_euler.x),
                pivot=list(pivot.matrix_world.translation),
                drift=max(
                    abs(a - b)
                    for row, col in zip(start, relative, strict=True)
                    for a, b in zip(row, col, strict=True)
                ),
                clearance=min((cap.matrix_world @ v).z for v in lid)
                - solids["Casket.Body"]["high"],
            )
        )
    return {
        "solids": solids,
        "poses": times,
        "objects": len(s.objects),
        "version": bpy.app.version_string,
    }


def flat_pass(folder: Path, brief: dict[str, Any]) -> dict[str, Any]:
    """Render the structural solids only. Decorative parts remain visible in beauty views."""
    s = SCENE
    s.frame_set(1)
    settings(brief["resolution"], 1)
    s.cycles.use_denoising = False
    s.cycles.pixel_filter_type = "BOX"
    s.render.film_transparent = True
    s.view_settings.look = "None"
    s.view_settings.view_transform = "Standard"
    for obj in s.objects:
        if obj.name in ANCHORS:
            index = ANCHORS.index(obj.name)
            mat = bpy.data.materials.new("Technical")
            mat.use_nodes = True
            nodes = mat.node_tree.nodes
            emit = nodes.new("ShaderNodeEmission")
            emit.inputs["Color"].default_value = (*[float(i == index) for i in range(3)], 1)
            mat.node_tree.links.new(emit.outputs[0], nodes["Material Output"].inputs["Surface"])
            obj.data.materials.clear()
            obj.data.materials.append(mat)
        elif obj != s.camera:
            obj.hide_render = True
    registered = {}
    for name, cam in brief["views"].items():
        registered[name] = look(s.camera, cam["eye"], cam["aim"], scale=cam["scale"])
        picture(folder / f"{name}-pass.png")
    return registered


def main() -> None:
    mode, src, dst = sys.argv[sys.argv.index("--") + 1 :]
    folder = Path(dst)
    brief = json.loads((folder.parent / "brief.json").read_text())
    cfg = brief["render"]
    if mode == "build":
        build(folder, brief, json.loads(Path(src).read_text())["params"])
        audit = geometry()
        audit["beauty"] = {}
        settings(cfg["view"], cfg["view_spp"])
        for name, (eye, aim, lens, frame) in brief["beauty"].items():
            SCENE.frame_set(frame)
            audit["beauty"][name] = look(SCENE.camera, eye, aim, lens=lens)
            picture(folder / f"{name}.png")
        audit["views"] = flat_pass(folder, brief)
        with (folder / "audit.json").open("x") as file:
            json.dump(audit, file, allow_nan=False, indent=2)
    elif mode == "finish":
        eye, aim, lens = brief["hero"]
        settings(cfg["still"], cfg["still_spp"])
        for name in ("closed", "open"):
            pos, focus, mm, frame = brief["beauty"][name]
            SCENE.frame_set(frame)
            look(SCENE.camera, pos, focus, lens=mm)
            picture(folder / f"{name}.png")
        settings(cfg["movie"], cfg["movie_spp"])
        look(SCENE.camera, eye, aim, lens=lens)
        for frame in range(1, 61):
            SCENE.frame_set(frame)
            picture(folder / f"f{frame:03d}.png")
    else:
        raise ValueError("Unknown capture mode")


if __name__ == "__main__":
    main()
