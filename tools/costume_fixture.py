"""Local analytic regression fixtures, separate from the subject-independent CLI.

Run with python tools/costume_fixture.py NEW_DIRECTORY. Never feed these
illustrations to the production proof for a real character.
"""

import hashlib
import json
import math
import runpy
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
CRAFT = HERE / "src/hamr/costume/craft.py"


def part(owner, kind, sub, finish, layer, side, boxes, **extra):
    return dict(
        id=owner,
        category=kind,
        subtype=sub,
        finish=finish,
        layer=layer,
        side=side,
        boxes=boxes,
        **extra,
    )


# The flat chart dimensions and seam contracts are authored before scene generation.
def design(second):
    parts = [
        part(
            "torso", "body", "proxy", "skin", 0, "center", dict(proxy=[-280, 280, -395, 395, 0, 40])
        )
    ]
    if not second:
        parts.extend(
            [
                part(
                    "waistcoat",
                    "garment",
                    "panel",
                    "fabric",
                    1,
                    "bilateral",
                    dict(west=[-260, -0.2, -300, 300, -50, 4], east=[0.2, 260, -300, 300, -50, 4]),
                ),
                part(
                    "flap",
                    "plate",
                    "trim",
                    "leather",
                    2,
                    "left",
                    dict(tab=[40, 230, 60, 215, -75, 8]),
                ),
                part(
                    "buttons",
                    "ornament",
                    "stud",
                    "metal",
                    3,
                    "left",
                    dict(upper=[110, 155, 155, 195, -100, 12], lower=[110, 155, 80, 120, -100, 12]),
                ),
            ]
        )
    else:
        parts.extend(
            [
                part(
                    "band",
                    "strap",
                    "belt",
                    "leather",
                    1,
                    "center",
                    dict(band=[-255, 255, -90, 35, -60, 8]),
                ),
                part(
                    "keeper",
                    "buckle",
                    "clasp",
                    "metal",
                    2,
                    "right",
                    dict(clasp=[-220, -120, -115, 60, -80, 12]),
                ),
                part(
                    "glass",
                    "accessory",
                    "jewel",
                    "gem",
                    3,
                    "right",
                    dict(facet=[-190, -140, -65, -5, -100, 10]),
                ),
                part(
                    "wrist",
                    "glove",
                    "cuff",
                    "fabric",
                    1,
                    "left",
                    dict(cuff=[105, 225, 140, 285, -75, 80]),
                ),
            ]
        )
    for i, p in enumerate(parts, 1):
        p.update(
            label=20 * i,
            count=len(p["boxes"]),
            objects=list(p["boxes"]),
            material=p["id"] + ".finish",
            intent=f"Retain the specified {p['subtype']} and construction boundaries",
            binding="soft" if p["category"] in ("body", "garment", "glove") else "rigid",
            repeat_mm=20,
            min_iou=0.84,
            max_edge=0.06,
            max_dimension=0.08,
            max_landmark=0.015,
        )
    return parts


def point(name, box):
    x, xmax, z, zmax, y, t = box
    if name == "cuff":
        return [xmax, y, z]
    if name == "band":
        return [x, y - t / 2, z]
    return [x, y - t / 2, z]


def pattern(pid, width):
    return dict(
        id=pid,
        part="waistcoat",
        grain=[0, 1],
        allowance_mm=8,
        edges=[
            dict(
                start=pt,
                treatment="sewn" if i == (1 if pid == "west" else 3) else "hem",
                handles=[[width / 2, -5]] if i == 0 else [],
            )
            for i, pt in enumerate([[0, 0], [width, 0], [width, 600], [0, 600]])
        ],
    )


