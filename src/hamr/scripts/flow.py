"""Layered portrait hair. Parameterize the same surfaces used by the groom."""

from math import pi

import numpy as np

from hamr.scripts.swept import Lock, swept_locks

UV = "AlongLock"


def layered_locks(volume: float) -> list[Lock]:
    """A lower part, offset overlapping arcs and alternating short/long falls."""
    gain = 0.728 + 0.4 * volume
    locks = []

    def draw(name, rows, value, depth=0.43, sheen=0.54, side=0):
        locks.append(
            Lock(name, [(x, y, z, w * gain) for x, y, z, w in rows], value, depth, sheen, side)
        )

    # The crown starts inside the cap. Lateral separation peaks above the brow,
    # while the last two twists separate in depth on the far cheek.
    draw(
        "Crown",
        [
            (-0.098, 0.058, 1.009, 0.013),
            (-0.025, -0.115, 1.025, 0.081),
            (0.162, -0.238, 0.984, 0.106),
            (0.307, -0.314, 0.847, 0.114),
            (0.394, -0.281, 0.653, 0.080),
            (0.453, -0.221, 0.475, 0.058),
            (0.531, -0.092, 0.392, 0.037),
            (0.573, -0.034, 0.431, 0.0005),
        ],
        0.82,
        0.6,
        0.39,
    )
    draw(
        "Petal",
        [
            (-0.094, 0.027, 1.002, 0.010),
            (-0.046, -0.207, 1.010, 0.080),
            (0.057, -0.397, 0.917, 0.117),
            (0.145, -0.468, 0.735, 0.102),
            (0.274, -0.436, 0.583, 0.084),
            (0.416, -0.347, 0.461, 0.062),
            (0.519, -0.244, 0.402, 0.032),
            (0.585, -0.179, 0.415, 0.010),
            (0.622, -0.133, 0.472, 0.0001),
        ],
        1.02,
        0.47,
        0.67,
    )
    draw(
        "Undercut",
        [
            (-0.1, -0.081, 1.005, 0.008),
            (-0.045, -0.347, 0.957, 0.043),
            (0.002, -0.465, 0.816, 0.051),
            (0.08, -0.495, 0.685, 0.055),
            (0.225, -0.476, 0.585, 0.047),
            (0.341, -0.421, 0.496, 0.036),
            (0.453, -0.323, 0.423, 0.032),
            (0.538, -0.259, 0.416, 0.011),
            (0.574, -0.214, 0.446, 0.0001),
        ],
        0.76,
        0.41,
        0.32,
    )
    draw(
        "Silk",
        [
            (-0.089, -0.094, 1.012, 0.003),
            (-0.043, -0.362, 0.955, 0.021),
            (0.029, -0.486, 0.812, 0.026),
            (0.121, -0.526, 0.659, 0.017),
            (0.228, -0.489, 0.593, 0.009),
            (0.339, -0.444, 0.493, 0.011),
            (0.508, -0.319, 0.414, 0.0002),
        ],
        1.07,
        0.46,
        0.54,
    )
    draw(
        "Ridge",
        [
            (-0.04, 0.01, 1.018, 0.004),
            (0.088, -0.157, 1.022, 0.025),
            (0.238, -0.323, 0.944, 0.041),
            (0.313, -0.377, 0.819, 0.029),
            (0.39, -0.362, 0.605, 0.019),
            (0.488, -0.248, 0.482, 0.0002),
        ],
        0.91,
    )
    draw(
        "Brow thread",
        [
            (-0.088, -0.304, 0.967, 0.003),
            (-0.061, -0.466, 0.83, 0.013),
            (-0.018, -0.508, 0.664, 0.015),
            (0.016, -0.516, 0.544, 0.011),
            (0.058, -0.51, 0.446, 0.009),
            (0.122, -0.467, 0.389, 0.006),
            (0.195, -0.407, 0.387, 0.004),
            (0.263, -0.39, 0.419, 0.0001),
        ],
        1.04,
    )
    draw(
        "Escape",
        [
            (0.112, -0.11, 1.017, 0.0004),
            (0.304, -0.247, 0.897, 0.008),
            (0.427, -0.258, 0.776, 0.008),
            (0.506, -0.222, 0.616, 0.005),
            (0.522, -0.171, 0.514, 0.0002),
        ],
        0.93,
    )
    draw(
        "Split",
        [
            (-0.111, 0.06, 0.995, 0.005),
            (-0.198, -0.097, 1.004, 0.083),
            (-0.305, -0.266, 0.917, 0.090),
            (-0.373, -0.296, 0.709, 0.077),
            (-0.440, -0.245, 0.515, 0.069),
            (-0.46, -0.183, 0.398, 0.035),
            (-0.411, -0.037, 0.308, 0.0003),
        ],
        0.84,
        0.54,
        0.39,
    )
    draw(
        "Framing arc",
        [
            (-0.093, -0.022, 1.013, 0.01),
            (-0.161, -0.251, 0.982, 0.07),
            (-0.218, -0.413, 0.87, 0.076),
            (-0.253, -0.443, 0.713, 0.050),
            (-0.323, -0.394, 0.558, 0.046),
            (-0.423, -0.339, 0.438, 0.037),
            (-0.505, -0.247, 0.299, 0.013),
            (-0.478, -0.187, 0.251, 0.0005),
        ],
        1.04,
        0.46,
        0.66,
    )
    draw(
        "Ink underfold",
        [
            (-0.098, -0.176, 1.002, 0.002),
            (-0.137, -0.367, 0.910, 0.027),
            (-0.188, -0.466, 0.758, 0.029),
            (-0.218, -0.484, 0.609, 0.017),
            (-0.324, -0.443, 0.489, 0.018),
            (-0.402, -0.398, 0.431, 0.0003),
        ],
        0.87,
    )
    draw(
        "Catch",
        [
            (-0.122, -0.268, 0.977, 0.001),
            (-0.156, -0.427, 0.884, 0.009),
            (-0.191, -0.49, 0.752, 0.012),
            (-0.238, -0.467, 0.586, 0.007),
            (-0.35, -0.424, 0.446, 0.0002),
        ],
        1.1,
    )
    # Keep each bank of small curls coherent. Alter the parting, drop,
    # depth and taper independently rather than mirroring all the ends.
    for lock in swept_locks(volume):
        if not lock.name.startswith(("Temple", "Rill")):
            continue
        sign = 1 if lock.path[0][0] > 0 else -1
        path = []
        for t, (x, y, z, w) in zip(np.linspace(0, 1, len(lock.path)), lock.path, strict=True):
            if lock.side:
                x += sign * (0.001 + 0.021 * np.sin(7.3 * t + sign * 0.81)) + 0.046 * t**2
                y -= 0.028 * np.sin(t * pi) + 0.025 * t * sign
                z -= t * (0.043 - 0.047 * sign)
                if lock.name.endswith("main"):
                    # Pull the face-side edge clear of the outer lash fan on a blink.
                    x += sign * 0.055 * np.exp(-(((z - 0.50) / 0.16) ** 2))
                    x -= sign * 0.043 * t**4
                    w *= 1.06 - 0.08 * sign * t
                    x -= sign * 0.024 * np.sin(2.4 * pi * t)
                if lock.name.endswith("silver"):
                    x -= sign * 0.021 * np.sin(pi * t)
                    y -= 0.023
            else:
                y += 0.148 * np.exp(-(((z - 0.275) / 0.17) ** 2))
                x += sign * 0.019 * np.sin(5 * t + 0.48 * sign)
                z += (0.043 + 0.042 * sign) * t
                w *= 0.92 - 0.08 * sign
            path.append((x, y, z, w))
        locks.append(lock._replace(path=path))
    draw(
        "Loop at ribbon",
        [
            (-0.342, -0.208, 0.66, 0.002),
            (-0.478, -0.145, 0.49, 0.016),
            (-0.522, -0.009, 0.30, 0.019),
            (-0.531, 0.114, 0.137, 0.014),
            (-0.468, 0.192, 0.083, 0.007),
            (-0.384, 0.248, 0.122, 0.0003),
        ],
        0.88,
    )
    draw(
        "Unbound",
        [
            (0.315, -0.334, 0.432, 0.001),
            (0.373, -0.302, 0.275, 0.008),
            (0.42, -0.258, 0.053, 0.009),
            (0.461, -0.296, -0.056, 0.007),
            (0.458, -0.37, -0.14, 0.005),
            (0.39, -0.404, -0.183, 0.0002),
        ],
        1.03,
        side=1,
    )
    draw(
        "Side curl",
        [
            (-0.305, -0.332, 0.399, 0.001),
            (-0.354, -0.284, 0.158, 0.007),
            (-0.373, -0.313, -0.047, 0.009),
            (-0.336, -0.417, -0.241, 0.005),
            (-0.354, -0.527, -0.438, 0.0005),
        ],
        0.75,
        side=-1,
    )
    return locks


