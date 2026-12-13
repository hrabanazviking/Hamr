"""Guide graph for general portraits. All distances are percentages of height."""

from dataclasses import dataclass
from math import cos, pi, sin

import numpy as np


@dataclass
class Strand:
    name: str
    path: list
    value: float
    depth: float
    sheen: float
    side: int
    twist: float
    taper: float
    ridge: float = 0
    crest: float = 0


def fit_lock(lock, fit):
    """Displace actual control points in head space before sweeping and grooming."""
    if fit.get("path"):
        lock.path = [
            (x / 12.86, (y + 0.24) / 10.48, (z - 86) / 13, r / 12.88) for x, y, z, r in fit["path"]
        ]
    if fit.get("depth"):
        lock.depth = fit["depth"]
    if fit["offsets"] or fit["layer"]:
        points = np.array(lock.path)
        u = np.linspace(0, 1, len(points))
        keys = np.array([[0, 0, 0, 0, 1], *fit["offsets"]])
        delta = np.stack([np.interp(u, keys[:, 0], col) for col in keys.T[1:]], axis=-1)
        # Maintain a clean junction with the scalp even when layers switch order.
        delta[:, 1] -= fit["layer"] * np.sin(np.minimum(u * 1.6, 1) * np.pi / 2) ** 2
        points[:, :3] += delta[:, :3] / [12.86, 10.48, 13]
        points[:, 3] *= delta[:, 3]
        if np.any(
            np.linalg.norm(np.diff(points[:, :3], axis=0) * [12.86, 10.48, 13], axis=1) < 0.04
        ):
            raise ValueError(f"portrait.cut.lock_fit.{lock.name}: collapsed segment")
        if points[-1, 3] > 0.25 * points[:, 3].max():
            raise ValueError(f"portrait.cut.lock_fit.{lock.name}: blunt tip")
        lock.path = [tuple(p) for p in points.tolist()]
    lock.twist += fit["roll_deg"]
    lock.value *= fit["tone"]
    lock.ridge = fit["ridge"]
    lock.crest = fit["crest"]


def ribbon(axis, width, lock, sides):
    """Parallel-transport the cross section, then roll by the requested angle."""
    from hamr.scripts.portrait import normalize

    t = normalize(np.gradient(axis, axis=0))
    if np.any(np.linalg.norm(t, axis=1) < 0.5):
        raise ValueError(f"{lock.name}: spline has a stationary section")
    normal = np.array([0.0, -1.0, 0.0])
    if abs(t[0, 1]) > 0.82:
        normal = np.array([0.0, 0.0, 1.0])
    across = np.empty_like(t)
    across[0] = normalize(np.cross(t[0], normal))
    for j in range(1, len(t)):
        v = across[j - 1]
        next_v = v - t[j] * np.dot(v, t[j])
        if np.linalg.norm(next_v) < 0.0001:
            next_v = np.cross(t[j], t[j - 1])
        across[j] = normalize(next_v)
    u = np.linspace(0, 1, len(t))[:, None]
    roll = np.deg2rad(lock.twist) * u
    across = across * np.cos(roll) + np.cross(t, across) * np.sin(roll)
    normal = np.cross(across, t)
    a = 2 * pi * np.arange(sides)[None, :, None] / sides
    profile = across[:, None, :] * np.sin(a) + normal[:, None, :] * np.cos(a) * lock.depth
    if lock.ridge:
        # An off-centre raised shoulder arcs across the section as it tapers.
        phase = a - 0.49 * lock.ridge - 0.29 * np.sin(np.pi * u)[:, None, :]
        shoulder = np.maximum(0, np.cos(phase)) ** 8
        profile = profile * (1 + 0.29 * abs(lock.ridge) * shoulder)
    r = np.maximum(0.003, width[:, None])
    r *= ((1.02 - u) / 1.02) ** (lock.taper - 1)
    return axis[:, None, :] + profile * r[..., None]