def write(folder, second):
    from PIL import Image, ImageDraw

    folder.mkdir(parents=True)
    parts = design(second)
    data = dict(
        version="astrally.costume/1",
        producer="Astra",
        provenance="Original analytic regression chart, poses drawn from dimensions",
        poses=[1, 5, 9],
        views=[],
        parts=[],
        overall_iou=0.974,
    )
    if not second:
        data["panels"] = [pattern(n, 259.8) for n in ("west", "east")]
        data["seams"] = [
            dict(
                id="front_join",
                a=dict(panel="west", edge=1, object="west", vertices=[1, 2]),
                b=dict(panel="east", edge=3, object="east", vertices=[3, 0]),
                orientation="opposed",
                gap_mm=1,
            )
        ]
    for p in parts:
        item = {k: v for k, v in p.items() if k != "boxes"}
        item["anchors"] = {
            n: dict(object="Carrier", vertex=0, offset_m=[v / 1000 for v in point(n, b)])
            for n, b in p["boxes"].items()
        }
        data["parts"].append(item)
    for frame, shift, role in [(1, 0, "fit"), (9, 50, "holdout")]:
        mask = Image.new("L", (192, 192))
        ref = Image.new("RGB", mask.size, "#e6e6e8")

        def pixel(x, z, shift=shift):
            return [96 + (x + shift) / 5, 96 - z / 5]

        obs = {}
        for p in parts:
            marks = []
            for n, b in p["boxes"].items():
                x, xmax, z, zmax, y, t = b
                rect = [round(v) for v in (*pixel(x, zmax), *pixel(xmax, z))]
                rect[-1] -= 1
                rect[-2] -= 1
                ImageDraw.Draw(mask).rectangle(rect, fill=p["label"])
                ImageDraw.Draw(ref).rectangle(
                    rect,
                    fill=["#a48169", "#236268", "#926347", "#f3c84b", "#6b9cad"][
                        p["label"] // 20 - 1
                    ],
                )
                u, _, v = point(n, b)
                marks.append(dict(object=n, vertex=0, feature="lower corner", xy=pixel(u, v)))
            obs[p["id"]] = dict(
                state="observed", note="Chart surface visible in front elevation", landmarks=marks
            )

        def save(image, name, role=role):
            path = folder / (role + "-" + name + ".png")
            image.save(path)
            return dict(path=path.name, sha256=hashlib.sha256(path.read_bytes()).hexdigest())

        a, b, x, z = ("glass", "keeper", -165, -35) if second else ("buttons", "flap", 130, 175)
        i, j = pixel(x, z)
        data["views"].append(
            dict(
                id=role,
                frame=frame,
                role=role,
                image=save(ref, "ref"),
                mask=save(mask, "labels"),
                camera=dict(
                    object="Front",
                    projection="ortho",
                    position_m=[0, -2, 0],
                    rotation_xyz_deg=[90, 0, 0],
                    width_m=0.96,
                    calibration="Chart plane 5 mm per pixel, +xmax is wearer left",
                ),
                observations=obs,
                crossings=[dict(front=a, back=b, x=int(i), y=int(j))],
            )
        )
    (folder / "brief.json").write_text(json.dumps(data, indent=2))