def woven_locks(volume: float) -> list[Lock]:
    """Keep the front and side controls. Cross the cap pole with offset roots."""
    locks = layered_locks(volume)
    gain = 0.728 + 0.4 * volume
    for name, value, points in [
        (
            "Part • arc",
            0.92,
            [
                (-0.124, -0.094, 0.992, 0.005),
                (-0.09, -0.046, 1.039, 0.043),
                (-0.027, 0.056, 1.061, 0.078),
                (0.052, 0.193, 1.035, 0.081),
                (0.113, 0.342, 0.969, 0.069),
                (0.130, 0.463, 0.854, 0.055),
                (0.113, 0.557, 0.729, 0.034),
                (0.074, 0.574, 0.598, 0.0003),
            ],
        ),
        (
            "Part • tuck",
            0.84,
            [
                (-0.114, -0.070, 1.004, 0.008),
                (-0.127, 0.038, 1.041, 0.061),
                (-0.090, 0.151, 1.047, 0.079),
                (-0.022, 0.282, 1.013, 0.071),
                (0.018, 0.395, 0.946, 0.043),
                (0.017, 0.531, 0.746, 0.0002),
            ],
        ),
        (
            "Part • glint",
            1.05,
            [
                (-0.092, -0.096, 1.009, 0.002),
                (-0.009, -0.038, 1.043, 0.061),
                (0.081, 0.058, 1.051, 0.087),
                (0.146, 0.156, 1.032, 0.088),
                (0.191, 0.263, 0.988, 0.062),
                (0.194, 0.348, 0.933, 0.039),
                (0.181, 0.446, 0.827, 0.0001),
            ],
        ),
    ]:
        locks.append(
            Lock(name, [(x, y, z, w * gain) for x, y, z, w in points], value, 0.32, 0.4, 0)
        )
    return locks


