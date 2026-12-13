"""Generate editable binocular ink relief and pinned Astrally direct recipes."""

import json
import subprocess
from pathlib import Path

import numpy as np

from hamr.blender_bridge.runner import resolve_blender
from hamr.direct.astrmesh import write_pose
from hamr.direct.shot import Recipe
from hamr.movie.project import sha256

from .curves import COLORS, strips, template

HEIGHT = 2.0
SIZE = (1024, 512)


def components(model, blink, sign):
    # Keep the same topology through closure for editable relative shape keys.
    for order, (name, a, b) in enumerate(strips(model, blink, keep=True)):
        is_globe = name in ("white", "shadow", "rim", "iris", "pool", "light", "pupil", "glint")
        u, v = np.concatenate((a, b)).T
        x = sign * (0.31 + u)
        y = v - 0.5 * model["slope"] - 0.5 * (model["upper"][3] + model["lower"][3]) + 0.035
        z = 0.095 - 0.28 * (u - 0.5) ** 2 + 0.003 * order
        if blink == 1 and is_globe:
            z = z - 0.4
        yield name, np.column_stack((x, y, z))


def packet(pair, blink):
    positions = [np.array([[-3, -2, -0.15], [3, -2, -0.15], [-3, 2, -0.15], [3, 2, -0.15]])]
    faces = [[0, 2, 1, 18], [1, 2, 3, 18]]
    colors = ["base"] * 2
    groups = []
    start = 4
    for side, sign in (("left", 1), ("right", -1)):
        for name, points in components(pair[side], blink, sign):
            positions.append(points)
            n = len(points) // 2
            groups.append((side + "." + name, start, start + 2 * n))
            for i in range(start, start + n - 1):
                faces.extend(((i, i + n, i + 1, 4), (i + 1, i + n, i + 1 + n, 4)))
                colors.extend((name, name))
            start += 2 * n
    return np.vstack(positions), np.array(faces), colors, groups


def save(out, left, right, blinks, blend=False):
    out = out.resolve()
    if not 1 <= len(blinks) <= 48 or not all(0 <= n <= 1 for n in blinks):
        raise ValueError("expected 1 to 48 finite blink weights in [0,1]")
    ids = dict(left=left, right=right or left)
    pair = {side: template(code) for side, code in ids.items()}
    out.mkdir(parents=True, exist_ok=False)

    def write(key, data):
        (out / key).write_text(json.dumps(data, indent=2) + "\n", encoding="utf8")

    def pin(key):
        return dict(file=key, sha256=sha256(out / key))

    intent = dict(
        version="astrally.eyes/1",
        ids=ids,
        mode="independent selection" if right else "mirror baseline",
        models=pair,
        blink=blinks,
        palette=COLORS,
    )
    write("intent.json", intent)
    palette = {k: np.frombuffer(bytes.fromhex(v), dtype=np.uint8) / 255 for k, v in COLORS.items()}
    poses = []
    for i, blink in enumerate(blinks):
        p, f, labels, groups = packet(pair, blink)
        rgb = np.array([palette[k] for k in labels])
        norm = np.broadcast_to([0.0, 0.0, 1.0], (len(f), 3, 3))
        pose = f"pose{i:02}.astrmesh"
        write_pose(out / pose, p, f, norm, np.repeat(rgb[:, None], 3, axis=1))
        poses.append(pin(pose))
    common = dict(
        version="astrally.render/1",
        reference=pin("intent.json"),
        direction="Orthographic eye study, nose inward, blink samples",
        origin="Shared procedural binocular relief from Astrally eye templates",
        width=SIZE[0],
        height=SIZE[1],
        fps=12,
        yaw=[0.0] * len(blinks),
        pivot=[0.0, 0.0, 0.0],
    )

    def recipe(backend, source):
        value = Recipe(**common, backend=backend, source=source)
        value.inputs(out)
        write(backend + ".json", value.model_dump())

    recipe(
        "metal",
        dict(
            kind="astrmesh/1",
            poses=poses,
            center=[0.0, 0.0, 0.0],
            height_units=HEIGHT,
            depth_units=5.0,
        ),
    )
    if blend:
        # Include the two extremes even for a single-frame request.
        samples = sorted(set(blinks + [0.0, 1.0]))
        points = np.stack([packet(pair, b)[0] for b in samples])
        np.savez(
            out / "keys.npz",
            points=points,
            faces=f[:, :3],
            samples=samples,
            materials=[list(COLORS).index(k) for k in labels],
        )
        write("scene.json", dict(groups=groups, height=HEIGHT, size=SIZE))
        cmd = [
            resolve_blender(),
            "-b",
            "--factory-startup",
            "--disable-autoexec",
            "-t",
            "2",
            "--python-exit-code",
            "1",
            "--python",
            str(Path(__file__).with_name("blender.py")),
            "--",
            str(out),
        ]
        with (out / "build.log").open("x") as log:
            result = subprocess.run(cmd, stdout=log, stderr=subprocess.STDOUT, timeout=120)
        if result.returncode:
            raise ValueError(f"Blender failed, see {out / 'build.log'}")
        recipe("blender", dict(kind="blend", scene=pin("eyes.blend"), samples=4))
    return dict(
        path=str(out),
        templates=ids,
        frames=len(blinks),
        vertices=len(p),
        triangles=len(f),
        blender=blend,
    )