def design(hair, cut):
    """Build a crown, a chosen fringe, side falls and either a short cut or long lengths."""
    locks = []
    gain = 0.78 + 0.36 * hair["volume"]
    style = hair["style"]
    length = ("short", "medium", "shoulder", "shoulder-plus", "long", "very-long").index(
        hair["length"]
    )
    detail = ("classic", "swept", "layered", "woven").index(hair["fringe"])

    def add(name, path, side=0, depth=0.47, twist=0, value=1, taper=1, sheen=0.44, custom=False):
        # Keep the existing normalized curve interchange format for editable Blender guides.
        rows = [
            (
                (side or 1) * x / 12.86,
                (y + 0.24) / 10.48,
                (z - 86) / 13,
                w * (1 if custom else gain) / 12.88,
            )
            for x, y, z, w in path
        ]
        locks.append(Strand(name, rows, value, depth, sheen, side, twist, taper))

    if cut["fringe"] == "diagonal":
        # Draped diagonal fringe: separated ends at the inner canthi, clear of the pupils.
        for j, (x, tip, drop, w) in enumerate(
            [
                (-2.6, -3.85, 92.5, 1.04),
                (-1.46, -2.65, 93.55, 0.98),
                (-0.15, -1.54, 92.85, 1.04),
                (1.17, -0.92, 91.75, 1.20),
                (2.13, 0.53, 92.36, 0.92),
                (3.4, 4.27, 91.72, 0.82),
            ]
        ):
            add(
                f"Arc {j}",
                [
                    (0.1, -0.58, 99.11, 0.13),
                    (x * 0.57, -2.17, 99.02, w * 0.65),
                    (x, -4.04, 97.7, w),
                    (x - 0.08, -5.06 + 0.09 * abs(x), 95.72, w * 0.98),
                    (0.64 * x + 0.36 * tip, -5.16 + 0.12 * abs(tip), drop + 1.24, w * 0.62),
                    (tip, -5.14 + 0.12 * abs(tip), drop, 0.009),
                ],
                twist=(j % 3 - 1) * 14,
                value=1.04 + 0.06 * (j % 2),
            )
    elif cut["fringe"] == "blunt":
        for j in range(7):
            x = (j - 3) * 1.08
            height = 93.22 + 0.19 * cos(3 * j) + 0.13 * x
            add(
                f"Fringe {j}",
                [
                    (x * 0.2, 0, 99, 0.2),
                    (x * 0.55, -2.7, 98.91, 0.65),
                    (x * 0.89, -4.6 + 0.09 * abs(x), 96.71, 0.85),
                    (x - 0.36, -5.16 + 0.12 * abs(x), height + 0.5, 0.77),
                    (x - 0.68, -5.05 + 0.13 * abs(x), height, 0.012),
                ],
                twist=6 * j - 15,
                depth=0.42,
                value=0.94 + 0.07 * sin(j),
            )
    else:
        for s in (-1, 1):
            for i in range(3):
                x = 1.4 + i * 1.12
                add(
                    f"Part {s}/{i}",
                    [
                        (-s * 0.58, -0.43, 99.4, 0.22),
                        (x * 0.47, -2.56, 98.9, 1.0),
                        (x, -4.46 + 0.22 * i, 96.76, 1.34),
                        (x + 0.75, -5 + 0.42 * i, 94.64, 1.08),
                        (x + 1.59, -4.25 + 0.58 * i, 93.66 - i * 0.67, 0.58),
                        (x + 2.09, -3.44 + 0.54 * i, 93.4 - i * 0.92, 0.015),
                    ],
                    s,
                    twist=18 * s,
                )
    for s in (-1, 1):
        factor = cut["left_length" if s == 1 else "right_length"]
        for i in range(3):
            add(
                f"Temple {s}/{i}",
                [
                    (0, 0.48 + i * 0.54, 99.16, 0.27),
                    (2.74, -1.92 + i * 1.6, 98.34, 1.29),
                    (4.64, -2.26 + i * 2.03, 95.46, 1.42),
                    (5.03, -1.96 + i * 2.05, 92.06, 1.33),
                    (4.8, -1.63 + i * 2.02, 89.83, 0.85),
                    (4.12, -1 + i * 1.85, 88.14, 0.03),
                ],
                s,
                depth=0.68,
                twist=60 * s,
                value=0.92 + 0.05 * i,
            )
        # Short face framing blades do not share the silhouette of the back falls.
        end = 94 - (5.5 if style == "twin-tails" else 6.85) * factor
        add(
            f"Frame {s}",
            [
                (1.66, -1.57, 98.53, 0.44),
                (3.33, -3.35, 96.27, 1.18),
                (4.2, -3.41, 93.63, 0.83),
                (4.26, -3.57, 91.9, 0.77),
                (3.5, -3.91, end + 0.62, 0.48),
                (2.55, -4.26, end + 0.27, 0.012),
            ],
            s,
            twist=-28 * s,
            value=1.05,
        )
        if detail > 0:
            add(
                f"Edge {s}",
                [
                    (3.64, -2.28, 95.3, 0.16),
                    (4.38, -3.47, 93, 0.34),
                    (4.12, -3.9, 91.67, 0.22),
                    (3.02, -4.41, end + 0.9, 0.009),
                ],
                s,
                twist=32 * s,
                value=1.15,
            )
        if detail >= 2:
            add(
                f"Accent {s}",
                [
                    (1.75, -3.26, 97.82, 0.015),
                    (3.26, -4.52, 95.74, 0.12),
                    (3.77, -4.61, 93.84, 0.087),
                    (3.9, -4.3, 92.75, 0.005),
                ],
                s,
                depth=0.65,
                twist=-35 * s,
                value=1.17,
            )
        if detail == 3:
            add(
                f"Loose {s}",
                [
                    (3.3, -1.1, 97.1, 0.17),
                    (4.87, -2.47, 95.12, 0.25),
                    (5.33, -2.26, 93.47, 0.16),
                    (5.84, -2.66, 93.3 + 0.35 * s, 0.008),
                ],
                s,
                twist=21 * s,
                value=1.02,
            )
        if cut["crown"] == "pointed-pair":
            for i in range(2):
                add(
                    f"Peak {s}/{i}",
                    [
                        (2.73, 1.83, 96.58, 0.64),
                        (3.55, 1.78, 97.99, 1.44 - 0.34 * i),
                        (4.58, 1.16 - i * 0.81, 99.44, 1.01 - 0.43 * i),
                        (5.33, 1.08 - i * 0.08, 100.84 - 0.14 * i, 0.026),
                    ],
                    s,
                    depth=0.88,
                    twist=-34 * s,
                    value=1.46 - 0.2 * i,
                )
        if style == "twin-tails":
            reach = (10, 14, 18, 24, 36, 51)[length] * factor
            for i in range(4):
                a = i * pi / 2
                d = cos(a)
                q = sin(a)
                add(
                    f"Tail {s}/{i}",
                    [
                        (3.37, 2.52, 96.06, 0.41),
                        (4.78, 3.6 + q, 94.92, 1.02),
                        (5.72 + d, 4.73 + q, 95 - reach * 0.16, 1.33),
                        (7.27 + 1.2 * d, 5.71 + q, 95 - reach * 0.35, 1.51),
                        (10.34 + 1.36 * d, 7.46 + q, 95 - reach * 0.61, 1.34),
                        (11.74 + 1.25 * q, 9.12 + d, 95 - reach * 0.83, 0.94),
                        (9.3 + 2.54 * d, 9.37 + q, 95 - reach * (0.96 + 0.045 * d), 0.48),
                        (8.3 + 2.89 * d, 8.13 + q, 95 - reach * (0.88 + 0.062 * d), 0.013),
                    ],
                    s,
                    depth=0.82,
                    twist=45 * s,
                    value=0.99 - 0.06 * i,
                )
    # A back fan closes the cap. Its distribution and ends change with the cut.
    count = 7 if style == "twin-tails" else 11
    for i in range(count):
        k = 2 * i / (count - 1) - 1
        rad = 1.48 * k
        x, y = 5.13 * sin(rad), 0.55 + 5.71 * cos(rad)
        scale = (0.5 + 0.5 * k) * cut["left_length"] + (0.5 - 0.5 * k) * cut["right_length"]
        reach = (6.6, 8.9, 12, 16, 29, 46)[length] * scale
        if style == "bob":
            reach = (5.5 + length * 0.98) * scale
        if style == "long-straight":
            reach = (16 + length * 6.2) * scale
        if style == "twin-tails":
            reach = 4.7 + 0.68 * cos(i * 2.7) + 0.57 * k
        amp = {"wild-curly": 1.36, "wavy": 0.82}.get(style, 0.13)
        path = [
            (k * 0.8, 0.36, 99.38, 0.22),
            (x * 0.52, 0.72 + 0.5 * y, 98.5, 1.29),
            (0.92 * x, 0.91 * y, 95.09, 1.48),
            (x, y, 92.46 + 0.69 * cos(i * 1.8), 1.42),
        ]
        if style == "twin-tails":
            path.extend(
                [
                    (0.84 * x - 0.41, 0.91 * y, 89.81, 1.39),
                    (0.69 * x - 0.6, 0.67 * y, 92 - reach + 0.66, 0.84),
                    (0.51 * x - 0.96, 0.46 * y, 92 - reach, 0.014),
                ]
            )
        else:
            for n in range(1, 7):
                u = n / 6
                curl = amp * sin(u * pi * (4 if style == "wild-curly" else 2) + i * 0.48)
                widen = 1 + 0.059 * sin(pi * u) + max(0, reach - 12) * 0.013 * u
                zz = 92 - u * reach + 0.41 * u * cos(i * 3.2)
                path.append(
                    (
                        x * widen + curl,
                        y
                        + (0.3 if style == "bob" else 0.47) * u * min(17, reach)
                        + amp * cos(i + u * 5),
                        zz,
                        (1.48, 1.44, 1.34, 1.22, 0.74, 0.014)[n - 1],
                    )
                )
        add(f"Back {i}", path, depth=0.73, twist=36 * k, value=0.91 + 0.07 * cos(i))
    for g in cut["guides"]:
        for s in {"center": [0], "left": [1], "right": [-1], "both": [1, -1]}[g["side"]]:
            add(
                f"Guide {g['name']} {s}",
                g["points"],
                s,
                g["depth"],
                g["twist_deg"] * (s or 1),
                taper=g["taper"],
                custom=True,
            )
    edits = cut.get("lock_fit", {})
    for lock in locks:
        if lock.name in edits:
            fit_lock(lock, edits[lock.name])
    return locks


def jewelry(m, accessory):
    if accessory == "none":
        return
    s = 1 if accessory == "leaf-left" else -1
    for i in range(3):
        rows = [
            (4.12, -5.21, 94.73, 0.055),
            (4.51 - 0.57 * i, -5.48, 95.46, 0.19),
            (4.78 - 0.97 * i, -5.49, 96.13 + 0.56 * i, 0.23),
            (4.89 - 1.55 * i, -4.97, 96.64 + 1.19 * i, 0.006),
        ]
        m.lock("Trim", [(x * s, y, z, r) for x, y, z, r in rows], depth=0.46)
    m.lock(
        "Trim",
        [
            (s * 4.16, -3.24, 94.83, 0.20),
            (s * 4.16, -4.58, 94.82, 0.17),
            (s * 4.16, -5.39, 94.77, 0.20),
        ],
        normal=(0, 0, 1),
    )
    m.lock(
        "Pearl",
        [(s * 4.16, -5.42, z, r) for z, r in [(94.37, 0.045), (94.77, 0.4), (95.17, 0.024)]],
        depth=0.8,
    )