def section_grid(axis, xyz, phase):
    """A shallow twist and two unequal ridges, continuous at the section seam."""
    rows, sides = xyz.shape[:2]
    t = np.linspace(0, 1, rows)[:, None]
    a = np.arange(sides) * 2 * pi / sides
    radial = xyz - axis[:, None, :]
    tangent = np.gradient(axis, axis=0)
    tangent /= np.maximum(np.linalg.norm(tangent, axis=1, keepdims=True), 1.0e-7)
    sweep = 0.18 * np.sin(4.1 * t + phase) * np.sin(t * pi)
    shape = 1 + 0.065 * np.cos(3 * a + phase + t * 1.6) + 0.042 * np.sin(5 * a + phase)
    turn = (
        radial * np.cos(sweep)[..., None]
        + np.cross(tangent[:, None], radial) * np.sin(sweep)[..., None]
    )
    return axis[:, None] + turn * shape[..., None]


def parameterize(mesh, layouts):
    """U is root-to-tip arc length. Split V at the back of each closed section."""
    uv = np.zeros((len(mesh.loops), 2), np.float32)
    width = np.zeros((len(mesh.vertices), 3), np.float32)
    for i, (start, offset, grid, wrap) in enumerate(layouts):
        rows, cols, _ = grid.shape
        axis = grid.mean(axis=1)
        lengths = np.r_[0, np.linalg.norm(np.diff(axis, axis=0), axis=1).cumsum()]
        u = lengths / max(lengths[-1], 1e-8)
        span = cols if wrap else cols - 1
        v = np.arange(span + 1) / span
        root, left = np.meshgrid(u[:-1], v[:-1], indexing="ij")
        tip, right = np.meshgrid(u[1:], v[1:], indexing="ij")
        # Surface.grid stores a, b, b+cols, a+cols. Seam UVs end at 1.
        mapped = np.stack((root, left, root, right, tip, right, tip, left), axis=-1).reshape(-1, 2)
        uv[offset : offset + len(mapped)] = mapped
        radius = np.linalg.norm(grid - axis[:, None], axis=-1).max(axis=1)
        block = width[start : start + rows * cols].reshape(rows, cols, 3)
        block[:, :, 0] = min(1.0, radius.max())
        block[:, :, 1] = np.clip(radius[:, None] / max(radius.max(), 1.0e-7), 0, 1)
        block[:, :, 2] = (i * 0.61803398875) % 1
    layer = mesh.uv_layers.new(name=UV, do_init=False)
    layer.uv.foreach_set("vector", uv.ravel())
    mesh.attributes.new("LockProfile", "FLOAT_VECTOR", "POINT").data.foreach_set(
        "vector", width.ravel()
    )
    mesh.update()
