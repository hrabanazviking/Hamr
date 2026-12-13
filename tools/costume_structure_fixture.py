"""Independent shape probes for a detached sleeve, shaped bodice and raised lapel.

Run with python tools/costume_structure_fixture.py NEW_DIRECTORY. No external assets.
"""

import hashlib
import json
import math
import runpy
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# Each row is sampled along the authored arc in X/Z millimetres, bottom to top.
PIECES = [
    (
        "proxy",
        "proxy",
        "skin",
        "center",
        0,
        0,
        15,
        "#bc866e",
        [
            [(-290, -300), (-120, -300), (0, -300), (120, -300), (290, -300)],
            [(-310, 160), (-145, 160), (0, 160), (145, 160), (310, 160)],
            [(-290, 218), (-95, 280), (0, 310), (95, 280), (290, 218)],
        ],
    ),
    (
        "foundation",
        "bodice",
        "fabric",
        "bilateral",
        1,
        -36,
        4,
        "#346b7a",
        [
            [(-174, -306), (-86, -307), (0, -316), (86, -307), (174, -306)],
            [(-133, -145), (-65, -145), (0, -145), (65, -145), (133, -145)],
            [(-185, 72), (-98, 85), (0, 79), (95, 76), (175, 72)],
            [(-145, 170), (-92, 236), (0, 126), (92, 226), (142, 164)],
        ],
    ),
    (
        "sleeve_l",
        "detached_sleeve",
        "fabric",
        "left",
        1,
        -41,
        4,
        "#4e8595",
        [
            [(195, -264), (262, -288), (342, -235)],
            [(210, -12), (267, -27), (314, -19)],
            [(194, 116), (260, 90), (316, 115)],
        ],
    ),
    (
        "sleeve_r",
        "detached_sleeve",
        "fabric",
        "right",
        1,
        -41,
        4,
        "#4e8595",
        [
            [(-326, -218), (-265, -251), (-196, -258)],
            [(-312, -12), (-265, -28), (-204, -16)],
            [(-312, 130), (-255, 98), (-196, 120)],
        ],
    ),
    (
        "facing",
        "collar",
        "leather",
        "bilateral",
        2,
        -64,
        5,
        "#993b3a",
        [
            [(-160, 110), (-94, 128), (0, -5), (80, 111), (149, 102)],
            [(-157, 146), (-89, 176), (0, 54), (87, 165), (144, 135)],
            [(-144, 190), (-92, 246), (0, 109), (91, 234), (133, 185)],
        ],
    ),
    (
        "sash",
        "waistband",
        "fabric",
        "bilateral",
        2,
        -56,
        5,
        "#263145",
        [[(-148, -168), (0, -175), (146, -148)], [(-155, -103), (0, -102), (150, -86)]],
    ),
    (
        "pin",
        "pin",
        "metal",
        "center",
        3,
        -84,
        6,
        "#eac177",
        [[(-7, 30), (7, 30)], [(-28, 58), (28, 58)], [(-6, 91), (6, 91)]],
    ),
]


def chart(root):
    import numpy as np
    from PIL import Image, ImageColor

    root.mkdir(parents=True)
    data = dict(
        version="astrally.costume/1",
        producer="Astra",
        provenance="Authored physical diagram, millimetres, no character source. Test only.",
        poses=[1, 5, 9],
        parts=[],
        views=[],
    )
    for i, (name, style, finish, side, layer, depth, _thickness, _color, rows) in enumerate(
        PIECES, 1
    ):
        x, z = rows[0][0]
        data["parts"].append(
            dict(
                id=name,
                label=i * 20,
                category="body" if not layer else "accessory" if style == "pin" else "garment",
                subtype=style,
                side=side,
                layer=layer,
                material=name + ".mat",
                finish=finish,
                count=1,
                objects=[name],
                binding="rigid" if style == "pin" else "soft",
                anchors={
                    name: dict(object="Rest", vertex=0, offset_m=[x / 1000, depth / 1000, z / 1000])
                },
                construction=dict(
                    boundaries=0, rationale="One continuous thickened facing with a closed edge"
                ),
                intent="Maintain the diagram outline, negative space and exposed edges",
                max_dimension=0.035,
                min_iou=0.93,
            )
        )
    for role, frame, shift in [("fit", 1, 0), ("holdout", 9, 50)]:

        def coord(x, z, shift=shift):
            return [(x + shift) / 2 + 192, 192 - z / 2]

        labels = np.zeros((384, 384), dtype=np.uint8)
        ref = np.full((384, 384, 3), 238, dtype=np.uint8)
        y, x = np.mgrid[:384, :384] + 0.5
        obs = {}
        for p, (_, _, _, _, _, _, _, color, rows) in zip(data["parts"], PIECES, strict=True):
            outline = (
                rows[0]
                + [q[-1] for q in rows[1:-1]]
                + rows[-1][::-1]
                + [q[0] for q in rows[-2:0:-1]]
            )
            inside = np.zeros_like(labels, dtype=bool)
            for j, pt in enumerate(outline):
                a, b = coord(*outline[j - 1])
                c, d = coord(*pt)
                if b != d:
                    inside ^= ((b > y) != (d > y)) & (x < (c - a) * (y - b) / (d - b) + a)
            labels[inside] = p["label"]
            ref[inside] = ImageColor.getrgb(color)
            obs[p["id"]] = dict(
                state="observed",
                note="Front outline of a distinct panel",
                landmarks=[
                    dict(object=p["id"], feature="panel start", vertex=0, xy=coord(*rows[0][0]))
                ],
            )

        def emit(array, title, role=role):
            path = root / (role + "-" + title + ".png")
            Image.fromarray(array).save(path)
            return dict(path=path.name, sha256=hashlib.sha256(path.read_bytes()).hexdigest())

        def mark(key, owner, x, z, coord=coord, **kw):
            i, j = coord(x, z)
            return dict(id=key, owner=owner, x=int(i), y=int(j), **kw)

        data["views"].append(
            dict(
                id=role,
                role=role,
                frame=frame,
                image=emit(ref, "ref"),
                mask=emit(labels, "ids"),
                observations=obs,
                camera=dict(
                    object="Front",
                    position_m=[0, -2, 0],
                    rotation_xyz_deg=[90, 0, 0],
                    projection="ortho",
                    width_m=0.768,
                    calibration="2 mm per pixel, wearer left positive X",
                ),
                sections=[
                    mark("open_l", "proxy", 236, 160, absent=["sleeve_l", "foundation", "facing"]),
                    mark("open_r", "proxy", -235, 160, absent=["sleeve_r", "foundation", "facing"]),
                    mark(
                        "lapel",
                        "facing",
                        70,
                        145,
                        under="foundation",
                        min_relief_mm=20,
                        min_thickness_mm=4,
                    ),
                    mark(
                        "fastening",
                        "pin",
                        0,
                        58,
                        under="facing",
                        min_relief_mm=10,
                        min_thickness_mm=5,
                    ),
                    mark(
                        "belt",
                        "sash",
                        34,
                        -130,
                        under="foundation",
                        min_relief_mm=15,
                        min_thickness_mm=4,
                    ),
                ],
            )
        )
    (root / "brief.json").write_text(json.dumps(data, indent=2))


