"""Run after loading a saved Hamr portrait. See docs/CamelliaReview.md."""

import hashlib
import json
import math
import resource
import sys
import time
from pathlib import Path

import bpy
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
from portrait_views import wireframe  # noqa: E402


def neutral(scene, actor):
    """Isolate a grey, evaluated face in memory without editing the saved rig."""
    basis = actor.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
    excluded = {"Hair", "Camellia", "Trim"}
    verts = [v.co[:] for v in basis.vertices]
    polys = [
        tuple(p.vertices)
        for p in basis.polygons
        if basis.materials[p.material_index].name not in excluded
        and basis.materials[p.material_index].name != "Outfit"
    ]
    assert polys and len(polys) < len(basis.polygons)
    mesh = bpy.data.meshes.new("Clay check")
    mesh.from_pydata(verts, [], polys)
    mesh.polygons.foreach_set("use_smooth", [True] * len(polys))
    clay = bpy.data.objects.new("Clay check", mesh)
    clay.matrix_world = actor.matrix_world
    for ob in scene.objects:
        if ob.type in ("MESH", "CURVES", "CURVE"):
            ob.hide_render = True
    scene.collection.objects.link(clay)
    material = bpy.data.materials.new("Neutral")
    if bpy.app.version < (5, 0, 0):
        material.use_nodes = True
    shader = material.node_tree.nodes["Principled BSDF"]
    shader.inputs["Base Color"].default_value = (0.32, 0.32, 0.32, 1)
    shader.inputs["Roughness"].default_value = 0.82
    mesh.materials.append(material)
    scene.render.use_compositing = False


def main():
    args = sys.argv[sys.argv.index("--") + 1 :]
    dest = Path(args[0]).resolve()
    size = int(args[1]) if len(args) > 1 else 384
    samples = int(args[2]) if len(args) > 2 else 5
    requested = set(args[3:])
    dest.mkdir(exist_ok=True, parents=True)
    src = Path(bpy.data.filepath)
    assert src.is_file()
    sc = bpy.context.scene
    cam = sc.camera
    actor = next(o for o in sc.objects if o.type == "MESH" and o.data.name == "Portrait")
    unit = actor.parent.data.bones["head"].head_local.z
    # Hamr uses a head pivot at a fixed fraction of body height.
    scale = unit / (86 * 0.0168)
    sc.frame_set(sc.frame_start)
    cam.data.type = "ORTHO"
    sc.render.engine = "CYCLES"
    sc.cycles.device = "CPU"
    sc.cycles.samples = samples
    sc.cycles.use_denoising = True
    sc.cycles.denoising_use_gpu = False
    sc.cycles.use_adaptive_sampling = False
    sc.cycles.max_bounces = 1
    sc.cycles.use_light_tree = False
    sc.cycles.use_animated_seed = False
    sc.cycles.seed = 42
    sc.render.threads_mode = "FIXED"
    sc.render.threads = 2
    sc.render.compositor_device = "CPU"
    sc.render.resolution_percentage = 100
    sc.render.resolution_x = sc.render.resolution_y = size
    sc.render.image_settings.file_format = "PNG"
    start = time.monotonic()
    record = dict(
        filename=src.name,
        source_sha256=hashlib.sha256(src.read_bytes()).hexdigest(),
        actor=actor.name,
        engine=sc.render.engine,
        samples=samples,
        size=size,
        lights={lamp.name: [lamp.energy, list(lamp.color)] for lamp in bpy.data.lights},
        views={},
    )

    def shot(name, angle, center=(0, 0.098, 1.532), width=0.596):
        if requested and name not in requested:
            return
        path = dest / (name + ".png")
        if path.exists():
            raise FileExistsError(path)
        if time.monotonic() - start > 300:
            raise TimeoutError(name)
        if (
            sys.platform == "darwin"
            and resource.getrusage(resource.RUSAGE_SELF).ru_maxrss > 2400 * 1048576
        ):
            raise MemoryError(name)
        aim = scale * Vector(center)
        # Front is -Y. 090 shows the nose pointing right, 270 left.
        if angle is None:
            cam.location = aim + Vector((0, 0, 4))
            cam.rotation_euler = (0, 0, 0)
        else:
            r = math.radians(angle)
            cam.location = aim + Vector((-4 * math.sin(r), -4 * math.cos(r), 0))
            cam.rotation_euler = (aim - cam.location).to_track_quat("-Z", "Y").to_euler()
        cam.data.ortho_scale = width * scale
        bpy.context.view_layer.update()
        basis = cam.matrix_world.to_3x3()
        assert ((aim - cam.location).normalized() + basis.col[2]).length < 1.0e-5
        assert (basis.col[1] - Vector((0, 1, 0) if angle is None else (0, 0, 1))).length < 1.0e-5
        record["views"][name] = dict(
            angle=angle,
            scale=cam.data.ortho_scale,
            position=list(cam.location),
            aim=list(aim),
            camera_matrix=[list(row) for row in cam.matrix_world],
        )
        sc.render.filepath = str(path)
        if "FINISHED" not in bpy.ops.render.render(write_still=True) or not path.is_file():
            raise RuntimeError(name)

    for angle in range(0, 360, 45):
        shot(f"az{angle:03}", angle)
    shot("overhead", None)
    shot("roots", None, (0, 0, 1.53), 0.265)
    shot("eyes", 0, (0, 0, 1.553), 0.199)
    shot("temple", 45, (0, 0, 1.553), 0.249)
    shot("tie", 180, (0, 0.065, 1.454), 0.265)
    if not requested or "wire" in requested:
        sc.render.use_compositing = False
        wireframe(sc)
        shot("wire", 0, (0, 0, 1.545), 0.324)
        sc.view_layers[0].material_override = None
    if not requested or any(k.startswith("gray") for k in requested):
        neutral(sc, actor)
        for a in (0, 45, 90):
            shot(f"gray{a:03}", a, (0, 0, 1.548), 0.338)
    if requested and requested != set(record["views"]):
        raise ValueError(requested)
    assert len(record["views"]) == (len(requested) if requested else 17)
    record.update(
        seconds=time.monotonic() - start,
        rss_MiB=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1048576,
    )
    (dest / "cameras.json").write_text(json.dumps(record, indent=2))


if __name__ == "__main__":
    main()
