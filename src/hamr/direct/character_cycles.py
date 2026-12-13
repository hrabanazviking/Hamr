"""Read only frozen world-space triangles. No rig evaluation or viewport rendering here."""

import json
import struct
import sys
import time
from pathlib import Path

import bpy as b
import numpy as np
from mathutils import Matrix


def material():
    m = b.data.materials.new("Common linear display")
    m.use_nodes = True
    m.cycles.emission_sampling = "NONE"
    tree = m.node_tree
    tree.nodes.clear()

    def node(name):
        return tree.nodes.new("ShaderNode" + name)

    def attr(name):
        u = node("Attribute")
        u.attribute_name = name
        return u

    link = tree.links.new
    normal = node("VectorMath")
    normal.operation = "NORMALIZE"
    link(attr("FieldN").outputs["Vector"], normal.inputs[0])
    dot = node("VectorMath")
    dot.operation = "DOT_PRODUCT"
    link(normal.outputs[0], dot.inputs[0])
    dot.inputs[1].default_value = (-0.36, -0.8, 0.48)
    factor = node("Math")
    factor.operation = "MULTIPLY_ADD"
    link(dot.outputs["Value"], factor.inputs[0])
    factor.inputs[1].default_value = 0.34
    factor.inputs[2].default_value = 0.74
    light = node("Emission")
    link(attr("Albedo").outputs["Color"], light.inputs["Color"])
    link(factor.outputs[0], light.inputs["Strength"])
    link(light.outputs[0], node("OutputMaterial").inputs["Surface"])
    return m