def scene(root):
    import bpy

    api = runpy.run_path(str(ROOT / "src/hamr/costume/craft.py"))
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.world = bpy.data.worlds.new("studio")
    sc.world.color = (0.3, 0.3, 0.3)
    bpy.ops.object.camera_add(location=(0, -2, 0), rotation=(math.pi / 2, 0, 0))
    cam = sc.camera = bpy.context.object
    cam.name = "Front"
    cam.data.type = "ORTHO"
    cam.data.ortho_scale = 0.768
    cam.data.sensor_fit = "HORIZONTAL"
    bpy.ops.object.light_add(type="AREA", location=(-0.5, -1, 0.8))
    light = bpy.context.object
    light.rotation_euler = (-light.location).to_track_quat("-Z", "Y").to_euler()
    light.data.energy = 45
    light.data.size = 0.46
    bpy.ops.object.empty_add()
    driver = bpy.context.object
    driver.name = "Rest"
    for name, _, finish, _, _, depth, thickness, color, rows in PIECES:
        mat = api["material"](
            name + ".mat",
            finish,
            tuple((int(color[k : k + 2], 16) / 255) ** 2.2 for k in (1, 3, 5)),
        )
        shape = [
            [
                (
                    x / 1000,
                    (depth + 3 * math.sin(math.pi * i / (len(row) - 1)) * (1 if j else 0)) / 1000,
                    z / 1000,
                )
                for i, (x, z) in enumerate(row)
            ]
            for j, row in enumerate(rows)
        ]
        obj = api["loft"](name, name, shape, mat)
        api["layer"](obj, thickness)
        obj.modifiers[0].offset = -1
        api["mount"](obj, driver)
    for frame, shift, turn in [(1, 0, 0), (5, 0.018, 0.33), (9, 0.05, 0)]:
        driver.rotation_euler.z = turn
        driver.location.x = shift
        driver.keyframe_insert("location", frame=frame)
        driver.keyframe_insert("rotation_euler", frame=frame)
    sc.frame_set(1)

    def save(stem):
        bpy.ops.wm.save_as_mainfile(
            filepath=str(root / (stem + ".blend")), copy=True, compress=True
        )

    save("design")
    facing = sc.objects["facing"]
    # Compress camera depth about the anchor without changing any front projection.
    facing.scale.y = 0.04
    facing.location.y = -0.064 * (1 - facing.scale.y)
    save("paper")
    facing.scale.y = 1.0
    facing.location.y = 0.019
    save("flat")
    facing.location.y = 0.028
    save("collision")
    facing.location.y = 0
    sleeve = sc.objects["sleeve_l"]
    for v in list(sleeve.data.vertices)[-3:]:
        v.co.z += 0.11
    save("filled")
    for v in list(sleeve.data.vertices)[-3:]:
        v.co.z -= 0.11
    sleeve.modifiers[0].show_viewport = False
    sleeve.modifiers[0].show_render = False
    save("sheet")
    sleeve.modifiers[0].show_viewport = True
    sleeve.modifiers[0].show_render = True
    for frame, shift in [(1, 0), (5, 0), (9, 0.045)]:
        cam.data.shift_x = shift
        cam.data.keyframe_insert("shift_x", frame=frame)
    save("changed-lens")


if __name__ == "__main__":
    target = Path(sys.argv[-1]).resolve()
    if "--" in sys.argv:
        scene(target)
    else:
        chart(target)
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
                str(target),
            ],
            timeout=60,
            check=True,
        )