def scene(folder, second):
    import bpy

    api = runpy.run_path(str(CRAFT))
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.world = bpy.data.worlds.new("World")
    sc.world.color = (0.22, 0.22, 0.22)
    bpy.ops.object.camera_add(location=(0, -2, 0), rotation=(math.pi / 2, 0, 0))
    cam = sc.camera = bpy.context.object
    cam.name = "Front"
    cam.data.type = "ORTHO"
    cam.data.ortho_scale = 0.96
    cam.data.sensor_fit = "HORIZONTAL"
    bpy.ops.object.light_add(type="AREA", location=(0, -1, 1), rotation=(math.pi / 4, 0, 0))
    bpy.context.object.data.energy = 60
    bpy.context.object.data.shape = "DISK"
    bpy.context.object.data.size = 1.2
    bpy.ops.object.empty_add(type="PLAIN_AXES")
    socket = bpy.context.object
    socket.name = "Carrier"
    for p in design(second):
        mat = api["material"](
            p["material"],
            p["finish"],
            [
                (0.5, 0.28, 0.16),
                (0.025, 0.16, 0.17),
                (0.35, 0.16, 0.06),
                (0.92, 0.52, 0.1),
                (0.11, 0.35, 0.51),
            ][p["label"] // 20 - 1],
        )
        for name, box in p["boxes"].items():
            x, xmax, z, zmax, y, t = [v / 1000 for v in box]
            if name == "band":
                ring = [(z, t / 2), (zmax, t / 2), (zmax, -t / 2), (z, -t / 2)]
                obj = api["sweep"](
                    name, p["id"], [(x, y, 0), (xmax, y, 0)], [ring, ring], mat, up=(0, 0, 1)
                )
            elif name == "cuff":
                ring = [
                    (0.06 * math.cos(i * math.pi / 12), 0.04 * math.sin(i * math.pi / 12))
                    for i in range(24)
                ]
                obj = api["sweep"](
                    name,
                    p["id"],
                    [((x + xmax) / 2, y, h) for h in (z, (z + zmax) / 2, zmax)],
                    [ring] * 3,
                    mat,
                    up=(1, 0, 0),
                )
            else:
                verts = [
                    (u, v, w)
                    for v in (y - t / 2, y + t / 2)
                    for u, w in ((x, z), (xmax, z), (xmax, zmax), (x, zmax))
                ]
                faces = [
                    (0, 1, 2, 3),
                    (7, 6, 5, 4),
                    (4, 5, 1, 0),
                    (5, 6, 2, 1),
                    (6, 7, 3, 2),
                    (7, 4, 0, 3),
                ]
                obj = api["mesh"](name, p["id"], verts, faces, mat)
            api["mount"](obj, socket)
    if not second:
        for p in json.loads((folder / "brief.json").read_text())["panels"]:
            api["panel"](p)
    if second:
        cuff = sc.objects["cuff"]
        key = api["folds"](cuff, (0, 0, 1), 86, 4, [0] * 24 + [1] * 24 + [0] * 24, [0] * 72)
        for frame, amount in [(1, 0), (5, 1), (9, 0)]:
            key.value = amount
            key.keyframe_insert("value", frame=frame)
    for frame, angle in [(1, 0), (5, 0.11), (9, 0)]:
        socket.rotation_euler.y = angle
        socket.keyframe_insert("rotation_euler", frame=frame)
    for frame, shift in [(1, 0), (9, 0.05)]:
        socket.location.x = shift
        socket.keyframe_insert("location", frame=frame)
    sc.frame_set(1)

    def save(stem):
        bpy.ops.wm.save_as_mainfile(
            filepath=str(folder / (stem + ".blend")), copy=True, compress=True
        )

    save("design")
    if not second:
        o = sc.objects["upper"]
        o.hide_render = True
        save("omitted")
        o.hide_render = False
        o.location.x = -0.26
        save("swapped")
        o.location.x = 0
        o.location.y = 0.05
        save("penetrated")
        o.location.y = 0
        sc.objects["west"].location.x = -0.015
        save("split")
        sc.objects["west"].location.x = 0
        sc.objects["east"].location.y = 0.033
        save("skin")
        sc.objects["east"].location.y = 0
        o.location.y = 0.0375
        save("behind")
        o.location.y = 0
        cam.data.shift_x = 0.05
        save("camera")
        cam.data.shift_x = 0
        for frame, x in [(1, 1), (5, 1.2), (9, 1)]:
            o.scale.x = x
            o.keyframe_insert("scale", frame=frame)
        save("distorted")
        o.animation_data_clear()
        o.scale.x = 1
        for frame, missing in [(1, False), (5, True), (9, False)]:
            o.hide_render = missing
            o.keyframe_insert("hide_render", frame=frame)
        save("vanish")


if __name__ == "__main__":
    if "--" in sys.argv:
        base = Path(sys.argv[-1])
        scene(base / "vest", False)
        scene(base / "belt", True)
    else:
        base = Path(sys.argv[1]).resolve()
        write(base / "vest", False)
        write(base / "belt", True)
        subprocess.run(
            [
                "blender",
                "-b",
                "--factory-startup",
                "--disable-autoexec",
                "-t",
                "2",
                "--python-exit-code",
                "1",
                "-P",
                str(Path(__file__).resolve()),
                "--",
                str(base),
            ],
            timeout=60,
            check=True,
        )