def main(base):
    dest = base / "cycles"
    job = json.loads((base / "geometry.json").read_text())
    b.ops.wm.read_factory_settings(use_empty=True)
    p = b.context.preferences.addons["cycles"].preferences
    p.compute_device_type = "METAL"
    p.refresh_devices()
    for x in p.devices:
        x.use = x.type == "METAL"
    devices = [x.name for x in p.devices if x.use and x.type == "METAL"]
    if not devices:
        raise ValueError("No Metal device for Cycles")
    s = b.context.scene
    s.render.engine = "CYCLES"
    s.cycles.device = "GPU"
    s.cycles.use_denoising = False
    s.cycles.max_bounces = 0
    s.cycles.use_adaptive_sampling = False
    s.cycles.seed = 19
    s.cycles.use_animated_seed = False
    s.cycles.pixel_filter_type = "BOX"
    s.render.use_persistent_data = True
    s.render.resolution_percentage = 100
    s.render.dither_intensity = 0
    s.render.image_settings.file_format = "PNG"
    s.render.image_settings.color_mode = "RGB"
    s.view_settings.view_transform = "Standard"
    s.view_settings.look = "None"
    s.world = b.data.worlds.new("Background")
    s.world.use_nodes = True
    bg = s.world.node_tree.nodes.get("Background")
    s.camera = b.data.objects.new("Registered", b.data.cameras.new("Registered"))
    s.collection.objects.link(s.camera)
    cam = s.camera
    cam.data.type = "ORTHO"
    cam.data.sensor_fit = "HORIZONTAL"
    cam.data.clip_start = 0.1
    cam.data.clip_end = 8
    palette = job["palette"]
    m = material()
    # Slots preserve source assignment. Albedo, normal and ID vary per triangle corner.
    slots = [m.copy() for _ in palette]
    for mat, name in zip(slots, palette, strict=True):
        mat.name = name
    result = []
    old = None
    for i, row in enumerate(job["frames"]):
        then = time.monotonic()
        with (base / f"{i:03}.bin").open("rb") as f:
            w, h, n, t = struct.unpack("<4I", f.read(16))
            clip = np.fromfile(f, "<f4", 16).reshape(4, 4)
            positions = np.fromfile(f, "<f4", n * 3)
            triangles = np.fromfile(f, "<u4", 4 * t).reshape(t, 4)
            normals = np.fromfile(f, "<f4", 12 * t).reshape(-1, 4)[:, :3].copy()
            colors = np.fromfile(f, "<f4", 12 * t)
            if f.read(1) or not np.allclose(clip, row["clip"]):
                raise ValueError("frame contract")
        view = row["shot"]
        cam.matrix_world = Matrix(row["camera"])
        cam.data.ortho_scale = view["span"]
        s.render.resolution_x = w
        s.render.resolution_y = h
        b.context.view_layer.update()
        actual = (
            cam.calc_matrix_camera(b.context.evaluated_depsgraph_get(), x=w, y=h)
            @ cam.matrix_world.inverted()
        )
        check = np.array(actual)
        check[2] = (check[2] + check[3]) * 0.5
        if not np.allclose(check, clip, atol=2e-5):
            raise ValueError("camera mismatch")
        if old is not None:
            obj, me = old
            b.data.objects.remove(obj, do_unlink=True)
            b.data.meshes.remove(me)
        me = b.data.meshes.new("World")
        me.vertices.add(n)
        me.vertices.foreach_set("co", positions)
        me.loops.add(3 * t)
        me.loops.foreach_set("vertex_index", triangles[:, :3].astype(np.int32).ravel())
        me.polygons.add(t)
        me.polygons.foreach_set("loop_start", np.arange(0, t * 3, 3, dtype=np.int32))
        for slot in slots:
            me.materials.append(slot)
        me.polygons.foreach_set("material_index", triangles[:, 3].astype(np.int32))
        me.attributes.new("FieldN", "FLOAT_VECTOR", "CORNER").data.foreach_set(
            "vector", normals.ravel()
        )
        me.color_attributes.new("Albedo", "FLOAT_COLOR", "CORNER").data.foreach_set("color", colors)
        me.update(calc_edges=True)
        obj = b.data.objects.new("Evaluated", me)
        s.collection.objects.link(obj)
        old = obj, me

        def draw(ids, triangles=triangles, me=me, i=i):
            if ids:
                values = ((triangles[:, 3].astype(np.float32) + 32) / 255 + 0.055) / 1.055
                values = np.repeat(values**2.4, 3)
                rgba = np.column_stack([values, values, values, np.ones_like(values)])
                me.color_attributes["Albedo"].data.foreach_set("color", rgba.ravel())
                for mat in slots:
                    tree = mat.node_tree
                    sock = next(u for u in tree.nodes if u.type == "EMISSION").inputs["Strength"]
                    tree.links.remove(sock.links[0])
                    sock.default_value = 1
                me.update()
            s.cycles.samples = 1 if ids else 4
            bg.inputs[0].default_value = (0, 0, 0, 1) if ids else (0.043, 0.032, 0.088, 1)
            s.render.filepath = str(dest / (f"{i:03}" + ("-id" if ids else "") + ".png"))
            b.ops.render.render(write_still=True)
            if ids:
                for mat in slots:
                    tree = mat.node_tree
                    tree.links.new(
                        next(u for u in tree.nodes if u.type == "MATH").outputs[0],
                        next(u for u in tree.nodes if u.type == "EMISSION").inputs["Strength"],
                    )

        before = time.monotonic()
        draw(False)
        after = time.monotonic()
        if view["ids"]:
            draw(True)
        result.append(
            dict(
                index=i,
                status="completed",
                seconds=after - before,
                load_s=before - then,
                mask_s=time.monotonic() - after,
                frame=view["frame"],
                projection_max=float(abs(check - clip).max()),
            )
        )
        print("COMPLETE", i, result[-1], flush=True)
    (dest / "proof.json").write_text(
        json.dumps(
            dict(
                engine="cycles",
                device=devices,
                backend=p.compute_device_type,
                frames=result,
                version=b.app.version_string,
            )
        )
    )


if __name__ == "__main__":
    main(Path(sys.argv[-1]))
